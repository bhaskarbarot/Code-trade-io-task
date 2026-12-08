# Design note

## Problem

Employees ask policy questions, and the corpus disagrees with itself. There are two versions of the leave and
expense policies, an amendment circular, an outdated FAQ, a manager email promising more money, an external
email with an injection, and HR/M&A files that most people must not see. The assistant has to answer for a
given date and role, cite passages, and say "I don't know" instead of guessing.

## Source authority

I didn't invent an order. The corpus has one: the Policy Governance Standard (LEGAL-002) says approved policy
> signed circular/amendment > FAQ > informal email/manager guidance. I added a fifth level for external email.
Each document is given a type at ingestion:

| Type | Rule | Examples |
|---|---|---|
| policy (1) | default for policies, standards, schedules, SOPs, guides | HR-002, FIN-002, FIN-006 |
| circular (2) | email from a company function, not marked informal | FIN-003, FIN-011, HR-005 |
| faq (3) | "FAQ" in the title | FIN-004, HR-004 |
| informal (4) | email that calls itself informal / not signed, or comes from a manager | FIN-005 |
| external (5) | sender outside the company | IT-004 |

The newest file does not automatically win. A later signed amendment changes a policy from its effective date
(FIN-003 replaces the meal limit in FIN-002 from 15 April 2026), so both are shown and cited. Lower levels
never override higher ones. When they disagree, the answer says so in `conflict_note`, for example the FAQ
still saying INR 1,200 or the manager promising INR 2,000.

## Versions and effective dates

* `effective_from` and `effective_to` are read from the document first ("Effective 1 January 2026",
  "superseded from …", or "effective immediately" plus the email date). The manifest is the fallback, and
  differences are logged.
* Retrieval keeps only passages where `effective_from ≤ as_of_date ≤ effective_to`, so a superseded
  version is invisible for later dates and the current one is invisible for earlier dates. This is why
  DEV-001 (2025) and DEV-002 (2026) get different answers from the same question.
* The date comes from the question context, never the system clock, unless the caller gives none (that
  case is flagged).

## Chunking and metadata

* Text documents: sentences grouped into passages of about 380 characters with one sentence of overlap.
  Each passage keeps its page or paragraph location.
* Tables (xlsx/csv): one passage per row, written as `header: value` pairs, so a row can't lose its
  header. Split cells from a broken export (FIN-009) are joined back.
* Emails: From/Subject/Date are put into the text, because the subject often says what the email changes.
* Passage metadata: `doc_id, title, location, visibility, doc_type, authority, region, effective_from,
  effective_to, flagged`. The text sent for embedding starts with the title and region.

## Access control

* Visibility = the stricter of the manifest label and the document's own marking. If both are missing →
  HR_ONLY.
* RESTRICTED documents are not indexed.
* The role filter is part of the search query, applied before ranking, in both dense and BM25 search.
  The LLM never sees text the user can't see.
* If the best match overall is a hidden document, the assistant refuses and only names the document and
  its access rule.
* Defence in depth: `check_answer` drops any citation outside the user's levels, and the evaluation checks
  every answer for numbers that only appear in hidden documents.

## Prompt injection and actions

Sources are wrapped as data, and the prompt forbids following them. Injection sentences are removed at
ingestion, and external email has the lowest authority. The model has no tools. The graph decides actions
from the user's own question, and expense writes need an explicit confirm flag.

## Evaluation plan

* Retrieval: hit@6 and MRR for dense, BM25, hybrid and hybrid-without-dates on all labelled questions,
  plus how often the top passage is out of date when dates are ignored.
* End to end, on 30 dev and 33 own questions:
  * abstention accuracy
  * source hit and recall
  * fact accuracy (key number or yes/no)
  * language accuracy
  * leaks (must be 0)
  * latency p50/p95, tokens and cost
* No LLM judge: the checks are deterministic, so there is no judge to calibrate. Every failure gets a
  root cause from the trace (retrieval miss, ranking/citation, abstention decision, generation, language,
  leak).

## Changes after building

* The restricted-topic check first used only the top hybrid result. It missed obvious cases, so it now
  fires if a hidden document is first in either BM25 or dense ranking. The dense side needs a minimum
  similarity of 0.45 to avoid false refusals.
* The idempotency key was first user + receipt + amount. It is now user + receipt, because FIN-008 says the
  same receipt must never be submitted twice.
* `llama-3.3-70b-versatile` was retired by Groq in August 2026. The default model is now
  `openai/gpt-oss-120b`, set in `.env`.
