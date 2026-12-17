import json
import time

import httpx
import pytest
from helpers import auth, get_payment, make_merchant, pay

from app.config import get_settings
from app.providers import install_adapter
from app.providers.razorpay_adapter import RazorpayAdapter
from test_providers import RZP_SECRET, rzp_sig


@pytest.fixture(autouse=True)
def on(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "razorpay_route", True)
    monkeypatch.setattr(s, "require_payout", True)


def adapter(calls, fail_transfer=False, refuse_link=False):
    def handler(req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content) if req.content else None
        calls.append((req.method, req.url.path, body, dict(req.headers)))
        if req.url.path == "/v2/accounts":
            if refuse_link:
                return httpx.Response(422, json={"error": {"description": "VPA not found"}})
            return httpx.Response(200, json={"id": "acc_SHOP1", "status": "created", "product_config": {"activation_status": "activated"}})
        if req.url.path == "/v1/payments/qr_codes":
            return httpx.Response(200, json={"id": "qr_ABC", "image_url": "https://x/qr.png", "image_content": "upi://pay?pa=x"})
        if req.url.path == "/v1/payments/qr_codes/qr_ABC/payments":
            return httpx.Response(200, json={"items": [{"id": "pay_XYZ", "status": "captured"}]})
        if req.url.path == "/v1/payments/pay_XYZ/transfers":
            if fail_transfer:
                return httpx.Response(500, json={"error": {"description": "try later"}})
            return httpx.Response(200, json={"items": [{"id": "trf_1"}]})
        if req.url.path == "/v1/payments/pay_XYZ/refund":
            return httpx.Response(200, json={"id": "rfnd_1", "status": "pending"})
        return httpx.Response(404, json={"error": {"description": "not found"}})
    return RazorpayAdapter("rzp_test_key", "secret", RZP_SECRET, client=httpx.Client(transport=httpx.MockTransport(handler)), route=True)


def credit(client, payment_id, evt):
    body = json.dumps({"event": "qr_code.credited", "payload": {
        "qr_code": {"entity": {"id": "qr_ABC", "notes": {"payment_id": payment_id}}},
        "payment": {"entity": {"id": "pay_XYZ", "status": "captured", "amount": 50000}}}}).encode()
    return client.post("/v1/providers/razorpay/webhook", content=body, headers={**rzp_sig(body), "x-razorpay-event-id": evt})


def test_mock_mode_pretends_a_linked_account(client, tenant):
    key = tenant["secret_key"]
    m = make_merchant(client, key, "IN")
    assert pay(client, key, m["id"]).json()["error"]["code"] == "payout_required"
    get_settings().razorpay_route = False  # a shop that saved payout details before Route was switched on
    client.patch(f"/v1/merchants/{m['id']}", json={"bank": {"holder": "Sharma", "upi_id": "old@okbank"}}, headers=auth(key))
    get_settings().razorpay_route = True
    assert pay(client, key, m["id"]).json()["error"]["code"] == "settlement_required"
    r = client.patch(f"/v1/merchants/{m['id']}", json={"bank": {"holder": "Sharma", "upi_id": "sharma@okbank"}}, headers=auth(key))
    assert r.status_code == 200 and r.json()["provider_account_id"].startswith("acc_mock_")
    assert pay(client, key, m["id"]).status_code == 201


def test_linked_account_then_transfer_of_the_shops_share(client, tenant, monkeypatch):
    monkeypatch.setattr(get_settings(), "provider_mode", "live")
    calls: list = []
    install_adapter(adapter(calls))
    key = tenant["secret_key"]
    m = make_merchant(client, key, "IN")
    client.patch(f"/v1/merchants/{m['id']}", json={"bank": {"holder": "Priya Sharma", "account_number": "1234567890123456", "code": "hdfc0000317"}}, headers=auth(key))
    link = next(c for c in calls if c[1] == "/v2/accounts")[2]
    assert link["type"] == "route" and link["tnc_accepted"] is True and link["reference_id"] == m["id"] and link["business_type"] == "individual"
    assert link["settlement_accounts"][0]["bank_account"]["code"] == "HDFC0000317" and "legal_info" not in link
    assert client.get(f"/v1/merchants/{m['id']}", headers=auth(key)).json()["provider_account_id"] == "acc_SHOP1"

    p = pay(client, key, m["id"], 50000).json()
    qr = next(c for c in calls if c[1] == "/v1/payments/qr_codes" and c[0] == "POST")
    assert "x-razorpay-account" not in qr[3]  # Route collects on our account, never "as" the shop
    assert credit(client, p["id"], "evt_1").json()["outcome"] == "applied"
    xfer = next(c for c in calls if c[1] == "/v1/payments/pay_XYZ/transfers")[2]["transfers"][0]
    fee = 50000 * get_settings().platform_fee_bps // 10_000
    assert xfer["account"] == "acc_SHOP1" and xfer["amount"] == 50000 - fee and xfer["currency"] == "INR"
    assert get_payment(client, key, p["id"])["state"] == "captured"

    client.post("/v1/refunds", json={"payment_id": p["id"], "amount_minor": 10000}, headers=auth(key))
    assert next(c for c in calls if c[1] == "/v1/payments/pay_XYZ/refund")[2]["reverse_all"] == 1


def test_razorpay_refusing_the_account_saves_nothing(client, tenant, monkeypatch):
    monkeypatch.setattr(get_settings(), "provider_mode", "live")
    install_adapter(adapter([], refuse_link=True))
    key = tenant["secret_key"]
    m = make_merchant(client, key, "IN")
    r = client.patch(f"/v1/merchants/{m['id']}", json={"bank": {"holder": "Sharma", "upi_id": "nobody@okbank"}}, headers=auth(key))
    assert r.status_code == 422 and r.json()["error"]["code"] == "settlement_setup_failed" and "VPA not found" in r.json()["error"]["message"]
    got = client.get(f"/v1/merchants/{m['id']}", headers=auth(key)).json()
    assert got["provider_account_id"] is None and got.get("payout_status") in (None, "")


def test_failed_transfer_does_not_undo_the_payment_and_is_retried(client, tenant, monkeypatch):
    monkeypatch.setattr(get_settings(), "provider_mode", "live")
    calls: list = []
    install_adapter(adapter(calls, fail_transfer=True))
    key = tenant["secret_key"]
    m = make_merchant(client, key, "IN")
    client.patch(f"/v1/merchants/{m['id']}", json={"bank": {"holder": "Sharma", "upi_id": "sharma@okbank"}}, headers=auth(key))
    p = pay(client, key, m["id"], 50000).json()
    assert credit(client, p["id"], "evt_9").json()["outcome"] == "applied"
    assert get_payment(client, key, p["id"])["state"] == "captured"
    from app import settlement
    from app.db import SessionLocal
    from app.models import Payment
    with SessionLocal() as db:
        assert db.get(Payment, p["id"]).transfer_state == "failed"
    install_adapter(adapter(calls))
    with SessionLocal() as db:
        assert settlement.retry_pending(db) == 1
        assert db.get(Payment, p["id"]).transfer_state == "done"


def test_registered_business_needs_its_pan(client, tenant, monkeypatch):
    monkeypatch.setattr(get_settings(), "provider_mode", "live")
    install_adapter(adapter([]))
    key = tenant["secret_key"]
    m = make_merchant(client, key, "IN")
    client.patch(f"/v1/merchants/{m['id']}", json={"business_type": "Private Limited"}, headers=auth(key))
    r = client.patch(f"/v1/merchants/{m['id']}", json={"bank": {"holder": "Acme", "upi_id": "acme@okbank"}}, headers=auth(key))
    assert r.json()["error"]["code"] == "pan_required"
