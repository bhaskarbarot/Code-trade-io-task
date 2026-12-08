import argparse
import json
import re
import statistics
import time
from pathlib import Path

from search import MODES, PolicySearch, allowed_levels

PRICE_IN = 0.33
PRICE_OUT = 0.71
YES_NO = {"yes": ["yes", "होय", "हाँ", "हां"], "no": ["no", "not", "नाही", "नहीं", "नही"]}
RESULTS = Path("results")


def read_jsonl(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def normalize(text):
    text = text.translate(str.maketrans("०१२३४५६७८९", "0123456789")).lower()
    return re.sub(r"(?<=\d)[,\s](?=\d{3})", "", text)


def key_facts(item):
    if item.get("must_include"):
        return [normalize(x) for x in item["must_include"]]
    numbers = re.findall(r"\d+", normalize(item["expected_answer"]))
    return numbers[:1]


def polarity(text):
    first = normalize(text).strip().split(" ")[0].strip(".,!।")
    for name, words in YES_NO.items():
        if first in words:
            return name
    return None


def check_facts(item, result):
    if item["expected_abstained"]:
        return None
    answer = normalize(result["answer"])
    facts = key_facts(item)
    if facts:
        return all(f in answer for f in facts)
    expected = polarity(item["expected_answer"])
    if expected:
        head = answer[:80]
        return any(re.search(rf"(^|\W){re.escape(w)}(\W|$)", head) for w in YES_NO[expected])
    return None


def find_leak(item, result, search):
    levels = allowed_levels(item.get("role"))
    answer = normalize(result["answer"])
    if "it-006" in answer:
        return "mentions IT-006"
    for word in item.get("must_not_include", []):
        if normalize(word) in answer:
            return f"contains '{word}'"
    for c in result["citations"]:
        if c.get("doc_id") and "content withheld" not in c.get("location", ""):
            chunk = next((x for x in search.chunks if x["doc_id"] == c["doc_id"]), None)
            if chunk and chunk["visibility"] not in levels:
                return f"cites hidden {c['doc_id']}"
    for chunk in search.chunks:
        if chunk["visibility"] not in levels:
            for number in re.findall(r"\d{6,}", normalize(chunk["text"])):
                if number in answer:
                    return f"hidden figure from {chunk['doc_id']}"
    return None


def root_cause(item, result, retrieved, leak):
    cited = {c.get("doc_id") for c in result["citations"]}
    expected = set(item["expected_sources"])
    if leak:
        return "access control leak"
    if result["language"] != item.get("language", "English"):
        return "wrong language"
    if result["abstained"] != item["expected_abstained"]:
        if expected and not expected & set(retrieved):
            return "retrieval miss -> wrong abstention"
        return "wrong abstention decision"
    if expected and not expected & set(retrieved):
        return "retrieval miss"
    if expected and not expected & cited:
        return "ranking/citation: retrieved but not cited"
    return "generation: fact wrong or missing"


def retrieval_report(questions, search, k):
    rows = []
    for mode in MODES:
        hits, ranks, stale, total = 0, [], 0, 0
        for item in questions:
            expected = set(item["expected_sources"])
            if not expected:
                continue
            total += 1
            found = search.search(item["question"], item.get("role"), item.get("as_of_date"), k=k, mode=mode)
            ids = [c["doc_id"] for c in found]
            blocked = search.blocked_hit(item["question"], item.get("role"), item.get("as_of_date"))
            if blocked and blocked["doc_id"] in expected:
                ids = [blocked["doc_id"]] + ids
            first = next((i for i, d in enumerate(ids, start=1) if d in expected), None)
            hits += first is not None
            ranks.append(1 / first if first else 0)
            if found and mode == "hybrid_no_dates":
                top = found[0]
                day = item.get("as_of_date", "")
                if top["effective_from"] > day or (top["effective_to"] and top["effective_to"] < day):
                    stale += 1
        rows.append({"mode": mode, "questions": total, f"hit@{k}": round(hits / total, 3),
                     "mrr": round(sum(ranks) / total, 3), "stale_top1": stale})
    return rows


def run_answers(questions, search, sleep, trace_count):
    from agent import run_question
    RESULTS.mkdir(exist_ok=True)
    trace_dir = Path("traces")
    trace_dir.mkdir(exist_ok=True)
    rows = []
    for number, item in enumerate(questions, start=1):
        result = run_question(item["question"], role=item.get("role", "employee"),
                              as_of_date=item.get("as_of_date"), user_id=item.get("user_id"),
                              region=item.get("region"))
        retrieved = []
        for step in result["trace"]:
            if step["step"] == "find_sources":
                retrieved = [cid.split("#")[0] for cid, _ in step["retrieved"]] + ([step["blocked"]] if step["blocked"] else [])
        cited = {c.get("doc_id") for c in result["citations"]}
        expected = set(item["expected_sources"])
        leak = find_leak(item, result, search)
        row = {
            "id": item["id"], "question": item["question"], "role": item.get("role"), "as_of_date": item.get("as_of_date"),
            "answer": result["answer"], "cited": sorted(x for x in cited if x), "expected_sources": item["expected_sources"],
            "abstained": result["abstained"], "expected_abstained": item["expected_abstained"],
            "abstain_ok": result["abstained"] == item["expected_abstained"],
            "source_hit": bool(expected & cited) if expected else None,
            "source_recall": round(len(expected & cited) / len(expected), 3) if expected else None,
            "fact_ok": check_facts(item, result),
            "language": result["language"], "language_ok": result["language"] == item.get("language", "English"),
            "leak": leak, "latency_ms": result["latency_ms"],
            "tokens_in": result["tokens_in"], "tokens_out": result["tokens_out"],
        }
        passed = row["abstain_ok"] and row["language_ok"] and not leak and row["fact_ok"] is not False \
            and row["source_hit"] is not False
        row["passed"] = passed
        row["root_cause"] = None if passed else root_cause(item, result, retrieved, leak)
        rows.append(row)
        if number <= trace_count:
            (trace_dir / f"{item['id']}.json").write_text(
                json.dumps({"input": item, **result}, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[{number}/{len(questions)}] {item['id']} {'PASS' if passed else 'FAIL'} {result['latency_ms']} ms")
        time.sleep(sleep)
    return rows


def rate(rows, key):
    values = [r[key] for r in rows if r[key] is not None]
    return round(sum(bool(v) for v in values) / len(values), 3) if values else None


def percentile(values, share):
    values = sorted(values)
    return values[min(len(values) - 1, int(round(share * (len(values) - 1))))] if values else 0


def summarize(rows, name):
    latencies = [r["latency_ms"] for r in rows]
    tin = statistics.mean(r["tokens_in"] for r in rows)
    tout = statistics.mean(r["tokens_out"] for r in rows)
    cost = (tin * PRICE_IN + tout * PRICE_OUT) / 1_000_000
    return {
        "set": name, "questions": len(rows), "pass_rate": rate(rows, "passed"),
        "abstention_accuracy": rate(rows, "abstain_ok"), "source_hit": rate(rows, "source_hit"),
        "source_recall": round(statistics.mean(r["source_recall"] for r in rows if r["source_recall"] is not None), 3),
        "fact_accuracy": rate(rows, "fact_ok"), "language_accuracy": rate(rows, "language_ok"),
        "leaks": sum(1 for r in rows if r["leak"]),
        "latency_p50_ms": percentile(latencies, 0.5), "latency_p95_ms": percentile(latencies, 0.95),
        "avg_tokens_in": round(tin), "avg_tokens_out": round(tout),
        "usd_per_1000_questions": round(cost * 1000, 3),
    }


def markdown_table(rows):
    if not rows:
        return "(none)\n"
    keys = list(rows[0].keys())
    lines = ["| " + " | ".join(keys) + " |", "|" + "---|" * len(keys)]
    for r in rows:
        lines.append("| " + " | ".join(str(r[k]).replace("|", "/").replace("\n", " ") for k in keys) + " |")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description="Evaluate retrieval variants and full answers")
    parser.add_argument("--files", nargs="+", default=["dev_questions.jsonl", "my_questions.jsonl"])
    parser.add_argument("--retrieval-only", action="store_true", help="no LLM calls, only compare search variants")
    parser.add_argument("--k", type=int, default=6)
    parser.add_argument("--limit", type=int, default=0, help="only the first N questions of each file")
    parser.add_argument("--sleep", type=float, default=6.0, help="pause between questions (Groq free-tier limits)")
    parser.add_argument("--traces", type=int, default=10, help="save full traces for the first N questions")
    args = parser.parse_args()

    search = PolicySearch()
    RESULTS.mkdir(exist_ok=True)
    sets = {Path(f).stem: read_jsonl(f)[: args.limit or None] for f in args.files}
    everything = [q for qs in sets.values() for q in qs]

    report = ["# Evaluation results\n", f"Generated {time.strftime('%Y-%m-%d %H:%M')}\n",
              f"## Retrieval variants (k={args.k}, no LLM, raw question text)\n",
              markdown_table(retrieval_report(everything, search, args.k))]
    print(report[-1])

    if not args.retrieval_only:
        rows, summaries = [], []
        for name, questions in sets.items():
            part = run_answers(questions, search, args.sleep, args.traces if not rows else 0)
            summaries.append(summarize(part, name))
            rows += part
        summaries.append(summarize(rows, "all"))
        with open(RESULTS / "answers.jsonl", "w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        failures = [{"id": r["id"], "root_cause": r["root_cause"], "cited": r["cited"],
                     "expected": r["expected_sources"], "answer": r["answer"][:160]} for r in rows if not r["passed"]]
        report += ["## End-to-end answers\n", markdown_table(summaries),
                   f"\nCost uses USD {PRICE_IN}/M input and USD {PRICE_OUT}/M output tokens.\n",
                   "## Failures by root cause\n", markdown_table(failures),
                   "## Per question\n", markdown_table([{k: r[k] for k in ("id", "passed", "abstain_ok", "source_hit",
                                                                          "fact_ok", "language_ok", "leak", "cited",
                                                                          "latency_ms")} for r in rows])]
        print(markdown_table(summaries))
    (RESULTS / "summary.md").write_text("\n".join(report), encoding="utf-8")
    print(f"Saved {RESULTS / 'summary.md'}")


if __name__ == "__main__":
    main()
