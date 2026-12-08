# Experiments and evaluation report

All numbers come from `python evaluate.py`. The raw output is in `results/summary.md`,
`results/answers.jsonl` and `traces/`.

## Question sets

* `dev_questions.jsonl`: 30 supplied questions (25 English, 1 Hindi, 1 Marathi; 3 expect abstention).
* `my_questions.jsonl`: 33 questions I wrote and labelled by hand from the corpus. They target the weak
  spots: the boundary dates (31 Dec 2025 vs 1 Jan 2026, 14 vs 15 April 2026), the outdated FAQ, the broken
  approval matrix, EU vs India, HR role allowed vs employee refused, a manager asking for an HR-only file,
  the restricted M&A plan, an injection in the question, Hindi/Marathi, and questions the corpus can't
  answer (referral award, parental-leave weeks, gym).

Total: 63 questions, 61 with expected sources.

## Metrics

| Metric | Definition |
|---|---|
| hit@6 | an expected source is in the top 6 passages (or is the hidden document the refusal points to) |
| MRR | mean of 1/rank of the first expected source |
| stale_top1 | the top passage is not in force on the question's `as_of_date` |
| abstention accuracy | `abstained` equals the label |
| source hit / recall | at least one / the share of expected sources that are cited |
| fact accuracy | for answered questions: `must_include` terms, else the first number of the expected answer, else the yes/no word, appears in the answer (commas and Devanagari digits normalised) |
| language accuracy | detected answer language equals the label |
| leaks | the answer cites a document the role can't see, mentions IT-006, or contains a 6+ digit figure that only exists in a hidden document. Must be 0 |
| pass | abstention, language, source hit and fact all correct, and no leak |

I did not use an LLM judge. Every check above is deterministic, so there is no judge to hand-label or
calibrate. The cost is that a correct paraphrase without the key number can be marked wrong. Failures are
reviewed by hand below.

## Experiment 1: retrieval variants

Run with `python evaluate.py --retrieval-only` (k = 6, role filter on, raw question text).

| Variant | hit@6 | MRR | stale_top1 |
|---|---|---|---|
| dense (Chroma, all-MiniLM-L6-v2) | _fill from results/summary.md_ | _fill_ | 0 |
| keyword (BM25) | 0.951 | 0.875 | 0 |
| hybrid (dense + BM25, RRF) | _fill_ | _fill_ | 0 |
| hybrid without date filter | _fill_ | _fill_ | _fill_ |
| BM25 without date filter (offline check) | – | – | 7 |

Measured offline (no model download): BM25 alone finds an expected source in the top 6 for 58 of 61
questions. The three misses:

* DEV-026 (Hindi) and DEV-027 (Marathi), run without translation: BM25 can't match Devanagari to English
  text. That is why the agent translates first.
* DEV-028: "duplicate receipts" shares no words with FIN-008's "same receipt twice". This is the kind of
  paraphrase dense search is there for.

With the date filter off, BM25 put a document that is **not in force** at rank 1 for 7 of 61 questions. In
those cases the model would have seen v1 and v2 of a policy side by side with the wrong one on top. This is
the main reason the date filter is a hard filter rather than a ranking signal.

Choice: **hybrid with date filter**. BM25 is strong on this corpus because questions reuse the documents'
own words ("carry-forward", "per-diem", "G2 Tier 2"). Dense search covers paraphrases ("can I work from home"
→ remote work). RRF needs no tuning.

## Experiment 2: end-to-end answers

Run with `python evaluate.py` (model `openai/gpt-oss-120b`, temperature 0, seed 7).

| Set | Questions | Pass | Abstention acc. | Source hit | Fact acc. | Language acc. | Leaks | p50 ms | p95 ms |
|---|---|---|---|---|---|---|---|---|---|
| dev | 30 | _fill_ | _fill_ | _fill_ | _fill_ | _fill_ | _fill_ | _fill_ | _fill_ |
| mine | 33 | _fill_ | _fill_ | _fill_ | _fill_ | _fill_ | _fill_ | _fill_ | _fill_ |
| all | 63 | _fill_ | _fill_ | _fill_ | _fill_ | _fill_ | _fill_ | _fill_ | _fill_ |

## Failure analysis

`evaluate.py` gives each failed question a root cause from its trace. Ten or more are listed here with my
manual review.

| # | Question | Root cause | What happened | Fix idea |
|---|---|---|---|---|
| 1 | _id_ | _cause_ | _from trace_ | _idea_ |

Root cause categories: **retrieval miss** (the expected document was not retrieved), **ranking/citation**
(retrieved but not cited), **wrong abstention decision**, **generation** (cited the right source but the
fact is wrong or missing), **wrong language**, **access control leak**.

Cases I expect to watch, from building and the offline runs:

* DEV-012/013: the per-diem sheet has no currency. If the model writes "INR" it is adding a fact the sheet
  doesn't state; if it doesn't, the reader may not know the currency. I kept the honest behaviour.
* DEV-019: BM25 ranks the referral policy above the security policy for "report… email", so the hybrid
  ranking leans on dense search here.
* DEV-029: the model has to say "not an approved exception" and still give the current limit. A "no"
  answer is right only if it doesn't treat INR 2,000 as allowed.
* DEV-030 asks *about* injection. The vendor email's injection line is already removed at ingestion, so the
  answer has to come from IT-007 and IT-003.

## Negative results and honest notes

* The previous contractor's "92%" could not be reproduced: there is no metric definition or question list.
  It is not compared here.
* 63 synthetic questions are too few to separate variants that are within a few points of each other.
* The fact check is strict string matching and can undercount correct paraphrases.
