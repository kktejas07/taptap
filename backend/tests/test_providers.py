"""Adapters run against httpx mock transports that imitate the provider APIs. These prove our request
shapes, signature checks and event mapping; they do not prove the real providers accept them."""
import hashlib
import hmac
import json
import time
from urllib.parse import parse_qs

import httpx
import pytest
from helpers import auth, get_payment, make_merchant, pay

from app.config import get_settings
from app.providers import install_adapter
from app.providers.base import WebhookVerificationError
from app.providers.phonepe_adapter import PhonePeAdapter
from app.providers.stripe_adapter import StripeAdapter

WHSEC = "whsec_test"


def stripe_sig(body: bytes, secret=WHSEC, ts=None) -> str:
    ts = ts or int(time.time())
    return f"t={ts},v1=" + hmac.new(secret.encode(), f"{ts}.".encode() + body, hashlib.sha256).hexdigest()


def stripe_adapter(calls):
    def handler(req: httpx.Request) -> httpx.Response:
        form = {k: v[0] for k, v in parse_qs(req.content.decode()).items()}
        calls.append((req.method, req.url.path, form, dict(req.headers)))
        if req.url.path == "/v1/payment_intents":
            return httpx.Response(200, json={"id": "pi_123", "client_secret": "pi_123_secret_abc"})
        if req.url.path == "/v1/refunds":
            return httpx.Response(200, json={"id": "re_1", "status": "succeeded"})
        return httpx.Response(404, json={"error": {"message": "nope"}})

    return StripeAdapter("sk_test_x", WHSEC, client=httpx.Client(transport=httpx.MockTransport(handler)))


# ---- Stripe -----------------------------------------------------------------------------------
def test_stripe_end_to_end_us_card_tap(client, tenant, monkeypatch):
    monkeypatch.setattr(get_settings(), "provider_mode", "live")
    calls: list = []
    install_adapter(stripe_adapter(calls))
    key = tenant["secret_key"]
    m = make_merchant(client, key, "US", provider_account_id="acct_42")

    r = pay(client, key, m["id"], 2500, "USD", "card_tap")
    assert r.status_code == 201
    p = r.json()
    assert p["client_token"] == "pi_123_secret_abc" and p["next_action"]["sdk"] == "stripe_terminal"
    method, path, form, headers = calls[0]
    assert form["amount"] == "2500" and form["currency"] == "usd"
    assert form["payment_method_types[]"] == "card_present" and form["metadata[payment_id]"] == p["id"]
    assert headers["stripe-account"] == "acct_42" and headers["authorization"] == "Bearer sk_test_x"

    event = json.dumps({"id": "evt_s1", "type": "payment_intent.succeeded",
                        "data": {"object": {"id": "pi_123", "metadata": {"payment_id": p["id"]}}}}).encode()
    hook = client.post("/v1/providers/stripe/webhook", content=event, headers={"Stripe-Signature": stripe_sig(event)})
    assert hook.json()["outcome"] == "applied"
    assert get_payment(client, key, p["id"])["state"] == "captured"

    refund = client.post("/v1/refunds", json={"payment_id": p["id"], "amount_minor": 500}, headers=auth(key))
    assert refund.json()["state"] == "succeeded"
    assert calls[-1][2]["payment_intent"] == "pi_123" and calls[-1][2]["amount"] == "500"


def test_stripe_webhook_rejects_bad_signature_and_stale_timestamp(client):
    install_adapter(stripe_adapter([]))
    body = b'{"id":"evt_1","type":"payment_intent.succeeded","data":{"object":{}}}'
    bad = client.post("/v1/providers/stripe/webhook", content=body, headers={"Stripe-Signature": stripe_sig(body, "wrong")})
    assert bad.status_code == 400 and bad.json()["error"]["code"] == "invalid_signature"
    stale = client.post("/v1/providers/stripe/webhook", content=body,
                        headers={"Stripe-Signature": stripe_sig(body, ts=int(time.time()) - 3600)})
    assert stale.status_code == 400
    assert client.post("/v1/providers/stripe/webhook", content=body).status_code == 400  # no header at all


def test_stripe_failure_events_map_correctly():
    a = stripe_adapter([])
    body = json.dumps({"id": "evt_f", "type": "payment_intent.payment_failed", "data": {"object": {
        "id": "pi_9", "metadata": {"payment_id": "pay_1"}, "last_payment_error": {"message": "Card declined"}}}}).encode()
    ev = a.parse_webhook({"stripe-signature": stripe_sig(body)}, body)
    assert (ev.kind, ev.payment_id, ev.failure_reason) == ("payment.declined", "pay_1", "Card declined")


# ---- PhonePe ----------------------------------------------------------------------------------
PP_USER, PP_PASS = "hookuser", "hookpass"


def phonepe_adapter(calls):
    def handler(req: httpx.Request) -> httpx.Response:
        calls.append((req.method, str(req.url), req.content.decode(), dict(req.headers)))
        if req.url.path.endswith("/v1/oauth/token"):
            return httpx.Response(200, json={"access_token": "tok_1", "expires_at": time.time() + 3600, "token_type": "O-Bearer"})
        if req.url.path.endswith("/payments/v2/pay"):
            return httpx.Response(200, json={"orderId": "OMO123", "state": "CREATED",
                                             "intentUrl": "upi://pay?pa=m@bank&am=500.00", "qrData": "QR"})
        if req.url.path.endswith("/payments/v2/refund"):
            return httpx.Response(200, json={"refundId": "OMR9", "state": "PENDING"})
        return httpx.Response(404)

    return PhonePeAdapter("cid", "1", "csecret", PP_USER, PP_PASS, client=httpx.Client(transport=httpx.MockTransport(handler)))


def pp_auth() -> dict:
    return {"authorization": hashlib.sha256(f"{PP_USER}:{PP_PASS}".encode()).hexdigest()}


def test_phonepe_upi_end_to_end_with_async_refund(client, tenant, monkeypatch):
    monkeypatch.setattr(get_settings(), "provider_mode", "live")
    monkeypatch.setattr(get_settings(), "india_upi_provider", "phonepe")
    calls: list = []
    install_adapter(phonepe_adapter(calls))
    key = tenant["secret_key"]
    m = make_merchant(client, key, "IN")

    r = pay(client, key, m["id"], 50000, "INR", "upi_qr")
    assert r.status_code == 201
    p = r.json()
    assert p["provider"] == "phonepe" and p["next_action"]["intent_url"].startswith("upi://pay")

    token_call, pay_call = calls[0], calls[1]
    assert "grant_type=client_credentials" in token_call[2]
    assert pay_call[3]["authorization"] == "O-Bearer tok_1"
    sent = json.loads(pay_call[2])
    assert sent["merchantOrderId"] == p["id"] and sent["amount"] == 50000
    assert sent["paymentFlow"] == {"type": "PG", "paymentMode": {"type": "UPI_QR"}}

    done = json.dumps({"event": "pg.order.completed", "payload": {
        "orderId": "OMO123", "merchantOrderId": p["id"], "state": "COMPLETED", "amount": 50000}}).encode()
    assert client.post("/v1/providers/phonepe/webhook", content=done, headers=pp_auth()).json()["outcome"] == "applied"
    assert get_payment(client, key, p["id"])["state"] == "captured"

    refund = client.post("/v1/refunds", json={"payment_id": p["id"]}, headers=auth(key)).json()
    assert refund["state"] == "pending"  # PhonePe completes refunds asynchronously
    assert get_payment(client, key, p["id"])["state"] == "captured"
    sent_refund = json.loads(calls[-1][2])
    assert sent_refund == {"merchantRefundId": refund["id"], "originalMerchantOrderId": p["id"], "amount": 50000}

    rdone = json.dumps({"event": "pg.refund.completed", "payload": {
        "merchantRefundId": refund["id"], "refundId": "OMR9", "state": "COMPLETED", "amount": 50000}}).encode()
    assert client.post("/v1/providers/phonepe/webhook", content=rdone, headers=pp_auth()).json()["outcome"] == "applied"
    assert get_payment(client, key, p["id"])["state"] == "refunded"


def test_phonepe_rejects_unauthorised_webhook_and_tiny_amounts(client, tenant, monkeypatch):
    install_adapter(phonepe_adapter([]))
    body = b'{"event":"pg.order.completed","payload":{"orderId":"x","merchantOrderId":"y","state":"COMPLETED"}}'
    bad = client.post("/v1/providers/phonepe/webhook", content=body, headers={"authorization": "deadbeef"})
    assert bad.status_code == 400
    with pytest.raises(WebhookVerificationError):
        phonepe_adapter([]).parse_webhook({}, body)

    monkeypatch.setattr(get_settings(), "provider_mode", "live")
    monkeypatch.setattr(get_settings(), "india_upi_provider", "phonepe")
    key = tenant["secret_key"]
    m = make_merchant(client, key, "IN")
    r = pay(client, key, m["id"], 50, "INR", "upi_qr")  # below PhonePe's 100 paise minimum
    assert r.status_code == 502 and "100 paise" in r.json()["error"]["message"]


# ---- Razorpay ---------------------------------------------------------------------------------
RZP_SECRET = "rzp_whsec"


def rzp_sig(body: bytes, secret=RZP_SECRET) -> dict:
    return {"x-razorpay-signature": hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()}


def razorpay_adapter(calls, qr_has_content=True):
    import base64

    from app.providers.razorpay_adapter import RazorpayAdapter

    def handler(req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content) if req.content else None
        calls.append((req.method, req.url.path, body, dict(req.headers)))
        if req.method == "POST" and req.url.path == "/v1/payments/qr_codes":
            out = {"id": "qr_ABC", "image_url": "https://rzp.io/i/qr.png", "status": "active"}
            if qr_has_content:
                out["image_content"] = "upi://pay?pa=rzp@icici&am=500.00"
            return httpx.Response(200, json=out)
        if req.url.path == "/v1/payments/qr_codes/qr_ABC/payments":
            return httpx.Response(200, json={"items": [{"id": "pay_XYZ", "status": "captured"}]})
        if req.url.path == "/v1/payments/qr_codes/qr_ABC/close":
            return httpx.Response(200, json={"id": "qr_ABC", "status": "closed"})
        if req.url.path == "/v1/payments/pay_XYZ/refund":
            return httpx.Response(200, json={"id": "rfnd_1", "status": "pending"})
        return httpx.Response(404, json={"error": {"description": "not found"}})

    a = RazorpayAdapter("rzp_test_key", "secret", RZP_SECRET, client=httpx.Client(transport=httpx.MockTransport(handler)))
    a._basic = "Basic " + base64.b64encode(b"rzp_test_key:secret").decode()
    return a


def test_razorpay_upi_end_to_end(client, tenant, monkeypatch):
    monkeypatch.setattr(get_settings(), "provider_mode", "live")  # india_upi_provider defaults to razorpay
    calls: list = []
    a = razorpay_adapter(calls)
    install_adapter(a)
    key = tenant["secret_key"]
    m = make_merchant(client, key, "IN")

    r = pay(client, key, m["id"], 50000, "INR", "upi_qr")
    assert r.status_code == 201
    p = r.json()
    assert p["provider"] == "razorpay" and p["next_action"]["image_url"].startswith("https://")
    assert p["next_action"]["intent_url"].startswith("upi://pay")
    method, path, sent, headers = calls[0]
    assert headers["authorization"] == a._basic  # HTTP Basic key_id:key_secret
    assert sent["type"] == "upi_qr" and sent["usage"] == "single_use" and sent["fixed_amount"] is True
    assert sent["payment_amount"] == 50000 and sent["notes"] == {"payment_id": p["id"]}
    assert sent["close_by"] > time.time() + 120

    credited = json.dumps({"event": "qr_code.credited", "payload": {
        "qr_code": {"entity": {"id": "qr_ABC", "notes": {"payment_id": p["id"]}}},
        "payment": {"entity": {"id": "pay_XYZ", "status": "captured", "amount": 50000}}}}).encode()
    hdrs = {**rzp_sig(credited), "x-razorpay-event-id": "evt_1"}
    assert client.post("/v1/providers/razorpay/webhook", content=credited, headers=hdrs).json()["outcome"] == "applied"
    assert client.post("/v1/providers/razorpay/webhook", content=credited, headers=hdrs).json()["outcome"] == "duplicate"
    assert get_payment(client, key, p["id"])["state"] == "captured"

    refund = client.post("/v1/refunds", json={"payment_id": p["id"], "amount_minor": 20000}, headers=auth(key)).json()
    assert refund["state"] == "pending"
    refund_call = calls[-1]
    assert refund_call[1] == "/v1/payments/pay_XYZ/refund"  # QR id resolved to the Razorpay payment id
    assert refund_call[2]["amount"] == 20000 and refund_call[2]["receipt"] == refund["id"]

    done = json.dumps({"event": "refund.processed", "payload": {"refund": {"entity": {
        "id": "rfnd_1", "receipt": refund["id"], "status": "processed"}}}}).encode()
    out = client.post("/v1/providers/razorpay/webhook", content=done, headers={**rzp_sig(done), "x-razorpay-event-id": "evt_2"})
    assert out.json()["outcome"] == "applied"
    assert get_payment(client, key, p["id"])["state"] == "partially_refunded"


def test_razorpay_cancel_closes_the_qr(client, tenant, monkeypatch):
    monkeypatch.setattr(get_settings(), "provider_mode", "live")
    calls: list = []
    install_adapter(razorpay_adapter(calls))
    key = tenant["secret_key"]
    m = make_merchant(client, key, "IN")
    p = pay(client, key, m["id"], 10000, "INR", "upi_qr").json()
    assert client.post(f"/v1/payments/{p['id']}/cancel", headers=auth(key)).json()["state"] == "cancelled"
    assert calls[-1][1] == "/v1/payments/qr_codes/qr_ABC/close"


def test_razorpay_rejects_bad_signature_and_unsupported_input(client, tenant, monkeypatch):
    install_adapter(razorpay_adapter([]))
    body = b'{"event":"qr_code.credited","payload":{}}'
    assert client.post("/v1/providers/razorpay/webhook", content=body, headers=rzp_sig(body, "wrong")).status_code == 400
    assert client.post("/v1/providers/razorpay/webhook", content=body).status_code == 400

    monkeypatch.setattr(get_settings(), "provider_mode", "live")
    key = tenant["secret_key"]
    m = make_merchant(client, key, "IN")
    assert pay(client, key, m["id"], 50, "INR", "upi_qr").status_code == 502  # below 100 paise
    # Razorpay's QR API has no intent link, so upi_intent is refused instead of sent to the wrong gateway
    r = pay(client, key, m["id"], 10000, "INR", "upi_intent")
    assert r.status_code == 422 and r.json()["error"]["code"] == "method_unavailable"


def test_razorpay_non_captured_credit_is_ignored():
    a = razorpay_adapter([])
    body = json.dumps({"event": "qr_code.credited", "payload": {
        "qr_code": {"entity": {"id": "qr_ABC"}}, "payment": {"entity": {"id": "pay_1", "status": "failed"}}}}).encode()
    assert a.parse_webhook(rzp_sig(body), body).kind == "ignored"


def test_connection_token_returns_secret_and_location(client, tenant, monkeypatch):
    monkeypatch.setattr(get_settings(), "provider_mode", "live")

    def handler(req: httpx.Request) -> httpx.Response:
        assert req.url.path == "/v1/terminal/connection_tokens"
        return httpx.Response(200, json={"secret": "pst_test_123"})

    install_adapter(StripeAdapter("sk_test_x", WHSEC, client=httpx.Client(transport=httpx.MockTransport(handler))))
    key = tenant["secret_key"]
    m = make_merchant(client, key, "US", terminal_location_id="tml_abc")
    token = client.post(f"/v1/merchants/{m['id']}/device_tokens", headers=auth(key)).json()["token"]
    r = client.post(f"/v1/terminal/connection_token?merchant_id={m['id']}", headers=auth(token))
    assert r.json() == {"secret": "pst_test_123", "location_id": "tml_abc"}
