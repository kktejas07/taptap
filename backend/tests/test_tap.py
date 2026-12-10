import pytest
from helpers import auth, pay, simulate

from app import accounts, mailer, tap
from app.config import get_settings
from app.db import SessionLocal
from app.models import AgentCase


@pytest.fixture(autouse=True)
def setup(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "auth_dev_codes", True)
    monkeypatch.setattr(s, "admin_emails", "boss@example.com,second@example.com")
    monkeypatch.setattr(s, "tap_llm_enabled", False)
    accounts._hits.clear()


def sign_in(client, email):
    code = client.post("/v1/auth/start", json={"email": email}).json()["dev_code"]
    return client.post("/v1/auth/verify", json={"email": email, "code": code}).json()["token"]


def shop(client, email, name="Raju Cab", btype="Cab or auto driver", owner_name="Raju Kumar"):
    t = sign_in(client, email)
    if owner_name:
        client.patch("/v1/me", json={"name": owner_name}, headers=auth(t))
    m = client.post("/v1/merchants", json={"name": name, "country": "IN", "business_type": btype}, headers=auth(t)).json()
    return t, m


def add_upi(client, t, m, holder, upi="raju@okhdfcbank"):
    return client.patch(f"/v1/merchants/{m['id']}", json={"bank": {"holder": holder, "upi_id": upi}}, headers=auth(t))


def verify_phone(client, t, phone="+919876543210"):
    code = client.post("/v1/me/phone/start", json={"phone": phone}, headers=auth(t)).json()["dev_code"]
    return client.post("/v1/me/phone/verify", json={"code": code}, headers=auth(t))


# ---- phone check ----------------------------------------------------------------------------------
def test_phone_otp_flow_and_limits(client):
    t, _ = shop(client, "a@example.com")
    assert client.post("/v1/me/phone/start", json={"phone": "98765"}, headers=auth(t)).json()["error"]["code"] == "invalid_phone"
    code = client.post("/v1/me/phone/start", json={"phone": "+91 98765 43210"}, headers=auth(t)).json()["dev_code"]
    wrong = "000000" if code != "000000" else "111111"
    assert client.post("/v1/me/phone/verify", json={"code": wrong}, headers=auth(t)).status_code == 401
    ok = client.post("/v1/me/phone/verify", json={"code": code}, headers=auth(t))
    assert ok.status_code == 200 and ok.json()["phone_verified"] is True and ok.json()["phone_masked"] == "+91•••••10"
    assert client.get("/v1/me", headers=auth(t)).json()["user"]["phone_verified"] is True
    # the same number cannot be verified on a second account
    other, _ = shop(client, "b@example.com", name="Other")
    taken = client.post("/v1/me/phone/start", json={"phone": "+919876543210"}, headers=auth(other))
    assert taken.status_code == 409 and taken.json()["error"]["code"] == "phone_in_use"
    # a code is single-use and wrong guesses are capped
    c2 = client.post("/v1/me/phone/start", json={"phone": "+919000000001"}, headers=auth(other)).json()["dev_code"]
    for _ in range(5):
        client.post("/v1/me/phone/verify", json={"code": "000000" if c2 != "000000" else "111111"}, headers=auth(other))
    assert client.post("/v1/me/phone/verify", json={"code": c2}, headers=auth(other)).status_code == 401


def test_phone_code_goes_by_email(client, monkeypatch):
    sent = []
    t, _ = shop(client, "mail@example.com")
    monkeypatch.setattr(get_settings(), "auth_dev_codes", False)
    monkeypatch.setattr(mailer, "send_email", lambda to, subject, text, html, client=None: sent.append((to, text)) or "id")
    r = client.post("/v1/me/phone/start", json={"phone": "+919876543210"}, headers=auth(t))
    assert r.status_code == 200 and "dev_code" not in r.json()
    assert sent[0][0] == "mail@example.com" and "+919876543210" in sent[0][1]
    code = sent[0][1].split(" is ")[1].split(".")[0]
    assert client.post("/v1/me/phone/verify", json={"code": code}, headers=auth(t)).json()["phone_verified"] is True


def test_email_not_configured_is_reported(client, monkeypatch):
    t, _ = shop(client, "c@example.com")
    monkeypatch.setattr(get_settings(), "auth_dev_codes", False)
    r = client.post("/v1/me/phone/start", json={"phone": "+919876543210"}, headers=auth(t))
    assert r.status_code == 503 and r.json()["error"]["code"] == "email_not_configured"


# ---- the agent: it recommends, a person decides ----------------------------------------------------
def test_payout_case_low_risk_waits_for_a_human(client):
    t, m = shop(client, "a@example.com")
    verify_phone(client, t)
    assert add_upi(client, t, m, "Raju Kumar").json()["bank"]["status"] == "submitted"
    boss = sign_in(client, "boss@example.com")
    cases = client.get("/v1/admin/tap/cases", headers=auth(boss)).json()["data"]
    assert len(cases) == 1 and cases[0]["kind"] == "payout_verify" and cases[0]["risk"] == "low" and cases[0]["recommendation"] == "approve"
    # the agent changed nothing by itself
    assert client.get(f"/v1/merchants/{m['id']}", headers=auth(t)).json()["bank"]["status"] == "submitted"
    # an ordinary owner cannot see or decide cases
    assert client.get("/v1/admin/tap/cases", headers=auth(t)).status_code == 403
    cid = cases[0]["id"]
    assert client.post(f"/v1/admin/tap/cases/{cid}/decide", json={"decision": "approve"}, headers=auth(t)).status_code == 403
    done = client.post(f"/v1/admin/tap/cases/{cid}/decide", json={"decision": "approve"}, headers=auth(boss))
    assert done.status_code == 200 and done.json()["status"] == "approved" and done.json()["decided_by"] == "boss@example.com"
    assert client.get(f"/v1/merchants/{m['id']}", headers=auth(t)).json()["bank"]["status"] == "verified"
    assert client.post(f"/v1/admin/tap/cases/{cid}/decide", json={"decision": "reject"}, headers=auth(boss)).status_code == 409


def test_name_mismatch_is_high_risk_and_overriding_needs_a_reason(client):
    t, m = shop(client, "a@example.com")
    add_upi(client, t, m, "Totally Different Person")
    boss = sign_in(client, "boss@example.com")
    c = client.get("/v1/admin/tap/cases", headers=auth(boss)).json()["data"][0]
    assert c["risk"] == "high" and c["recommendation"] == "reject"
    assert any("very different" in r for r in c["reasons"]) and any("phone" in r for r in c["reasons"])
    no_note = client.post(f"/v1/admin/tap/cases/{c['id']}/decide", json={"decision": "approve"}, headers=auth(boss))
    assert no_note.status_code == 422 and no_note.json()["error"]["code"] == "note_required"
    yes = client.post(f"/v1/admin/tap/cases/{c['id']}/decide", json={"decision": "approve", "note": "Spoke to him, account is his brother's"}, headers=auth(boss))
    assert yes.json()["status"] == "approved" and "brother" in yes.json()["note"]


def test_rejecting_and_changed_payout_and_conflict_of_interest(client):
    t, m = shop(client, "a@example.com")
    add_upi(client, t, m, "Raju Kumar")
    boss = sign_in(client, "boss@example.com")
    cid = client.get("/v1/admin/tap/cases", headers=auth(boss)).json()["data"][0]["id"]
    # the payout changes after the review: approving the old case is refused
    add_upi(client, t, m, "Raju Kumar", upi="new@okicici")
    stale = client.post(f"/v1/admin/tap/cases/{cid}/decide", json={"decision": "approve"}, headers=auth(boss))
    assert stale.status_code == 409 and stale.json()["error"]["code"] == "already_decided"  # withdrawn when the details changed
    old = client.get("/v1/admin/tap/cases", params={"status": "superseded"}, headers=auth(boss)).json()["data"]
    assert [c["id"] for c in old] == [cid]
    fresh = client.get("/v1/admin/tap/cases", headers=auth(boss)).json()["data"]
    assert len(fresh) == 1
    ok = client.post(f"/v1/admin/tap/cases/{fresh[0]['id']}/decide", json={"decision": "reject", "note": "Not the owner's account"}, headers=auth(boss))
    assert ok.status_code == 200
    assert client.get(f"/v1/merchants/{m['id']}", headers=auth(t)).json()["bank"]["status"] == "rejected"
    # an admin cannot decide a case about their own shop
    bt, bm = shop(client, "second@example.com", name="Boss Shop", owner_name="Second Boss")
    add_upi(client, bt, bm, "Second Boss", upi="second@okhdfcbank")
    second = sign_in(client, "second@example.com")
    own = [c for c in client.get("/v1/admin/tap/cases", headers=auth(second)).json()["data"] if c["shop"] == "Boss Shop"][0]
    r = client.post(f"/v1/admin/tap/cases/{own['id']}/decide", json={"decision": "approve"}, headers=auth(second))
    assert r.status_code == 403 and r.json()["error"]["code"] == "conflict_of_interest"


def test_audit_finds_risky_shop_and_rejecting_suspends_it(client):
    t, m = shop(client, "a@example.com")
    # lots of declined payments
    for _ in range(12):
        p = pay(client, t, m["id"], 5000).json()
        simulate(client, t, p["id"], "declined")
    for _ in range(2):
        p = pay(client, t, m["id"], 5000).json()
        simulate(client, t, p["id"], "captured")
    good, gm = shop(client, "g@example.com", name="Calm Shop", owner_name="Gita Rao")
    p = pay(client, good, gm["id"], 5000).json(); simulate(client, good, p["id"], "captured")
    boss = sign_in(client, "boss@example.com")
    assert client.post("/v1/admin/tap/run", headers=auth(boss)).json() == {"opened": 1}
    assert client.post("/v1/admin/tap/run", headers=auth(boss)).json() == {"opened": 0}  # no duplicates
    c = client.get("/v1/admin/tap/cases", headers=auth(boss)).json()["data"][0]
    assert c["kind"] == "shop_audit" and c["shop"] == "Raju Cab" and c["risk"] == "medium" and c["recommendation"] == "escalate"
    assert client.get(f"/v1/merchants/{m['id']}", headers=auth(t)).json()["status"] == "active"  # untouched until a person decides
    r = client.post(f"/v1/admin/tap/cases/{c['id']}/decide", json={"decision": "reject", "note": "Looks like card testing"}, headers=auth(boss))
    assert r.status_code == 200
    assert client.get(f"/v1/merchants/{m['id']}", headers=auth(t)).json()["status"] == "suspended"
    assert pay(client, t, m["id"], 1000).json()["error"]["code"] == "shop_suspended"
    hist = client.get("/v1/admin/tap/cases", params={"status": "rejected"}, headers=auth(boss)).json()["data"][0]["history"]
    assert [h["who"] for h in hist] == ["tap", "boss@example.com"]


# ---- optional second opinion from Claude ----------------------------------------------------------
class FakeResp:
    def __init__(self, text): self._t = text
    def json(self): return {"content": [{"type": "text", "text": self._t}]}


class FakeClient:
    def __init__(self, text): self.text, self.sent = text, None
    def post(self, url, headers=None, json=None):
        self.sent = json
        return FakeResp(self.text)


def test_claude_can_raise_risk_but_never_lower_it_and_sees_no_personal_data(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "tap_llm_enabled", True)
    monkeypatch.setattr(s, "anthropic_api_key", "test-key")
    features = {"account_age_days": 1, "country": "IN", "business_type": "x", "company": False, "owner_phone_verified": True,
                "owner_name_on_file": True, "payout": "upi", "payout_status": "submitted", "holder_name_match": 1.0,
                "payments_30d": 0, "paid_30d": 0, "gross_30d_minor": 0, "refunded_30d_minor": 0, "declined_ratio": 0,
                "needs_review": 0, "ratings": 0, "avg_rating": None}
    fake = FakeClient('Sure: {"raise_risk": true, "reasons": ["Brand new account with a company-like name"]}')
    monkeypatch.setattr(tap.httpx, "Client", lambda **k: fake)
    out = tap._assess("payout_verify", features)
    assert out["risk"] == "medium" and out["decider"] == "rules+model" and out["recommendation"] == "escalate"
    assert out["reasons"][-1].startswith("Claude: ")
    sent = fake.sent["messages"][0]["content"]
    assert "@" not in sent and "owner" in sent  # only computed features, no names or addresses
    # Claude saying "lower the risk" has no effect; unreadable output falls back to the rules
    monkeypatch.setattr(tap.httpx, "Client", lambda **k: FakeClient('{"raise_risk": false, "reasons": []}'))
    assert tap._assess("payout_verify", features)["risk"] == "low"
    monkeypatch.setattr(tap.httpx, "Client", lambda **k: FakeClient("I cannot do that"))
    r = tap._assess("payout_verify", features)
    assert r["risk"] == "low" and r["decider"] == "rules"


def test_open_model_through_openai_compatible_server(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "tap_llm_enabled", True)
    monkeypatch.setattr(s, "tap_llm_provider", "openai")
    monkeypatch.setattr(s, "tap_llm_url", "http://models.local:11434/v1/")
    monkeypatch.setattr(s, "anthropic_api_key", "")
    seen = {}

    class R:
        def json(self): return {"choices": [{"message": {"content": '{"raise_risk": true, "reasons": ["Odd pattern"]}'}}]}

    class C:
        def post(self, url, headers=None, json=None):
            seen["url"] = url
            return R()
    monkeypatch.setattr(tap.httpx, "Client", lambda **k: C())
    f = {"payout": "upi", "holder_name_match": 1.0, "owner_phone_verified": True, "account_age_days": 40, "declined_ratio": 0,
         "payments_30d": 0, "needs_review": 0, "company": False, "owner_name_on_file": True, "payout_status": "submitted"}
    out = tap._assess("payout_verify", f)
    assert seen["url"] == "http://models.local:11434/v1/chat/completions"
    assert out["risk"] == "medium" and out["reasons"][-1] == "Open model: Odd pattern"
