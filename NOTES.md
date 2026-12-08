# Contractor handover notes

The previous contractor reports 92% accuracy. The metric definition, test split, question list and raw predictions were not included in the handover. Treat the number as unverified.

Known implementation notes:
- Prototype currently uses a single dense index and fixed-size text chunks.
- The ingestion path was tested mostly on Markdown and text-extracted PDFs.
- Spreadsheet support is experimental; tables may be flattened.
- The manifest was assembled from an older export. Verify it against document headers and content.
- No formal policy-authority or version-resolution rules were implemented.
- The demo prompt asks the model to follow retrieved context. There is no separate untrusted-content boundary.
- Access checks are not enforced consistently before retrieval.
- The expense endpoint has a write side effect. Check status before retrying a submission.
- The mock service is intentionally small and synthetic. Read its API docs and inspect its responses.

The contractor's README and code are part of the evidence. Do not assume they are correct.
