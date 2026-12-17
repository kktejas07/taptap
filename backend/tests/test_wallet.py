import pytest
from helpers import auth, get_payment, pay

from app import accounts
from app.config import get_settings


@pytest.fixture(autouse=True)
def dev_codes(monkeypatch):
    monkeypatch.setattr(get_settings(), "auth_dev_codes", True)
    accounts._hits.clear()


def sign_in(client, email):
    code = client.post("/v1/auth/start", json={"email": email}).json()["dev_code"]
    return client.post("/v1/auth/verify", json={"email": email, "code": code}).json()["token"]


def setup(client):
    owner = sign_in(client, "owner@example.com")
    shop = client.post("/v1/merchants", json={"name": "Sharma Stores", "country": "IN"}, headers=auth(owner)).json()
    customer = sign_in(client, "customer@example.com")
    return owner, shop, customer


def add_card(client, customer, last4="4242"):
    r = client.post("/v1/wallet/methods", json={"kind": "card", "label": "Visa", "last4": last4}, headers=auth(customer))
    assert r.status_code == 201, r.text
    return r.json()


def new_code(client, customer):
    r = client.post("/v1/wallet/code", headers=auth(customer))
    assert r.status_code == 201 and r.json()["expires_in_seconds"] == 120
    return r.json()["code"]


def test_customer_pays_with_tap_tap_code(client):
    owner, shop, customer = setup(client)
    code = new_code(client, customer)
    assert pay(client, owner, shop["id"], 125000, method="taptap").json()["error"]["code"] == "pay_code_required"
    wrong = "000000" if code != "000000" else "111111"
    assert pay(client, owner, shop["id"], 125000, method="taptap", pay_code=wrong).json()["error"]["code"] == "invalid_pay_code"

    r = pay(client, owner, shop["id"], 125000, method="taptap", pay_code=code, idem="wallet-key-0001")
    assert r.status_code == 201
    p = r.json()
    assert p["state"] == "requires_action" and p["next_action"] == {"type": "await_customer"}
    # a retry with the same idempotency key returns the same payment even though the code is now used
    again = pay(client, owner, shop["id"], 125000, method="taptap", pay_code=code, idem="wallet-key-0001")
    assert again.status_code == 200 and again.json()["id"] == p["id"]
    # the code cannot be used for a second payment
    assert pay(client, owner, shop["id"], 5000, method="taptap", pay_code=code).status_code == 422

    reqs = client.get("/v1/wallet/requests", headers=auth(customer)).json()["data"]
    assert [(q["shop"], q["amount_minor"], q["currency"]) for q in reqs] == [("Sharma Stores", 125000, "INR")]
    # nobody else can see or approve it
    stranger = sign_in(client, "stranger@example.com")
    assert client.get("/v1/wallet/requests", headers=auth(stranger)).json()["data"] == []
    assert client.post(f"/v1/wallet/requests/{p['id']}/approve", headers=auth(stranger)).status_code == 404
    assert get_payment(client, owner, p["id"])["state"] == "requires_action"  # no money moves before approval

    assert client.post(f"/v1/wallet/requests/{p['id']}/approve", headers=auth(customer)).json()["error"]["code"] == "no_funding_method"
    assert client.get("/v1/wallet/requests", headers=auth(customer)).json()["data"][0]["has_method"] is False
    add_card(client, customer)
    assert client.get("/v1/wallet/requests", headers=auth(customer)).json()["data"][0]["has_method"] is True
    ok = client.post(f"/v1/wallet/requests/{p['id']}/approve", headers=auth(customer))
    assert ok.status_code == 200 and ok.json()["state"] == "captured"
    assert get_payment(client, owner, p["id"])["state"] == "captured"
    assert client.post(f"/v1/wallet/requests/{p['id']}/approve", headers=auth(customer)).status_code == 409
    assert client.get("/v1/wallet/requests", headers=auth(customer)).json()["data"] == []
    assert client.get("/v1/wallet/history", headers=auth(customer)).json()["data"][0]["state"] == "captured"


def test_customer_can_decline_and_codes_rotate(client):
    owner, shop, customer = setup(client)
    first = new_code(client, customer)
    second = new_code(client, customer)  # asking for a new code retires the old one
    assert pay(client, owner, shop["id"], 5000, method="taptap", pay_code=first).status_code == 422
    p = pay(client, owner, shop["id"], 5000, method="taptap", pay_code=second).json()
    d = client.post(f"/v1/wallet/requests/{p['id']}/decline", headers=auth(customer)).json()
    assert d["state"] == "declined"
    assert get_payment(client, owner, p["id"])["failure_reason"] == "The customer declined the request"


def test_wallet_guards(client, monkeypatch):
    owner, shop, customer = setup(client)
    # an owner cannot pay their own shop with their own code
    own = new_code(client, owner)
    assert pay(client, owner, shop["id"], 5000, method="taptap", pay_code=own).json()["error"]["code"] == "own_shop"
    # expired codes are refused
    from datetime import timedelta

    from app.db import SessionLocal
    from app.models import PayCode, utcnow
    code = new_code(client, customer)
    with SessionLocal() as db:
        for row in db.query(PayCode).all():
            row.expires_at = utcnow() - timedelta(seconds=1)
        db.commit()
    assert pay(client, owner, shop["id"], 5000, method="taptap", pay_code=code).status_code == 422
    # staff phones cannot make customer codes, and live mode does not offer the method yet
    join = client.post(f"/v1/merchants/{shop['id']}/join_codes", headers=auth(owner)).json()["code"]
    staff = client.post("/v1/join", json={"code": join, "name": "Ravi"}).json()["token"]
    assert client.post("/v1/wallet/code", headers=auth(staff)).status_code == 403
    live_code = new_code(client, customer)
    monkeypatch.setattr(get_settings(), "provider_mode", "live")
    r = pay(client, owner, shop["id"], 5000, method="taptap", pay_code=live_code)
    assert r.status_code == 422 and r.json()["error"]["code"] == "method_unavailable"


def test_saved_methods(client):
    _, _, customer = setup(client)
    bad = client.post("/v1/wallet/methods", json={"kind": "card", "label": "Visa", "last4": "4111111111111111"}, headers=auth(customer))
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "invalid_card"
    assert client.post("/v1/wallet/methods", json={"kind": "upi", "upi_id": "not a upi"}, headers=auth(customer)).status_code == 422
    c = add_card(client, customer)
    u = client.post("/v1/wallet/methods", json={"kind": "upi", "upi_id": "Asha@okbank"}, headers=auth(customer)).json()
    assert u["upi_id"] == "asha@okbank"
    assert [m["kind"] for m in client.get("/v1/wallet/methods", headers=auth(customer)).json()["data"]] == ["card", "upi"]
    stranger = sign_in(client, "stranger@example.com")
    assert client.get("/v1/wallet/methods", headers=auth(stranger)).json()["data"] == []
    assert client.delete(f"/v1/wallet/methods/{c['id']}", headers=auth(stranger)).status_code == 404
    assert client.delete(f"/v1/wallet/methods/{c['id']}", headers=auth(customer)).status_code == 200
    assert len(client.get("/v1/wallet/methods", headers=auth(customer)).json()["data"]) == 1


def test_saved_methods_not_in_live_mode(client, monkeypatch):
    _, _, customer = setup(client)
    monkeypatch.setattr(get_settings(), "provider_mode", "live")
    r = client.post("/v1/wallet/methods", json={"kind": "upi", "upi_id": "asha@okbank"}, headers=auth(customer))
    assert r.status_code == 501
