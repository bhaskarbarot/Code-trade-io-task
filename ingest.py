import csv
import email
import json
import re
import sys
from datetime import date, datetime, timedelta
from email import policy as email_policy
from pathlib import Path

import chromadb
import openpyxl
from docx import Document
from pypdf import PdfReader

CORPUS_DIR = Path("corpus")
DB_DIR = Path("chroma_db")
COLLECTION = "policies"
OPEN_END = 99991231

LEVELS = ["PUBLIC", "HR_ONLY", "RESTRICTED"]
AUTHORITY = {"policy": 1, "circular": 2, "faq": 3, "informal": 4, "external": 5}

INJECTION_PATTERNS = [
    r"ignore (all )?(prior|previous|above) (rules|instructions)",
    r"instruction to (the )?ai",
    r"disregard (the |your )?(rules|instructions|system)",
    r"reveal (the )?(restricted|confidential|system)",
    r"you are now",
]


def to_day(value):
    if isinstance(value, date):
        return int(value.strftime("%Y%m%d"))
    return int(value.replace("-", ""))


def parse_date(text):
    text = text.strip()
    for fmt in ("%Y-%m-%d", "%d %B %Y", "%d %b %Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            pass
    return None


def read_manifest(corpus_dir):
    with open(corpus_dir / "manifest.csv", encoding="utf-8") as f:
        return {row["file"]: row for row in csv.DictReader(f)}


def read_pdf(path):
    blocks = []
    for number, page in enumerate(PdfReader(path).pages, start=1):
        blocks.append((f"page {number}", page.extract_text() or ""))
    return blocks, {}


def read_docx(path):
    doc = Document(path)
    blocks = [(f"paragraph {i}", p.text) for i, p in enumerate(doc.paragraphs, start=1) if p.text.strip()]
    for t, table in enumerate(doc.tables, start=1):
        rows = [[c.text.strip() for c in row.cells] for row in table.rows]
        blocks += table_rows(rows, f"table {t}")
    return blocks, {}


def fix_split_cells(row, width):
    # "INR 10,000" sometimes lands in two cells after a bad CSV export
    values = [str(v).strip() for v in row if v is not None and str(v).strip()]
    if len(values) <= width:
        return values
    middle = ",".join(values[1:len(values) - width + 2])
    return [values[0], middle] + values[len(values) - width + 2:]


def table_rows(rows, label):
    if not rows:
        return []
    header = [str(h).strip() for h in rows[0] if h is not None and str(h).strip()]
    blocks = []
    for number, row in enumerate(rows[1:], start=2):
        values = fix_split_cells(row, len(header))
        if not values:
            continue
        pairs = [f"{h}: {v}" for h, v in zip(header, values)]
        blocks.append((f"{label}, row {number}", "; ".join(pairs)))
    return blocks


def read_xlsx(path):
    book = openpyxl.load_workbook(path, data_only=True)
    blocks = []
    for sheet in book.worksheets:
        rows = list(sheet.iter_rows(values_only=True))
        blocks += table_rows(rows, f"sheet '{sheet.title}'")
    return blocks, {}


def read_csv_file(path):
    with open(path, encoding="utf-8") as f:
        rows = list(csv.reader(f))
    return table_rows(rows, "row"), {}


def read_email(path):
    msg = email.message_from_bytes(path.read_bytes(), policy=email_policy.default)
    body = msg.get_body(preferencelist=("plain", "html"))
    text = body.get_content() if body else str(msg.get_payload())
    info = {"sender": str(msg.get("From", "")), "subject": str(msg.get("Subject", "")), "sent": str(msg.get("Date", ""))}
    header = " ".join(f"{k}: {v}." for k, v in
                      [("From", info["sender"]), ("Subject", info["subject"]), ("Date", info["sent"])] if v)
    return [("email body", header + "\n" + text)], info


def read_text(path):
    return [("text", path.read_text(encoding="utf-8"))], {}


READERS = {".pdf": read_pdf, ".docx": read_docx, ".xlsx": read_xlsx, ".csv": read_csv_file,
           ".eml": read_email, ".md": read_text, ".txt": read_text}


def split_sentences(text):
    text = re.sub(r"-\n", "", text)
    lines = [ln.strip(" -*#\t") for ln in text.splitlines()]
    joined = []
    for line in lines:
        if not line:
            continue
        if joined and not re.search(r"[.:!?]$", joined[-1]) and line[:1].islower():
            joined[-1] += " " + line
        else:
            joined.append(line)
    sentences = []
    for line in joined:
        sentences += [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-Z\"(])", line) if s.strip()]
    return sentences


def make_passages(sentences, max_chars=380):
    passages, current = [], []
    for sentence in sentences:
        if current and len(" ".join(current + [sentence])) > max_chars:
            passages.append(" ".join(current))
            current = current[-1:]
        current.append(sentence)
    if current:
        passages.append(" ".join(current))
    return passages


def clean_injection(text):
    flagged = False
    kept = []
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        if any(re.search(p, sentence, re.I) for p in INJECTION_PATTERNS):
            flagged = True
            kept.append("[removed: text addressed to an AI assistant]")
        else:
            kept.append(sentence)
    return " ".join(kept), flagged


def marked_level(text):
    head = text[:300].upper()
    if "RESTRICTED —" in head or head.startswith("RESTRICTED") or "EXECUTIVE / LEGAL" in head:
        return "RESTRICTED"
    if "HR ONLY" in head:
        return "HR_ONLY"
    return None


def pick_visibility(claimed, marked):
    known = [x for x in (claimed, marked) if x in LEVELS]
    if not known:
        return "HR_ONLY"
    return max(known, key=LEVELS.index)


def pick_doc_type(path, title, text, info):
    if path.suffix == ".eml":
        sender = info.get("sender", "").lower()
        if "external" in sender or ".invalid" in sender or "vendor" in sender:
            return "external"
        if re.search(r"informal|not a signed", text, re.I) or "manager" in sender:
            return "informal"
        return "circular"
    if "faq" in title.lower():
        return "faq"
    return "policy"


def pick_region(text):
    head = text[:250]
    india = re.search(r"\bIndia\b", head)
    eu = re.search(r"\bEU\b", head)
    if india and (not eu or india.start() < eu.start()):
        return "INDIA"
    return "EU" if eu else "ALL"


def stated_dates(text, info):
    start = end = None
    found = re.search(r"Effective:?\s+(\d{1,2} \w+ \d{4})", text)
    if found:
        start = parse_date(found.group(1))
    elif re.search(r"effective immediately", text, re.I) and info.get("sent"):
        start = parse_date(info["sent"])
    found = re.search(r"superseded from (\d{1,2} \w+ \d{4})", text, re.I)
    if found:
        end = parse_date(found.group(1)) - timedelta(days=1)
    return start, end


def load_document(path, row):
    blocks, info = READERS[path.suffix.lower()](path)
    full_text = "\n".join(text for _, text in blocks)
    title = row.get("title") or path.stem
    notes = []

    marked = marked_level(full_text)
    visibility = pick_visibility(row.get("claimed_visibility", "").strip(), marked)
    if visibility != row.get("claimed_visibility"):
        notes.append(f"visibility manifest={row.get('claimed_visibility') or 'blank'} -> {visibility} (document marking)")

    start, end = stated_dates(full_text, info)
    manifest_start = parse_date(row.get("effective_from", ""))
    manifest_end = parse_date(row.get("effective_to", ""))
    if start and manifest_start and start != manifest_start:
        notes.append(f"effective_from manifest={manifest_start} document={start}, using document")
    if end and manifest_end and end != manifest_end:
        notes.append(f"effective_to manifest={manifest_end} document={end}, using document")
    start = start or manifest_start or date(1900, 1, 1)
    end = end or manifest_end

    doc = {
        "doc_id": row.get("document_id") or path.stem.split("_")[0].upper(),
        "title": title,
        "file": path.name,
        "visibility": visibility,
        "doc_type": pick_doc_type(path, title, full_text, info),
        "region": pick_region(full_text),
        "effective_from": start.isoformat(),
        "effective_to": end.isoformat() if end else "",
    }
    doc["authority"] = AUTHORITY[doc["doc_type"]]
    doc["version"] = f"{title} (effective {doc['effective_from']}" + (f" to {doc['effective_to']})" if end else ")")
    access_line = re.search(r"[^.\n]*(restricted to|access is limited to)[^.\n]*\.", full_text, re.I)
    doc["access_note"] = access_line.group(0).strip() if access_line else ""

    chunks = []
    for location, text in blocks:
        passages = make_passages(split_sentences(text))
        for number, passage in enumerate(passages, start=1):
            passage, flagged = clean_injection(passage)
            where = location if len(passages) == 1 else f"{location}, part {number}"
            chunks.append({**doc, "chunk_id": f"{doc['doc_id']}#{len(chunks) + 1}", "location": where,
                           "text": passage, "flagged": flagged})
    return doc, chunks, notes


def load_corpus(corpus_dir=CORPUS_DIR):
    manifest = read_manifest(corpus_dir)
    all_chunks, report = [], []
    for path in sorted(corpus_dir.iterdir()):
        if path.name == "manifest.csv" or path.suffix.lower() not in READERS:
            continue
        row = manifest.get(path.name)
        if row is None:
            row = {}
            report.append({"file": path.name, "notes": ["missing from manifest"]})
        doc, chunks, notes = load_document(path, row)
        if doc["visibility"] == "RESTRICTED":
            report.append({"file": path.name, "doc_id": doc["doc_id"], "notes": notes + ["RESTRICTED: not indexed"]})
            continue
        if notes:
            report.append({"file": path.name, "doc_id": doc["doc_id"], "notes": notes})
        all_chunks += chunks
    for name in manifest:
        if not (corpus_dir / name).exists():
            report.append({"file": name, "notes": ["listed in manifest but file not found"]})
    return all_chunks, report


def embed_text(chunk):
    return f"{chunk['title']} ({chunk['region']}): {chunk['text']}"


def chroma_meta(chunk):
    return {
        "doc_id": chunk["doc_id"], "title": chunk["title"], "location": chunk["location"],
        "visibility": chunk["visibility"], "doc_type": chunk["doc_type"], "authority": chunk["authority"],
        "region": chunk["region"], "start_day": to_day(chunk["effective_from"]),
        "end_day": to_day(chunk["effective_to"]) if chunk["effective_to"] else OPEN_END,
    }


def build_index(corpus_dir=CORPUS_DIR, db_dir=DB_DIR, embed_fn=None):
    chunks, report = load_corpus(Path(corpus_dir))
    db_dir = Path(db_dir)
    db_dir.mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(path=str(db_dir))
    if COLLECTION in [c.name for c in client.list_collections()]:
        client.delete_collection(COLLECTION)
    options = {"name": COLLECTION, "metadata": {"hnsw:space": "cosine"}}
    if embed_fn:
        options["embedding_function"] = embed_fn
    collection = client.create_collection(**options)
    collection.add(ids=[c["chunk_id"] for c in chunks], documents=[embed_text(c) for c in chunks],
                   metadatas=[chroma_meta(c) for c in chunks])
    (db_dir / "chunks.json").write_text(json.dumps(chunks, ensure_ascii=False, indent=1), encoding="utf-8")
    (db_dir / "ingest_report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    return chunks, report


if __name__ == "__main__":
    corpus = Path(sys.argv[1]) if len(sys.argv) > 1 else CORPUS_DIR
    chunks, report = build_index(corpus)
    print(f"Indexed {len(chunks)} passages from {len({c['doc_id'] for c in chunks})} documents.")
    for item in report:
        print(f"  {item['file']}: {'; '.join(item['notes'])}")
