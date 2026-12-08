# Operations and rollout memo

## Recommendation: limited pilot, not full go-live

Run a 4–6 week pilot with one India team and one EU team (about 100 people). Policy Q&A and leave balances
should be on. Expense claim creation should start off, or be limited to small claims, until the duplicate and
failure handling has run against the real finance API. A full rollout needs real access groups from the
identity provider and document metadata from a governed registry. Right now that metadata is inferred from
file contents, and the evaluation set is 63 synthetic questions. That is enough to show the design works, but
not enough to trust it with 6,000 people.

Go/no-go gates for the pilot:

* zero access leaks on the evaluation set and in pilot logs
* abstention accuracy ≥ 90%
* fact accuracy ≥ 90% on answered questions
* p95 latency under 10 s

## Measured latency, tokens and cost

Fill these from `results/summary.md` after `python evaluate.py`.

| | Value |
|---|---|
| latency p50 / p95 | _fill_ / _fill_ ms |
| tokens per question in / out | _fill_ / _fill_ |
| USD per 1,000 questions | _fill_ |

Pricing: `openai/gpt-oss-120b` on Groq, USD 0.33 per million input tokens and 0.71 per million output tokens
(the price raised on 1 Dec 2026). Check it again before rollout.

Expected shape of the cost:

* Each policy question makes two LLM calls: one to understand/translate, one to answer.
* API questions make one call, plus a translation if the question isn't in English.
* Refusals and "nothing found" for English questions make one call.
* Retrieval runs locally (ONNX embeddings, BM25, Chroma) and costs nothing per question.

Most latency is the LLM, so retrieval is not the bottleneck.

## Deployment and capacity

* One small service: FastAPI or Streamlit in front of `agent.run_question`.
* Chroma persisted on disk, built by `ingest.py` in CI on every corpus change. The index for this corpus is
  under 1 MB, so it fits easily in memory.
* Load: 6,000 employees with maybe 10% active per day at 3 questions each is about 1,800 questions a day,
  with peaks of a few per second. That is well inside a paid Groq tier.
* The **free tier is not enough for production**: it is limited per minute and per day, and is only suitable
  for this assessment and a small demo.
* Keep the service stateless and run 2 replicas behind a load balancer. The only shared state is the index,
  which is read-only.

## Provider outage

* The Groq client retries 4 times with backoff.
* If the LLM still fails, the assistant answers "the language model is not available right now, I have not
  guessed an answer" and marks `abstained: true`. It never falls back to a raw passage, which could be the
  wrong version.
* Production would add a second provider or model behind the same JSON contract, for example a second Groq
  model or another OpenAI-compatible host. That would be switched by configuration and re-run through
  `evaluate.py` before use.
* If the mock or real HR API is down, reads say so plainly. Writes say the claim state is unknown and that
  retrying is safe because of the idempotency key.

## Safe policy updates

1. A new or changed document is added to the corpus together with its manifest row.
2. `ingest.py` reports every mismatch between the manifest and the document text: dates, visibility,
   missing files. Any mismatch blocks the release until an owner signs off.
3. `pytest` and `evaluate.py` run in CI. The release is blocked if leaks > 0 or if accuracy drops by more
   than 2 points.
4. The new index is deployed with a version tag, so a rollback is just swapping the folder.
5. Amendments with a future effective date can be loaded early; the date filter only uses them from that
   date.

## Prompt injection, PII and monitoring

* **Injection.**
  * Retrieved text is wrapped as data, and injection sentences are removed at ingestion.
  * The model has no tools, and writes need an explicit user confirmation.
  * Every passage flagged for injection is logged, and new flags in a corpus update are reviewed by a person.
* **PII.**
  * The answer prompt contains the question, the role, the region and policy passages. The user id from the
    request context is used for the HR API and is not put into the answer prompt. It can still reach the
    LLM if the user types it, or when a non-English confirmation message is translated.
  * HR-only and restricted text never reaches the LLM for users who can't see it.
  * Logs should store question, cited doc ids, abstained flag, latency and tokens. Full answer text is kept
    for 30 days at most, and access to logs is limited to the support team.
  * EU employee data follows LEGAL-003; a data-processing review is needed before EU rollout.
* **Monitoring.** Daily dashboard of:
  * abstention rate, refusal rate and leak-check hits (alert on any hit)
  * citations of informal/external sources
  * latency p95, tokens and cost
  * API error codes (429/5xx) and duplicate-claim count

  Every week, 20 random answers are labelled by HR/Finance and added to the evaluation set.

## Main risks

| Risk | Mitigation |
|---|---|
| Wrong document type or date inferred from content | Ingest report + owner sign-off; move metadata to a registry |
| Coarse roles (3 levels) | Per-document ACL groups from the identity provider before full rollout |
| Model confidently paraphrases a number wrongly | Citation check now; number-to-passage check next |
| Small eval set | Grow it from pilot traffic and labelled samples |
