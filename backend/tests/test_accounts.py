import pytest
from helpers import auth, get_payment, pay, simulate

from app import accounts, mailer
from app.config import get_settings


@pytest.fixture(autouse=True)
def dev_codes(monkeypatch):
    monkeypatch.setattr(get_settings(), "auth_dev_codes", True)
    accounts._hits.clear()


def sign_in(client, email="owner@example.com"):
    code = client.post("/v1/auth/start", json={"email": email}).json()["dev_code"]
    r = client.post("/v1/auth/verify", json={"email": email, "code": code})
    assert r.status_code == 200, r.text
    return r.json()


def new_shop(client, email="owner@example.com", country="IN"):
    s = sign_in(client, email)
    m = client.post("/v1/merchants", json={"name": "Sharma Stores", "country": country}, headers=auth(s["token"])).json()
    return s["token"], m


def test_sign_in_with_emailed_code(client, monkeypatch):
    sent = []
    monkeypatch.setattr(get_settings(), "auth_dev_codes", False)
    monkeypatch.setattr(mailer, "send_email", lambda to, subject, text, html: sent.append((to, text)) or "m1")
    r = client.post("/v1/auth/start", json={"email": " Owner@Example.com "})
    assert r.status_code == 200 and "dev_code" not in r.json()  # the code only travels by email
    to, text = sent[0]
    code = text.split("code is ")[1][:6]
    assert to == "owner@example.com" and code.isdigit()

    assert client.post("/v1/auth/verify", json={"email": "owner@example.com", "code": "000000" if code != "000000" else "111111"}).status_code == 401
    ok = client.post("/v1/auth/verify", json={"email": "OWNER@example.com", "code": code}).json()
    assert ok["token"].startswith("ok_") and ok["merchant"] is None and ok["user"]["email"] == "owner@example.com"
    # a code works once
    assert client.post("/v1/auth/verify", json={"email": "owner@example.com", "code": code}).status_code == 401
    assert client.get("/v1/me", headers=auth(ok["token"])).json()["role"] == "owner"
    assert client.post("/v1/auth/start", json={"email": "nope"}).status_code == 422


def test_code_attempt_and_request_limits(client):
    client.post("/v1/auth/start", json={"email": "a@example.com"})
    for _ in range(5):
        assert client.post("/v1/auth/verify", json={"email": "a@example.com", "code": "999999"}).status_code == 401
    code = client.post("/v1/auth/start", json={"email": "b@example.com"}).json()["dev_code"]
    for _ in range(5):
        client.post("/v1/auth/verify", json={"email": "b@example.com", "code": "000001" if code != "000001" else "000002"})
    # after 5 wrong tries even the right code is refused
    assert client.post("/v1/auth/verify", json={"email": "b@example.com", "code": code}).status_code == 401
    for _ in range(4):
        client.post("/v1/auth/start", json={"email": "c@example.com"})
    assert client.post("/v1/auth/start", json={"email": "c@example.com"}).status_code == 200
    assert client.post("/v1/auth/start", json={"email": "c@example.com"}).json()["error"]["code"] == "too_many_codes"


def test_mail_not_configured_is_reported(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "auth_dev_codes", False)
    r = client.post("/v1/auth/start", json={"email": "x@example.com"})
    assert r.status_code == 503 and r.json()["error"]["code"] == "email_not_configured"


def test_owner_sets_up_shop_and_bank(client):
    token, m = new_shop(client)
    r = client.patch(f"/v1/merchants/{m['id']}", headers=auth(token), json={
        "business_type": "Grocery", "address": "12 MG Road, Hyderabad 500001", "tax_id": "ABCDE1234F",
        "bank": {"holder": "Sharma Stores", "account_number": "123456784821", "code": "hdfc0001234"}})
    assert r.status_code == 200
    body = r.json()
    assert body["bank"] == {"holder": "Sharma Stores", "last4": "4821", "code": "HDFC0001234", "upi_id": None, "status": "submitted"}
    assert "123456784821" not in r.text and body["business_type"] == "Grocery"
    bad = client.patch(f"/v1/merchants/{m['id']}", headers=auth(token), json={"bank": {"holder": "X Y", "account_number": "12ab", "code": "HDFC"}})
    assert bad.status_code == 422
    # signing in again returns the shop
    assert sign_in(client)["merchant"]["id"] == m["id"]
    # another owner cannot touch it
    other = sign_in(client, "other@example.com")["token"]
    assert client.patch(f"/v1/merchants/{m['id']}", headers=auth(other), json={"name": "Mine"}).status_code == 404


def test_staff_phone_joins_with_code_and_is_limited(client):
    token, m = new_shop(client)
    code = client.post(f"/v1/merchants/{m['id']}/join_codes", headers=auth(token)).json()["code"]
    assert client.post("/v1/join", json={"code": "000000" if code != "000000" else "111111", "name": "Ravi"}).status_code == 401
    joined = client.post("/v1/join", json={"code": code, "name": "Ravi"}).json()
    staff = joined["token"]
    assert staff.startswith("dk_") and joined["merchant"]["id"] == m["id"]
    assert client.post("/v1/join", json={"code": code, "name": "Again"}).status_code == 401  # single use
    assert client.get("/v1/me", headers=auth(staff)).json() == {"role": "staff", "label": "Ravi", "merchant": joined["merchant"]}

    # staff cannot manage the shop
    assert client.post(f"/v1/merchants/{m['id']}/join_codes", headers=auth(staff)).status_code == 403
    assert client.patch(f"/v1/merchants/{m['id']}", headers=auth(staff), json={"name": "X"}).status_code == 403

    # owner sets a charge limit for staff phones
    client.patch(f"/v1/merchants/{m['id']}", headers=auth(token), json={"staff_charge_limit_minor": 1000000})
    assert pay(client, staff, m["id"], 1000000).status_code == 201
    over = pay(client, staff, m["id"], 1000001)
    assert over.status_code == 403 and over.json()["error"]["code"] == "over_staff_limit"
    assert pay(client, token, m["id"], 5000000).status_code == 201  # the owner is not limited

    devices = client.get(f"/v1/merchants/{m['id']}/devices", headers=auth(token)).json()["data"]
    assert [d["label"] for d in devices] == ["Ravi"]
    assert client.post(f"/v1/devices/{devices[0]['id']}/revoke", headers=auth(token)).json() == {"revoked": True}
    assert pay(client, staff, m["id"], 5000).status_code == 401
    assert client.get(f"/v1/merchants/{m['id']}/devices", headers=auth(token)).json()["data"] == []


def test_owner_refund_needs_pin_once_set(client):
    token, m = new_shop(client)
    p = pay(client, token, m["id"], 50000).json()
    simulate(client, token, p["id"], "captured")
    assert client.post("/v1/refunds", json={"payment_id": p["id"], "amount_minor": 1000}, headers=auth(token)).status_code == 201

    assert client.post("/v1/me/pin", json={"pin": "12"}, headers=auth(token)).status_code == 422
    assert client.post("/v1/me/pin", json={"pin": "4821"}, headers=auth(token)).json() == {"has_pin": True}
    no_pin = client.post("/v1/refunds", json={"payment_id": p["id"], "amount_minor": 1000}, headers=auth(token))
    assert no_pin.status_code == 403 and no_pin.json()["error"]["code"] == "wrong_pin"
    assert client.post("/v1/refunds", json={"payment_id": p["id"], "amount_minor": 1000, "pin": "0000"}, headers=auth(token)).status_code == 403
    assert client.post("/v1/refunds", json={"payment_id": p["id"], "amount_minor": 1000, "pin": "4821"}, headers=auth(token)).status_code == 201
    assert get_payment(client, token, p["id"])["refunded_minor"] == 2000
    # changing the PIN needs the old one
    assert client.post("/v1/me/pin", json={"pin": "9999"}, headers=auth(token)).status_code == 403
    assert client.post("/v1/me/pin", json={"pin": "9999", "current_pin": "4821"}, headers=auth(token)).status_code == 200


def test_profile_notifications_logout_and_daily(client):
    token, m = new_shop(client)
    u = client.patch("/v1/me", headers=auth(token), json={"name": "Anil Sharma", "notifications": {"news": True, "bogus": True}}).json()
    assert u["name"] == "Anil Sharma" and u["notifications"]["news"] is True and "bogus" not in u["notifications"]
    p = pay(client, token, m["id"], 30000).json()
    simulate(client, token, p["id"], "captured")
    daily = client.get(f"/v1/merchants/{m['id']}/daily?days=3", headers=auth(token)).json()
    assert daily["currency"] == "INR" and len(daily["data"]) == 3 and daily["data"][0]["net_minor"] == 30000

    second = sign_in(client)["token"]
    assert client.post("/v1/auth/logout", headers=auth(second)).json() == {"signed_out": True}
    assert client.get("/v1/me", headers=auth(second)).status_code == 401
    code = client.post(f"/v1/merchants/{m['id']}/join_codes", headers=auth(token)).json()["code"]
    staff = client.post("/v1/join", json={"code": code, "name": "Ravi"}).json()["token"]
    assert client.post("/v1/auth/logout_all", headers=auth(staff)).status_code == 403
    assert client.post("/v1/auth/logout_all", headers=auth(token)).json()["signed_out"] == 2
    assert client.get("/v1/me", headers=auth(staff)).status_code == 401


def test_delete_account_closes_shop_and_keeps_payments(client):
    token, m = new_shop(client)
    p = pay(client, token, m["id"], 30000).json()
    simulate(client, token, p["id"], "captured")
    assert client.post("/v1/me/delete", json={"confirm": "yes"}, headers=auth(token)).status_code == 422
    assert client.post("/v1/me/delete", json={"confirm": "DELETE"}, headers=auth(token)).json() == {"deleted": True}
    assert client.get("/v1/me", headers=auth(token)).status_code == 401

    from app.db import SessionLocal
    from app.models import Merchant, Payment, User
    with SessionLocal() as db:
        assert db.get(Payment, p["id"]).state == "captured"          # the record stays
        assert db.get(Merchant, m["id"]).status == "closed"
        assert db.query(User).filter(User.email == "owner@example.com").count() == 0
    # the same email can start again with a clean account
    assert sign_in(client)["merchant"] is None


def test_ensure_columns_adds_missing_nullable_columns():
    from sqlalchemy import create_engine, inspect, text

    from app.db import ensure_columns
    from app.models import Base
    eng = create_engine("sqlite://")
    Base.metadata.create_all(eng)
    with eng.begin() as c:
        c.execute(text("ALTER TABLE merchants DROP COLUMN address"))
    assert ensure_columns(eng, Base.metadata) == ["merchants.address"]
    assert "address" in {c["name"] for c in inspect(eng).get_columns("merchants")}
    assert ensure_columns(eng, Base.metadata) == []


def test_auth_exists_tells_the_screen_whether_to_create_a_shop(client):
    assert client.get("/v1/auth/exists", params={"email": "nobody@example.com"}).json() == {"exists": False}
    sign_in(client)
    assert client.get("/v1/auth/exists", params={"email": "  Owner@Example.com "}).json() == {"exists": True}
    assert client.get("/v1/auth/exists", params={"email": "nope"}).status_code == 422
