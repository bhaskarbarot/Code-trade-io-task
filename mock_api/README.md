# Meridian mock API

Install and run:
```bash
cd mock_api
pip install -r requirements.txt
uvicorn main:app --host 127.0.0.1 --port 8001
```
Open `http://127.0.0.1:8001/docs`.

Endpoints:
- `GET /leave-balance/{user_id}`
- `POST /expense-claims`
- `GET /expense-claims/{claim_id}`
- `GET /health`
- `GET /quirks`

Synthetic users: `user-in-001` (India; balance in days) and `user-eu-001` (EU; balance in hours).

The API deliberately has failure and idempotency behaviours to investigate. The quirks endpoint is provided as service documentation, but candidates should still test actual responses.
