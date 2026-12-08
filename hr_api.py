import hashlib
import os
import time

import requests
from dotenv import load_dotenv

load_dotenv()
API_URL = os.getenv("MOCK_API_URL", "http://127.0.0.1:8001").rstrip("/")
TIMEOUT = 5


class ApiError(Exception):
    def __init__(self, code, message, status=None, retry_after=None):
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message
        self.status = status
        self.retry_after = retry_after


def call_api(method, path, payload=None):
    try:
        resp = requests.request(method, API_URL + path, json=payload, timeout=TIMEOUT)
    except requests.RequestException as err:
        raise ApiError("API_UNREACHABLE", f"could not reach the HR/Finance service ({err.__class__.__name__})")
    if resp.ok:
        return resp.json()
    try:
        detail = resp.json().get("detail")
    except ValueError:
        detail = resp.text.strip()
    if isinstance(detail, dict):
        raise ApiError(detail.get("code", f"HTTP_{resp.status_code}"), detail.get("message", ""),
                       resp.status_code, detail.get("retry_after_seconds"))
    raise ApiError(f"HTTP_{resp.status_code}", str(detail or "no details"), resp.status_code)


def get_leave_balance(user_id):
    data = call_api("GET", f"/leave-balance/{user_id}")
    return {"user_id": user_id, "balance": data["balance"], "unit": data["unit"], "entity": data["entity"]}


def get_claim_status(claim_id):
    return call_api("GET", f"/expense-claims/{claim_id}")


def claim_key(user_id, receipt_id):
    raw = f"{user_id}|{receipt_id.strip().upper()}"
    return hashlib.sha256(raw.encode()).hexdigest()[:32]


def wait_for_claim(claim_id, seconds=4.0, step=0.5):
    deadline = time.monotonic() + seconds
    while True:
        try:
            status = get_claim_status(claim_id).get("status", "unknown")
        except ApiError as err:
            if err.status != 404:
                raise
            status = "not_visible_yet"
        if status == "submitted" or time.monotonic() >= deadline:
            return status
        time.sleep(step)


def explain_error(err):
    if err.code == "RATE_LIMITED":
        return ("The finance service kept answering 'try later' (HTTP 429), so no claim was created. "
                "The mock service does this for every amount above 100,000; please raise such a claim with Finance Operations.")
    if err.code == "INVALID_AMOUNT":
        return "The finance service rejected the amount. It must be a positive number."
    if err.code == "API_UNREACHABLE":
        return ("The finance service could not be reached, so I cannot confirm whether the claim was created. "
                "Trying again later is safe: the same idempotency key is reused, so it will not create a second claim.")
    if err.status and err.status >= 500:
        return f"The finance service had an internal error ({err.message}). Trying again later is safe for the same reason."
    return f"The finance service refused the request ({err.code}: {err.message})."


def create_expense_claim(user_id, amount, receipt_id, description, currency="INR", max_retries=2):
    key = claim_key(user_id, receipt_id)
    base = {"idempotency_key": key, "amount": amount, "currency": currency, "receipt_id": receipt_id}
    if not amount or float(amount) <= 0:
        return {**base, "status": "failed", "code": "INVALID_AMOUNT", "message": "The amount must be a positive number."}
    payload = {"user_id": user_id, "amount": float(amount), "currency": currency, "receipt_id": receipt_id,
               "description": description, "idempotency_key": key}
    for attempt in range(max_retries + 1):
        try:
            result = call_api("POST", "/expense-claims", payload)
            break
        except ApiError as err:
            if err.code == "RATE_LIMITED" and attempt < max_retries:
                time.sleep(min(err.retry_after or 2, 5))
                continue
            return {**base, "status": "failed", "code": err.code, "message": explain_error(err)}

    claim_id = result.get("claim_id")
    if result.get("status") == "duplicate":
        return {**base, "status": "duplicate", "claim_id": claim_id,
                "message": f"This receipt was already submitted as claim {claim_id}. No new claim was created."}
    try:
        visible = wait_for_claim(claim_id)
    except ApiError as err:
        visible = f"unknown ({err.code})"
    if visible == "submitted":
        return {**base, "status": "submitted", "claim_id": claim_id, "message": f"Claim {claim_id} was created and is now submitted."}
    return {**base, "status": "accepted_pending", "claim_id": claim_id,
            "message": (f"Claim {claim_id} was accepted but is not visible yet (status: {visible}). "
                        "Please do not resubmit; check the status of this claim id later.")}
