from datetime import datetime, timedelta, timezone

import pytest
from helpers import auth, pay, simulate

from app import accounts, mailer, push, summary, tax
from app.config import get_settings
from app.db import SessionLocal
from app.models import DailySummarySent, Payment, PushToken

GSTIN = "36ABCDE1234F1Z5"


@pytest.fixture(autouse=True)
def dev_codes(monkeypatch):
    monkeypatch.setattr(get_settings(), "auth_dev_codes", True)
    accounts._hits.clear()


def sign_in(client, email="owner@example.com"):
    code = client.post("/v1/auth/start", json={"email": email}).json()["dev_code"]
    return client.post("/v1/auth/verify", json={"email": email, "code": code}).json()["token"]


def shop(client, country="IN"):
    owner = sign_in(client)
    m = client.post("/v1/merchants", json={"name": "Sharma Stores", "country": country}, headers=auth(owner)).json()
    return owner, m


def paid(client, owner, m, amount=118000, **kw):
    p = pay(client, owner, m["id"], amount, **kw).json()
    simulate(client, owner, p["id"], "captured")
    return p["id"]


# ---- GST ----------------------------------------------------------------------------------------
def test_gst_split_is_exact_and_rounds_to_the_paisa():
    s = tax.split_inclusive(118000, 1800)
    assert s == {"taxable_minor": 100000, "tax_minor": 18000, "cgst_minor": 9000, "sgst_minor": 9000}
    odd = tax.split_inclusive(9999, 500)
    assert odd["taxable_minor"] + odd["tax_minor"] == 9999 and odd["cgst_minor"] + odd["sgst_minor"] == odd["tax_minor"]
    assert tax.valid_gstin(GSTIN) and not tax.valid_gstin("12345") and not tax.valid_gstin(None)


def test_invoice_needs_gstin_and_rate_then_works(client):
    owner, m = shop(client)
    pid = paid(client, owner, m)
    assert client.get(f"/v1/payments/{pid}/invoice", headers=auth(owner)).json()["error"]["code"] == "gst_not_set"
    # a rate without a valid GSTIN is refused
    r = client.patch(f"/v1/merchants/{m['id']}", json={"gst_rate_bps": 1800}, headers=auth(owner))
    assert r.status_code == 422 and r.json()["error"]["code"] == "gstin_required"
    ok = client.patch(f"/v1/merchants/{m['id']}", json={"tax_id": GSTIN, "address": "Hyderabad"}, headers=auth(owner))
    assert ok.status_code == 200
    ok = client.patch(f"/v1/merchants/{m['id']}", json={"gst_rate_bps": 1800}, headers=auth(owner))
    assert ok.status_code == 200 and ok.json()["gst_rate_bps"] == 1800

    inv = client.get(f"/v1/payments/{pid}/invoice", headers=auth(owner)).json()
    assert (inv["taxable_minor"], inv["cgst_minor"], inv["sgst_minor"], inv["total_minor"]) == (100000, 9000, 9000, 118000)
    assert inv["seller"]["gstin"] == GSTIN and inv["invoice_no"].startswith("TT-")

    with SessionLocal() as db:
        token = db.get(Payment, pid).receipt_token
    page = client.get(f"/r/{token}/invoice")
    assert page.status_code == 200 and GSTIN in page.text and "CGST 9%" in page.text and "1,000.00" in page.text
    assert client.get("/r/not-a-token/invoice").status_code == 404
    # turning it off again
    off = client.patch(f"/v1/merchants/{m['id']}", json={"gst_rate_bps": -1}, headers=auth(owner)).json()
    assert off["gst_rate_bps"] is None and client.get(f"/r/{token}/invoice").status_code == 404


def test_gst_is_india_only(client):
    owner, m = shop(client, country="US")
    client.patch(f"/v1/merchants/{m['id']}", json={"tax_id": GSTIN}, headers=auth(owner))
    r = client.patch(f"/v1/merchants/{m['id']}", json={"gst_rate_bps": 500}, headers=auth(owner))
    assert r.status_code == 422 and r.json()["error"]["code"] == "gst_india_only"


def test_unpaid_payment_has_no_invoice(client):
    owner, m = shop(client)
    client.patch(f"/v1/merchants/{m['id']}", json={"tax_id": GSTIN}, headers=auth(owner))
    client.patch(f"/v1/merchants/{m['id']}", json={"gst_rate_bps": 1800}, headers=auth(owner))
    p = pay(client, owner, m["id"], 5000).json()
    assert client.get(f"/v1/payments/{p['id']}/invoice", headers=auth(owner)).json()["error"]["code"] == "invalid_state"


# ---- Export -------------------------------------------------------------------------------------
def test_export_csv_totals_gst_columns_and_formula_guard(client):
    owner, m = shop(client)
    client.patch(f"/v1/merchants/{m['id']}", json={"tax_id": GSTIN}, headers=auth(owner))
    client.patch(f"/v1/merchants/{m['id']}", json={"gst_rate_bps": 1800}, headers=auth(owner))
    paid(client, owner, m, 118000, reference="=HYPERLINK(\"http://evil\")")
    pay(client, owner, m["id"], 5000)  # left unpaid
    today = datetime.now(timezone.utc).date().isoformat()
    r = client.get(f"/v1/merchants/{m['id']}/export.csv", params={"from": today, "to": today}, headers=auth(owner))
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert "attachment" in r.headers["content-disposition"]
    lines = r.text.strip().splitlines()
    assert lines[0].endswith("taxable_value,cgst,sgst") and len(lines) == 3
    assert "1180.00" in r.text and "1000.00,90.00,90.00" in r.text
    assert "'=HYPERLINK" in r.text and ",=HYPERLINK" not in r.text  # never starts like a formula
    bad = client.get(f"/v1/merchants/{m['id']}/export.csv", params={"from": today, "to": "2000-01-01"}, headers=auth(owner))
    assert bad.json()["error"]["code"] == "bad_range"
    long = client.get(f"/v1/merchants/{m['id']}/export.csv", params={"from": "2020-01-01", "to": today}, headers=auth(owner))
    assert long.json()["error"]["code"] == "range_too_long"


def test_staff_phone_cannot_export(client):
    owner, m = shop(client)
    join = client.post(f"/v1/merchants/{m['id']}/join_codes", headers=auth(owner)).json()["code"]
    staff = client.post("/v1/join", json={"code": join, "name": "Ravi"}).json()["token"]
    today = datetime.now(timezone.utc).date().isoformat()
    r = client.get(f"/v1/merchants/{m['id']}/export.csv", params={"from": today, "to": today}, headers=auth(staff))
    assert r.status_code == 403


# ---- Push ---------------------------------------------------------------------------------------
TOKEN = "ExpoPushToken[abcdefghijklmnop]"


def test_push_register_and_notify_owner_staff_and_customer(client, monkeypatch):
    sent = []
    monkeypatch.setattr(get_settings(), "push_enabled", True)
    monkeypatch.setattr(push, "_post", lambda messages: sent.extend(messages))

    class Inline:  # run the sender inline so the test can see it
        def __init__(self, target, args, daemon): self.t, self.a = target, args
        def start(self): self.t(*self.a)
    monkeypatch.setattr(push.threading, "Thread", Inline)

    owner, m = shop(client)
    assert client.post("/v1/push_token", json={"token": "nope"}, headers=auth(owner)).status_code == 422
    assert client.post("/v1/push_token", json={"token": TOKEN, "platform": "android"}, headers=auth(owner)).status_code == 201
    join = client.post(f"/v1/merchants/{m['id']}/join_codes", headers=auth(owner)).json()["code"]
    staff = client.post("/v1/join", json={"code": join, "name": "Ravi"}).json()["token"]
    staff_tok = "ExpoPushToken[staffstaffstaff]"
    client.post("/v1/push_token", json={"token": staff_tok}, headers=auth(staff))
    # someone else's shop gets nothing
    other = sign_in(client, "other@example.com")
    client.post("/v1/push_token", json={"token": "ExpoPushToken[otherotherother]"}, headers=auth(other))

    paid(client, owner, m, 125000)
    got = {x["to"]: x for x in sent}
    assert set(got) == {TOKEN, staff_tok}
    assert got[TOKEN]["title"] == "₹1,250.00 received"

    sent.clear()
    p = pay(client, owner, m["id"], 7000).json()
    simulate(client, owner, p["id"], "declined")
    assert {x["title"] for x in sent} == {"Payment not completed"}

    # customer is told when a shop asks them to approve
    sent.clear()
    cust = sign_in(client, "customer@example.com")
    client.post("/v1/push_token", json={"token": "ExpoPushToken[customercustomer]"}, headers=auth(cust))
    code = client.post("/v1/wallet/code", headers=auth(cust)).json()["code"]
    assert pay(client, owner, m["id"], 9900, method="taptap", pay_code=code).status_code == 201
    assert [x["to"] for x in sent] == ["ExpoPushToken[customercustomer]"]
    assert sent[0]["title"] == "Sharma Stores is asking for ₹99.00"

    # signing the phone out of notifications
    assert client.delete("/v1/push_token", params={"token": TOKEN}, headers=auth(owner)).status_code == 200
    with SessionLocal() as db:
        assert db.query(PushToken).filter_by(token=TOKEN).count() == 0


def test_push_is_off_by_default_in_tests_and_never_breaks_payments(client, monkeypatch):
    owner, m = shop(client)
    client.post("/v1/push_token", json={"token": TOKEN}, headers=auth(owner))
    assert get_settings().push_enabled is False
    pid = paid(client, owner, m)
    with SessionLocal() as db:
        assert push.payment_paid(db, db.get(Payment, pid)) == 0


# ---- Payment alerts (email / SMS / WhatsApp) -----------------------------------------------------

def test_sms_and_whatsapp_gateways_post_bearer_json(monkeypatch):
    import httpx

    from app import alerts

    calls = []

    def handler(req):
        calls.append((str(req.url), req.headers.get("authorization"), req.content.decode()))
        return httpx.Response(200, json={"ok": True})

    s = get_settings()
    monkeypatch.setattr(s, "sms_url", "https://sms.example.test/send")
    monkeypatch.setattr(s, "sms_api_key", "smskey")
    monkeypatch.setattr(s, "sms_from", "+10000000000")
    monkeypatch.setattr(s, "whatsapp_url", "https://wa.example.test/send")
    monkeypatch.setattr(s, "whatsapp_api_key", "wakey")
    monkeypatch.setattr(s, "whatsapp_from", "+10000000001")
    client = httpx.Client(transport=httpx.MockTransport(handler))
    assert alerts.send_sms("+919999999999", "hello", client=client) == ""
    assert alerts.send_whatsapp("+919999999999", "hello", client=client) == ""
    assert calls[0][1] == "Bearer smskey"
    import json as _json
    assert _json.loads(calls[0][2]) == {"to": "+919999999999", "from": "+10000000000", "text": "hello"}
    assert calls[1][1] == "Bearer wakey"
    monkeypatch.setattr(s, "sms_url", "")
    with pytest.raises(alerts.AlertError):
        alerts.send_sms("+919999999999", "hello", client=client)


def test_payment_alerts_reach_owner_by_email_sms_whatsapp_and_respect_prefs(client, monkeypatch):
    from app import alerts
    from app.models import User

    mails, sms, wa = [], [], []
    monkeypatch.setattr(mailer, "send_email", lambda to, subject, text, html: mails.append((to, subject, text)) or "m")
    monkeypatch.setattr(alerts, "send_sms", lambda to, text, client=None: sms.append((to, text)) or "")
    monkeypatch.setattr(alerts, "send_whatsapp", lambda to, text, client=None: wa.append((to, text)) or "")
    monkeypatch.setattr(alerts, "_spawn", lambda fn, *a: fn(*a))  # run inline so the test can see sends

    owner, m = shop(client)
    with SessionLocal() as db:
        db.query(User).filter_by(email="owner@example.com").update({"phone": "+919999999999"})
        db.commit()

    pid = paid(client, owner, m, 125000)
    assert [x[0] for x in mails] == ["owner@example.com"]
    assert mails[0][1].startswith("Payment received · INR 1,250.00")
    assert sms and wa and sms[0][0] == "+919999999999" and "Sharma Stores" in sms[0][1] and "received" in sms[0][1]

    mails.clear(); sms.clear()
    p = pay(client, owner, m["id"], 7000).json()
    simulate(client, owner, p["id"], "declined")
    assert mails[0][1].startswith("Payment declined") and sms and "declined" in sms[0][1]

    mails.clear(); sms.clear()
    r = client.post("/v1/refunds", json={"payment_id": pid}, headers=auth(owner)).json()
    assert r["state"] == "succeeded"
    assert mails[0][1].startswith("Refund completed") and sms and "refund" in sms[0][1].lower()

    mails.clear(); sms.clear()
    with SessionLocal() as db:
        alerts.notify_settlement(db, db.get(Payment, pid), 125000, "released")
    assert mails[0][1].startswith("Payment released to your payout account") and sms and "released" in sms[0][1]

    client.patch("/v1/me", json={"notifications": {"paid": False}}, headers=auth(owner))
    mails.clear(); sms.clear()
    paid(client, owner, m, 3000)
    assert mails == [] and sms == []  # the owner's paid-alert preference silences email/SMS/WhatsApp


# ---- Daily summary email --------------------------------------------------------------------------
def configure_mail(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "postal_url", "https://mail.example.test")
    monkeypatch.setattr(s, "postal_api_key", "k")
    monkeypatch.setattr(s, "postal_from", "no-reply@example.test")


def test_daily_summary_sent_once_for_yesterday_with_sales(client, monkeypatch):
    configure_mail(monkeypatch)
    mails = []
    monkeypatch.setattr(mailer, "send_email", lambda to, subject, text, html: mails.append((to, subject, text)) or "m")
    owner, m = shop(client)
    paid(client, owner, m, 125000)
    paid(client, owner, m, 5000, method="card_tap", currency="INR")
    with SessionLocal() as db:
        # make the payments "yesterday"
        for p in db.query(Payment).all():
            p.created_at = datetime.now(timezone.utc) - timedelta(days=1)
        db.commit()
        now = datetime.now(timezone.utc).replace(hour=5, minute=0)
        assert summary.send_daily_summaries(db, now) == 1
        assert summary.send_daily_summaries(db, now) == 0  # never twice
    to, subject, text = next(x for x in mails if x[1].startswith("Your sales for"))  # payment alerts also mail the owner
    assert to == "owner@example.com" and "1,300.00" in subject and "Payments: 2" in text

    # too early in the day: nothing is sent
    with SessionLocal() as db:
        db.query(DailySummarySent).delete(); db.commit()
        assert summary.send_daily_summaries(db, datetime.now(timezone.utc).replace(hour=1)) == 0


def test_daily_summary_respects_opt_out_empty_days_and_missing_mail(client, monkeypatch):
    owner, m = shop(client)
    paid(client, owner, m)
    with SessionLocal() as db:
        for p in db.query(Payment).all():
            p.created_at = datetime.now(timezone.utc) - timedelta(days=1)
        db.commit()
        now = datetime.now(timezone.utc).replace(hour=5)
        assert summary.send_daily_summaries(db, now) == 0  # mail not configured: nothing happens, nothing is marked
        assert db.query(DailySummarySent).count() == 0
    configure_mail(monkeypatch)
    mails = []
    monkeypatch.setattr(mailer, "send_email", lambda *a: mails.append(a) or "m")
    client.patch("/v1/me", json={"notifications": {"daily_summary": False}}, headers=auth(owner))
    with SessionLocal() as db:
        assert summary.send_daily_summaries(db, now) == 0 and mails == []
        assert db.query(DailySummarySent).count() == 1  # handled, so it is not tried again
