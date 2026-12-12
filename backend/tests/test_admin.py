import pytest
from helpers import auth, pay, simulate

from app import accounts
from app.config import get_settings


@pytest.fixture(autouse=True)
def dev_codes(monkeypatch):
    monkeypatch.setattr(get_settings(), "auth_dev_codes", True)
    monkeypatch.setattr(get_settings(), "admin_emails", "boss@example.com, Other@Example.com")
    accounts._hits.clear()


def sign_in(client, email):
    code = client.post("/v1/auth/start", json={"email": email}).json()["dev_code"]
    return client.post("/v1/auth/verify", json={"email": email, "code": code}).json()["token"]


def shop(client, email, name="Sharma Stores", btype="Shopkeeper", country="IN"):
    t = sign_in(client, email)
    m = client.post("/v1/merchants", json={"name": name, "country": country, "business_type": btype}, headers=auth(t)).json()
    return t, m


def test_upi_id_payout_is_enough_and_validated(client):
    t, m = shop(client, "driver@example.com", "Raju Cab", "Cab or auto driver")
    bad = client.patch(f"/v1/merchants/{m['id']}", json={"bank": {"holder": "Raju K", "upi_id": "not a upi"}}, headers=auth(t))
    assert bad.status_code == 422
    neither = client.patch(f"/v1/merchants/{m['id']}", json={"bank": {"holder": "Raju K"}}, headers=auth(t))
    assert neither.status_code == 422
    both = client.patch(f"/v1/merchants/{m['id']}", json={"bank": {"holder": "Raju K", "upi_id": "raju@okhdfcbank", "account_number": "123456789", "code": "HDFC0001234"}}, headers=auth(t))
    assert both.status_code == 422
    ok = client.patch(f"/v1/merchants/{m['id']}", json={"bank": {"holder": "Raju K", "upi_id": "Raju@OkHdfcBank"}}, headers=auth(t))
    assert ok.status_code == 200 and ok.json()["bank"] == {"holder": "Raju K", "last4": None, "code": None, "upi_id": "raju@okhdfcbank", "status": "submitted"}
    # switching to a bank account replaces the UPI ID
    acct = client.patch(f"/v1/merchants/{m['id']}", json={"bank": {"holder": "Raju K", "account_number": "123456789012", "code": "hdfc0001234"}}, headers=auth(t)).json()
    assert acct["bank"]["upi_id"] is None and acct["bank"]["last4"] == "9012" and acct["bank"]["code"] == "HDFC0001234"


def test_upi_payout_is_india_only(client):
    t, m = shop(client, "us@example.com", country="US")
    r = client.patch(f"/v1/merchants/{m['id']}", json={"bank": {"holder": "Sam Lee", "upi_id": "sam@okhdfcbank"}}, headers=auth(t))
    assert r.status_code == 422 and r.json()["error"]["code"] == "upi_india_only"


def test_only_listed_emails_open_the_admin_dashboard(client):
    owner, _ = shop(client, "owner@example.com")
    assert client.get("/v1/admin/overview", headers=auth(owner)).status_code == 403
    assert client.get("/v1/me", headers=auth(owner)).json()["user"]["is_admin"] is False
    boss = sign_in(client, "BOSS@example.com")
    assert client.get("/v1/me", headers=auth(boss)).json()["user"]["is_admin"] is True
    assert client.get("/v1/admin/overview", headers=auth(boss)).status_code == 200
    # a staff phone or a secret key of a shop can never be an admin
    assert client.get("/v1/admin/overview").status_code == 401


def test_overview_merchants_review_and_suspend(client):
    t1, m1 = shop(client, "a@example.com", "Raju Cab", "Cab or auto driver")
    t2, m2 = shop(client, "b@example.com", "City Mall", "Mall or large store")
    p = pay(client, t1, m1["id"], 25000).json(); simulate(client, t1, p["id"], "captured")
    p = pay(client, t2, m2["id"], 900000).json(); simulate(client, t2, p["id"], "captured")
    boss = sign_in(client, "boss@example.com")

    ov = client.get("/v1/admin/overview", headers=auth(boss)).json()
    assert ov["shops"] >= 2 and sum(d["payments"] for d in ov["days"]) == 2 and sum(d["gross_minor"] for d in ov["days"]) == 925000

    shops = client.get("/v1/admin/merchants", headers=auth(boss)).json()["data"]
    mall = next(s for s in shops if s["name"] == "City Mall")
    assert mall["business_type"] == "Mall or large store" and mall["last_30d_gross_minor"] == 900000 and mall["status"] == "active"
    assert [s["name"] for s in client.get("/v1/admin/merchants", params={"q": "cab"}, headers=auth(boss)).json()["data"]] == ["Raju Cab"]
    assert client.get("/v1/admin/review", headers=auth(boss)).json() == {"data": []}

    # suspend: the shop cannot take new payments; un-suspend restores it
    assert client.post(f"/v1/admin/merchants/{m1['id']}/status", json={"status": "suspended"}, headers=auth(boss)).json()["status"] == "suspended"
    blocked = pay(client, t1, m1["id"], 1000)
    assert blocked.status_code == 403 and blocked.json()["error"]["code"] == "shop_suspended"
    assert client.post(f"/v1/admin/merchants/{m1['id']}/status", json={"status": "active"}, headers=auth(boss)).json()["status"] == "active"
    assert pay(client, t1, m1["id"], 1000).status_code == 201
    # an ordinary owner cannot suspend anyone
    assert client.post(f"/v1/admin/merchants/{m2['id']}/status", json={"status": "suspended"}, headers=auth(t1)).status_code == 403
    assert client.post("/v1/admin/merchants/nope/status", json={"status": "suspended"}, headers=auth(boss)).status_code == 404


def test_kyc_payments_and_internal_tasks(client):
    t, m = shop(client, "docs@example.com", "Docs Shop")
    boss = sign_in(client, "boss@example.com")

    kyc = client.get("/v1/admin/kyc", headers=auth(boss)).json()
    row = next(x for x in kyc["data"] if x["id"] == m["id"])
    assert row["kyc_doc"] is None and row["id_review"] is None and kyc["counts"]["pending"] >= 1
    assert client.get("/v1/admin/kyc", params={"state": "reviewed"}, headers=auth(boss)).status_code == 200
    assert client.get("/v1/admin/kyc", headers=auth(t)).status_code == 403

    p = pay(client, t, m["id"], 12345).json(); simulate(client, t, p["id"], "captured")
    rows = client.get("/v1/admin/payments", headers=auth(boss)).json()["data"]
    assert rows[0]["payment_id"] == p["id"] and rows[0]["shop"] == "Docs Shop" and rows[0]["state"] == "captured"
    assert client.get("/v1/admin/payments", params={"state": "captured"}, headers=auth(boss)).json()["data"]
    assert client.get("/v1/admin/payments", params={"q": "Docs"}, headers=auth(boss)).json()["data"]
    assert client.get("/v1/admin/payments", headers=auth(t)).status_code == 403

    # tasks are internal to the admin team
    assert client.post("/v1/admin/tasks", json={"title": "Call the shop"}, headers=auth(t)).status_code == 403
    created = client.post("/v1/admin/tasks", json={"title": "Check GSTIN", "due_date": "2026-12-31", "merchant_id": m["id"]}, headers=auth(boss))
    assert created.status_code == 201 and created.json()["shop"] == "Docs Shop" and created.json()["due_date"] == "2026-12-31"
    tid = created.json()["id"]
    assert client.get("/v1/admin/tasks", headers=auth(boss)).json()["counts"]["open"] == 1
    done = client.patch(f"/v1/admin/tasks/{tid}", json={"status": "done"}, headers=auth(boss)).json()
    assert done["status"] == "done" and done["completed_at"]
    assert client.get("/v1/admin/tasks", params={"status": "done"}, headers=auth(boss)).json()["data"][0]["id"] == tid
    assert client.patch(f"/v1/admin/tasks/{tid}", json={"status": "open"}, headers=auth(boss)).json()["completed_at"] is None
    assert client.patch("/v1/admin/tasks/nope", json={"status": "done"}, headers=auth(boss)).status_code == 404
    assert client.post("/v1/admin/tasks", json={"title": "Bad date", "due_date": "31-12-2026"}, headers=auth(boss)).status_code == 422
    assert client.delete(f"/v1/admin/tasks/{tid}", headers=auth(boss)).json() == {"deleted": True}
    assert client.get("/v1/admin/tasks", headers=auth(boss)).json()["data"] == []
