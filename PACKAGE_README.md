# Meridian Logistics — Candidate Assessment Package

This archive contains **candidate-facing materials only**.

## Contents
- `CANDIDATE_BRIEF.md` — tasks and deliverables
- `corpus/` — 40 synthetic source documents in mixed formats plus `manifest.csv`
- `dev_questions.jsonl` — 30 development questions with expected answer/source metadata
- `mock_api/` — runnable FastAPI service
- `prototype/` — deliberately weak contractor handover prototype
- `NOTES.md` — handover notes

## Quick start
```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r mock_api/requirements.txt
cd mock_api
uvicorn main:app --host 127.0.0.1 --port 8001
```
The candidate should create their own implementation and evaluation artifacts. See `CANDIDATE_BRIEF.md`.

## Important
All people, policies, figures, company details and API data are fictional. This package does not include interviewer-only answers, hidden questions, scoring outputs or the late change request.
