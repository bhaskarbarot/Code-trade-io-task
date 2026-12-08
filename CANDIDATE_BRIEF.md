# GenAI Engineer Take-Home Assessment: Policy Assistant with Conflicting Sources

## Candidate brief

You are building a trustworthy internal policy assistant for Meridian Logistics, a fictional company with 6,000 employees across India and the EU. The source corpus is in `corpus/`; the manifest may be incomplete or wrong. Read `NOTES.md` and inspect the contractor prototype before trusting any claims.

### Tasks
1. Write a design note (max 2 pages) before coding. Explain source authority, versions/effective dates, chunking/metadata, access control and evaluation. Update it at the end.
2. Ingest mixed formats, including tables. Compare at least three retrieval variants and report measured results.
3. Answer with passage-level citations and document versions. Abstain when unsupported, surface conflicts, respect role and `as_of_date`, and answer in English, Hindi or Marathi matching the question.
4. Implement `get_leave_balance` and `create_expense_claim` against `mock_api/`. Confirm every write, prevent duplicate claims, handle failures and explain them plainly.
5. Add at least 30 questions of your own. Define metrics. If using an LLM judge, hand-label at least 40 items and report agreement and failure modes. Classify at least 10 failures by root cause.
6. Write an operations/rollout memo (max 2 pages) with measured latency, token use, cost, deployment/capacity, provider outage, safe policy updates, prompt-injection/PII/monitoring and a go/pilot/no-go recommendation.
7. A change request will be supplied 24 hours before the deadline. Write a one-page impact analysis; implementation is optional.

### Deliverables
- Git repository with full commit history (do not squash)
- `README.md` with exact reproduction steps
- `answer.py`, runnable as `python answer.py --questions q.jsonl --out a.jsonl`
- Design note, evaluation report and operations memo
- `EXPERIMENTS.md`, 10 raw traces, and `AI_USAGE.md`
- Output JSONL fields: `answer`, `citations[]`, `abstained`, `language`, `latency_ms`, `tokens_in`, `tokens_out`

### Constraints
Expected effort: 8–10 hours over 5 calendar days. Prioritisation matters. AI tools are allowed; disclose usage in `AI_USAGE.md` and be able to defend every line. Use temperature 0 or fixed seed where possible. Do not publish this assessment or its data. Honest negative results are rewarded. A limited pilot or no-go is acceptable.

### Submission
Submit the repository URL or archive to the assessor by the agreed deadline. Do not include hidden interviewer materials (none are included in this candidate package).
