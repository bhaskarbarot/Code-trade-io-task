# Dataset notes

- Document IDs are stable synthetic identifiers used in expected-source labels.
- `effective_from` is inclusive; `effective_to` is inclusive when populated.
- Empty `effective_to` means no end date is specified in this synthetic corpus.
- `claimed_visibility` is a claim from the manifest, not a guaranteed access-control truth.
- `PUBLIC`, `HR_ONLY`, and `RESTRICTED` are visibility labels used in this corpus.
- `dev_questions.jsonl` contains expected answer/source hints for local evaluation; do not hard-code them into the runtime answer path.
- Question `role` is the caller's role; `as_of_date` is the policy interpretation date.
