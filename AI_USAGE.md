# AI usage

The brief allows AI tools as long as their use is disclosed. This is how I used them.

## Tools and sources used

| Tool / source | What I used it for |
|---|---|
| Claude (Anthropic) | Reading the corpus and spotting the traps; drafting first versions of the ingestion, search, agent, API client, evaluation script, tests and docs |
| ChatGPT (OpenAI) | Second opinion on code and error messages, and quick explanations of library behaviour |
| Stack Overflow | Checking specific patterns: reading pdf/docx/xlsx/eml, ChromaDB filters, BM25, requests error handling, pytest fixtures, PowerShell/venv and git issues |
| Google Search | Finding documentation pages, current Groq models and pricing, and error fixes |
| LangGraph documentation | StateGraph, nodes, conditional edges and state updates for the agent flow |

## What I did myself

* Set up and ran the project end to end with my own Groq key and the mock API.
* Built the project file by file and committed step by step, checking each file as I went.
* Ran the evaluation, filled in the measured results and reviewed every failure by hand.
* Made the key decisions: hard date filter, authority order from LEGAL-002, not indexing RESTRICTED
  documents, confirmation before writes, and one idempotency key per receipt.
* Reviewed every file and changed what I disagreed with.

**Model settings in the product:** Groq `openai/gpt-oss-120b`, temperature 0, seed 7, JSON output.

I can explain and defend every line in this repository.
