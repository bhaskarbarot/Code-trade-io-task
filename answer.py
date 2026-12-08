import argparse
import json
import sys
from pathlib import Path

from agent import run_question

OUTPUT_FIELDS = ["answer", "citations", "abstained", "language", "latency_ms", "tokens_in", "tokens_out",
                 "intent", "conflict_note", "action", "as_of_date"]


def read_questions(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def answer_one(item, confirm=False):
    result = run_question(item["question"], role=item.get("role", "employee"), as_of_date=item.get("as_of_date"),
                          user_id=item.get("user_id"), region=item.get("region"), confirm=confirm)
    row = {"id": item.get("id")} if item.get("id") else {}
    row.update({k: result[k] for k in OUTPUT_FIELDS})
    return row, result


def main():
    parser = argparse.ArgumentParser(description="Meridian policy assistant")
    parser.add_argument("--questions", help="input JSONL with question, role, as_of_date (optional user_id, region)")
    parser.add_argument("--out", help="output JSONL path")
    parser.add_argument("--question", help="ask a single question instead")
    parser.add_argument("--role", default="employee", choices=["employee", "manager", "hr"])
    parser.add_argument("--as-of", dest="as_of", help="policy date, YYYY-MM-DD")
    parser.add_argument("--user-id", dest="user_id")
    parser.add_argument("--region", choices=["INDIA", "EU"])
    parser.add_argument("--confirm", action="store_true", help="confirm an expense claim write")
    parser.add_argument("--traces", help="folder to save the full trace of every question")
    args = parser.parse_args()

    if args.question:
        item = {"question": args.question, "role": args.role, "as_of_date": args.as_of,
                "user_id": args.user_id, "region": args.region}
        row, _ = answer_one(item, confirm=args.confirm)
        print(json.dumps(row, ensure_ascii=False, indent=2))
        return
    if not (args.questions and args.out):
        parser.error("use --question, or both --questions and --out")

    items = read_questions(args.questions)
    trace_dir = Path(args.traces) if args.traces else None
    if trace_dir:
        trace_dir.mkdir(parents=True, exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as out:
        for number, item in enumerate(items, start=1):
            row, full = answer_one(item)
            out.write(json.dumps(row, ensure_ascii=False) + "\n")
            if trace_dir:
                name = item.get("id") or f"q{number:03d}"
                (trace_dir / f"{name}.json").write_text(
                    json.dumps({"input": item, **full}, ensure_ascii=False, indent=2), encoding="utf-8")
            flag = "ABSTAINED" if row["abstained"] else "answered"
            print(f"[{number}/{len(items)}] {item.get('id', '')} {flag} {row['latency_ms']} ms", file=sys.stderr)


if __name__ == "__main__":
    main()
