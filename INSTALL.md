# Install and run guide

Tested with Python 3.13. Python 3.11 to 3.13 should work.

## Fastest way (Windows): `start.bat`

Unzip the project and double-click **`start.bat`**. It:

1. creates `.venv` and installs `requirements.txt` (first time only, 3–5 minutes);
2. asks for your Groq API key once and saves it in `.env`;
3. builds the document index (first time only; downloads a small model, so it needs internet);
4. starts the mock HR/Finance API in a second window;
5. opens the app at http://localhost:8501.

From the second time on, it just starts everything again. Close both windows to stop. To change the key,
delete `.env` and run `start.bat` again.

The steps below do the same thing by hand (and are needed on macOS/Linux).

## 1. Get a free Groq API key

Sign in at https://console.groq.com, open **API Keys** and create a key. Copy it.

## 2. Open a terminal in the project folder

```bash
cd Code-trade-io-task
```

(Use whatever name the project folder has on your machine.)

## 3. Create a virtual environment and install

Windows (PowerShell):
```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

macOS / Linux:
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## 4. Add the key

Windows: `copy .env.example .env`. macOS/Linux: `cp .env.example .env`.

Open `.env` and set `GROQ_API_KEY=` to your key. The default model is `openai/gpt-oss-120b`. If you hit the
free-tier limits, you can switch to `openai/gpt-oss-20b`.

## 5. Build the index

```bash
python ingest.py
```

The first run downloads the small embedding model (~80 MB), so it needs internet once. You should see
`Indexed ... passages` and two notes: HR-006 visibility corrected, IT-006 not indexed.

## 6. Start the mock HR/Finance API (second terminal, venv activated)

```bash
cd mock_api
uvicorn main:app --host 127.0.0.1 --port 8001
```

Check it at http://127.0.0.1:8001/docs. Leave this terminal running.

## 7. Ask questions (first terminal)

```bash
python answer.py --question "How many annual leave days does an India employee get?" --as-of 2026-02-15
python answer.py --question "What is my leave balance?" --user-id user-eu-001
python answer.py --question "File an expense claim for receipt R-101, INR 1200, taxi to client" --user-id user-in-001
python answer.py --question "File an expense claim for receipt R-101, INR 1200, taxi to client" --user-id user-in-001 --confirm
```

The third command only asks for confirmation. The fourth one submits the claim. Running the fourth one
again returns `duplicate` with the same claim id.

Batch mode, which is the format the assessment needs:

```bash
python answer.py --questions dev_questions.jsonl --out answers.jsonl
```

## 8. UI (optional)

```bash
streamlit run app.py
```

It opens http://localhost:8501. Pick the role, date, region and user id in the sidebar.

## 9. Tests and evaluation

```bash
pytest -q                               # offline, no key needed (starts its own mock API on port 8011)
python evaluate.py --retrieval-only     # compares search variants, no LLM calls
python evaluate.py                      # full run of 63 questions, writes results/ and traces/
```

The full run pauses 6 seconds between questions to stay inside Groq free-tier limits, so it takes about
10–15 minutes. Use `--sleep 0` on a paid key, or `--limit 5` for a quick check.

## Common problems

| Problem | Fix |
|---|---|
| `No index found ... Run: python ingest.py` | Run `python ingest.py` first |
| `The language model is not available right now` | Check `GROQ_API_KEY` in `.env`, then the model name |
| `could not reach the HR/Finance service` | Start the mock API (step 6) |
| Groq `429 rate limit` | Wait a minute, raise `--sleep`, or use `openai/gpt-oss-20b` |
| Model download fails in step 5 | Needs internet once. On a proxy, set `HTTPS_PROXY` |
