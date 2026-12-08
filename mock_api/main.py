from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel
from typing import Optional
from datetime import datetime
import time, uuid

app=FastAPI(title="Meridian Mock HR/Finance API",version="1.0")
claims={}
balances={
 "user-in-001":{"entity":"INDIA","balance":12,"unit":"days"},
 "user-eu-001":{"entity":"EU","balance":96,"unit":"hours"}
}
class Claim(BaseModel):
    user_id:str
    amount:float
    currency:str="INR"
    receipt_id:str
    description:str
    idempotency_key:Optional[str]=None

@app.get("/health")
def health(): return {"status":"ok"}

@app.get("/leave-balance/{user_id}")
def get_leave_balance(user_id:str):
    if user_id not in balances: raise HTTPException(404,detail={"code":"USER_NOT_FOUND","message":"No balance found"})
    return balances[user_id]

@app.post("/expense-claims")
def create_expense_claim(payload:Claim):
    # Duplicate protection is only guaranteed when caller supplies a stable idempotency_key.
    if payload.idempotency_key and payload.idempotency_key in claims:
        return {"status":"duplicate","claim_id":claims[payload.idempotency_key],"message":"Existing claim returned"}
    if payload.amount <= 0: raise HTTPException(422,detail={"code":"INVALID_AMOUNT","message":"Amount must be positive"})
    if payload.amount > 100000: raise HTTPException(429,detail={"code":"RATE_LIMITED","message":"Try later","retry_after_seconds":2})
    claim_id="CLM-"+uuid.uuid4().hex[:8].upper()
    if payload.idempotency_key: claims[payload.idempotency_key]=claim_id
    # Claim becomes visible after a short delay; client should poll status rather than resubmit.
    return {"status":"accepted","claim_id":claim_id,"message":"Claim accepted; indexing may take about 2 seconds"}

@app.get("/expense-claims/{claim_id}")
def claim_status(claim_id:str):
    if claim_id.endswith("WAIT"): return {"status":"pending"}
    for key,val in claims.items():
        if val==claim_id: return {"status":"submitted","claim_id":claim_id}
    raise HTTPException(404,detail="Claim not found")

@app.get("/quirks")
def quirks():
    return {
      "leave_balance_units":"EU responses are hours; India responses are days",
      "rate_limit":"429 may include retry_after_seconds in detail",
      "write_visibility":"accepted claim may take about 2 seconds to appear",
      "idempotency":"retries without idempotency_key can create duplicate claims",
      "error_shapes":"4xx detail is usually an object; some 5xx responses may be plain text"
    }
