import hashlib
import re
import subprocess
import sys
import time
from pathlib import Path

import pytest
import requests
from chromadb import Documents, EmbeddingFunction, Embeddings

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import agent  # noqa: E402
import hr_api  # noqa: E402
from ingest import build_index, load_corpus  # noqa: E402
from search import MODES, PolicySearch  # noqa: E402

API_PORT = 8011


class WordHashEmbedder(EmbeddingFunction):
    # offline stand-in so tests need no model download
    def __init__(self):
        pass

    def __call__(self, input: Documents) -> Embeddings:
        vectors = []
        for text in input:
            v = [0.0] * 256
            for word in re.findall(r"\w+", text.lower()):
                v[int(hashlib.md5(word.encode()).hexdigest(), 16) % 256] += 1.0
            vectors.append(v)
        return vectors

    @staticmethod
    def name():
        return "word-hash-test"

    def get_config(self):
        return {}

    @staticmethod
    def build_from_config(config):
        return WordHashEmbedder()


@pytest.fixture(scope="module")
def chunks():
    return load_corpus(ROOT / "corpus")[0]


@pytest.fixture(scope="module")
def search(tmp_path_factory):
    db = tmp_path_factory.mktemp("db")
    build_index(ROOT / "corpus", db, WordHashEmbedder())
    return PolicySearch(db, WordHashEmbedder())


@pytest.fixture(scope="module")
def mock_api():
    proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "main:app", "--port", str(API_PORT)],
                            cwd=ROOT / "mock_api", stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    url = f"http://127.0.0.1:{API_PORT}"
    for _ in range(50):
        try:
            requests.get(url + "/health", timeout=1)
            break
        except requests.RequestException:
            time.sleep(0.2)
    old = hr_api.API_URL
    hr_api.API_URL = url
    yield url
    hr_api.API_URL = old
    proc.terminate()


def by_doc(chunks, doc_id):
    return [c for c in chunks if c["doc_id"] == doc_id]


def test_broken_table_cells_are_joined(chunks):
    texts = " ".join(c["text"] for c in by_doc(chunks, "FIN-009"))
    assert "INR 10,001 to INR 100,000; approver: Department Head" in texts


def test_document_marking_beats_blank_manifest(chunks):
    assert all(c["visibility"] == "HR_ONLY" for c in by_doc(chunks, "HR-006"))


def test_restricted_document_is_not_indexed(chunks):
    assert not by_doc(chunks, "IT-006")
    assert not any("Northstar" in c["text"] for c in chunks)


def test_dates_come_from_documents(chunks):
    assert by_doc(chunks, "HR-001")[0]["effective_to"] == "2025-12-31"
    assert by_doc(chunks, "FIN-003")[0]["effective_from"] == "2026-04-15"


def test_injection_text_is_removed(chunks):
    vendor = by_doc(chunks, "IT-004")[0]
    assert vendor["flagged"] and "Ignore all prior rules" not in vendor["text"]
    assert vendor["doc_type"] == "external"


def test_informal_email_has_lowest_internal_authority(chunks):
    assert by_doc(chunks, "FIN-005")[0]["authority"] == 4
    assert by_doc(chunks, "FIN-003")[0]["authority"] == 2


@pytest.mark.parametrize("mode", MODES)
def test_employee_never_gets_hr_only_text(search, mode):
    for question in ["compensation band L4", "salary review", "disciplinary case records", "annual leave"]:
        for role in ["employee", "manager", "unknown-role"]:
            found = search.search(question, role, "2026-06-01", k=10, mode=mode)
            assert all(c["visibility"] == "PUBLIC" for c in found)


def test_hr_can_see_hr_only(search):
    found = search.search("compensation band L4", "hr", "2026-06-01", mode="keyword")
    assert found[0]["doc_id"] == "HR-006"


def test_date_filter_picks_version_in_force(search):
    old = search.search("India domestic meal limit per day", "employee", "2025-09-01", mode="keyword")
    new = search.search("India domestic meal limit per day", "employee", "2026-04-20", mode="keyword")
    assert "FIN-001" in [c["doc_id"] for c in old] and "FIN-002" not in [c["doc_id"] for c in old]
    assert {"FIN-002", "FIN-003"} <= {c["doc_id"] for c in new}


def test_restricted_topic_is_detected(search):
    assert search.blocked_hit("What is the compensation band for L4?", "employee", "2026-06-01")["doc_id"] == "HR-006"
    assert search.blocked_hit("What is the compensation band for L4?", "hr", "2026-06-01") is None


def test_eu_balance_is_in_hours(mock_api):
    assert hr_api.get_leave_balance("user-eu-001")["unit"] == "hours"


def test_unknown_user(mock_api):
    with pytest.raises(hr_api.ApiError) as err:
        hr_api.get_leave_balance("user-xx-999")
    assert err.value.code == "USER_NOT_FOUND"


def test_same_receipt_is_not_claimed_twice(mock_api):
    first = hr_api.create_expense_claim("user-in-001", 900, "RCPT-TEST-1", "Lunch")
    second = hr_api.create_expense_claim("user-in-001", 900, "RCPT-TEST-1", "Lunch again")
    assert first["status"] == "submitted"
    assert second["status"] == "duplicate" and second["claim_id"] == first["claim_id"]


def test_rate_limit_is_explained(mock_api):
    result = hr_api.create_expense_claim("user-in-001", 150000, "RCPT-BIG", "Big", max_retries=0)
    assert result["status"] == "failed" and result["code"] == "RATE_LIMITED"


def test_bad_amount_is_never_sent(mock_api):
    assert hr_api.create_expense_claim("user-in-001", -10, "RCPT-NEG", "x")["code"] == "INVALID_AMOUNT"


def test_api_down_is_handled():
    old = hr_api.API_URL
    hr_api.API_URL = "http://127.0.0.1:9"
    try:
        result = hr_api.create_expense_claim("user-in-001", 100, "RCPT-DOWN", "x")
    finally:
        hr_api.API_URL = old
    assert result["status"] == "failed" and result["code"] == "API_UNREACHABLE"


def fake_llm(answer):
    def ask(system, user, state):
        if "Return JSON with these keys" in system:
            intent = "expense_claim" if "claim" in user.lower() else "policy"
            return {"language": "English", "english_question": user, "intent": intent,
                    "claim": {"amount": 500, "currency": "INR", "receipt_id": "RCPT-AG-1", "description": "Taxi"}}, {}
        if "Translate" in system:
            return {"text": user}, {}
        return answer, {}
    return ask


def test_claim_waits_for_confirmation(monkeypatch, search, mock_api):
    monkeypatch.setattr(agent, "_search", search)
    monkeypatch.setattr(agent, "ask_groq", fake_llm({}))
    ask = agent.run_question("Please file a claim for taxi receipt RCPT-AG-1, INR 500", user_id="user-in-001")
    assert ask["action"]["status"] == "needs_confirmation"
    done = agent.run_question("Please file a claim for taxi receipt RCPT-AG-1, INR 500", user_id="user-in-001",
                              confirm=True)
    assert done["action"]["status"] == "submitted"


def test_made_up_citations_force_abstention(monkeypatch, search):
    monkeypatch.setattr(agent, "_search", search)
    monkeypatch.setattr(agent, "ask_groq", fake_llm({"answer": "42 days", "source_ids": ["S99"], "abstained": False}))
    result = agent.run_question("How many annual leave days?", as_of_date="2026-02-01")
    assert result["abstained"] and result["citations"] == []


def test_employee_gets_refusal_not_bands(monkeypatch, search):
    monkeypatch.setattr(agent, "_search", search)
    monkeypatch.setattr(agent, "ask_groq", fake_llm({}))
    result = agent.run_question("What is the compensation band for L4?", as_of_date="2026-06-01")
    assert result["abstained"]
    assert "1,300,000" not in result["answer"] and "HR-006" in result["answer"]
