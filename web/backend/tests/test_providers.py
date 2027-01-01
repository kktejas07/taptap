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
    assert p["next_action"]["simulated"] is True  # sk_test_ keys tap on the simulated reader, no physical card needed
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


# ---- Razorpay POS (card tap in India, Wireless Push) -----------------------------------------
def razorpay_pos_adapter(calls, **kw):
    import base64

    from app.providers.razorpay_adapter import RazorpayAdapter

    state = {"paid": False}  # flip to True once the tap on the device has succeeded

    def handler(req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content) if req.content else None
        calls.append((req.method, req.url.path, body, dict(req.headers)))
        if req.method == "POST" and req.url.path == "/v1/orders":
            return httpx.Response(200, json={"id": "order_POS1", "status": "created", "amount": body["amount"],
                                             "currency": body["currency"], "receipt": body.get("receipt")})
        if req.method == "POST" and req.url.path == "/v1/devices/activity":
            return httpx.Response(200, json={"id": "pda_1", "entity": "device.activity", "status": "processing",
                                             "action": (body or {}).get("action")})
        if req.method == "GET" and req.url.path == "/v1/orders/order_POS1":
            status = "authorized" if state["paid"] else "failed"
            return httpx.Response(200, json={"id": "order_POS1", "status": "attempted", "payments": {
                "items": [{"id": "pay_POS1", "status": status, "method": "card", "amount": 50000}]}})
        if req.url.path == "/v1/payments/pay_POS1/refund":
            return httpx.Response(200, json={"id": "rfnd_1", "status": "pending"})
        return httpx.Response(404, json={"error": {"description": "not found"}})

    a = RazorpayAdapter("rzp_test_key", "secret", RZP_SECRET, client=httpx.Client(transport=httpx.MockTransport(handler)), **kw)
    a._key_only_basic = "Basic " + base64.b64encode(b"rzp_test_key:").decode()
    a._pos_paid = state
    return a


def pos_webhook(name, pay_overrides=None, event_id="evt_pos"):
    pay = {"id": "pay_POS1", "status": "authorized", "order_id": "order_POS1", "method": "card",
           "amount": 50000, "currency": "INR", "store_id": "store_42", "device_id": "device_123", "notes": []}
    pay.update(pay_overrides or {})
    return json.dumps({"event": name, "payload": {"payment": {"entity": pay}}}).encode(), event_id


def test_razorpay_pos_end_to_end(client, tenant, monkeypatch):
    monkeypatch.setattr(get_settings(), "provider_mode", "live")
    monkeypatch.setattr(get_settings(), "razorpay_pos_enabled", True)
    calls: list = []
    a = razorpay_pos_adapter(calls)
    install_adapter(a)
    key = tenant["secret_key"]
    m = make_merchant(client, key, "IN", pos_device_id="device_123")

    r = pay(client, key, m["id"], 50000, "INR", "card_tap")
    assert r.status_code == 201
    p = r.json()
    assert p["provider"] == "razorpay" and p["client_token"] is None
    assert p["next_action"] == {"type": "show_pos_tap", "sdk": "razorpay_pos",
                                "order_id": "order_POS1", "device_id": "device_123"}
    (om, opath, obody, _), (_, _, abody, ahdr) = calls[0], calls[1]
    assert opath == "/v1/orders" and obody == {"amount": 50000, "currency": "INR", "receipt": p["id"],
                                               "notes": {"payment_id": p["id"]}}
    assert ahdr["authorization"] == a._key_only_basic  # Device Activity: key id only, no secret
    assert abody["device_id"] == "device_123" and abody["action"] == "initiate_checkout"
    checkout = abody["initiate_checkout"]
    assert checkout["order_id"] == "order_POS1" and checkout["amount"] == 50000 and checkout["type"] == "in_person"
    assert checkout["prefill"] == {"method": "card"} and checkout["name"] == m["name"]

    # A declined tap on the device is not final: the customer can retry while the checkout is open.
    failed, _ = pos_webhook("payment.failed", {"status": "failed", "error_description": "card declined"}, "evt_f1")
    out = client.post("/v1/providers/razorpay/webhook", content=failed, headers={"x-razorpay-signature": rzp_sig(failed)["x-razorpay-signature"], "x-razorpay-event-id": "evt_f1"})
    assert out.json()["outcome"] == "ignored"
    assert get_payment(client, key, p["id"])["state"] == "requires_action"

    authorized, _ = pos_webhook("payment.authorized", event_id="evt_a1")
    hdrs = {"x-razorpay-signature": rzp_sig(authorized)["x-razorpay-signature"], "x-razorpay-event-id": "evt_a1"}
    assert client.post("/v1/providers/razorpay/webhook", content=authorized, headers=hdrs).json()["outcome"] == "applied"
    assert get_payment(client, key, p["id"])["state"] == "captured"
    a._pos_paid["paid"] = True  # the device now reports the payment as authorized (refund lookup below)

    refund = client.post("/v1/refunds", json={"payment_id": p["id"], "amount_minor": 20000}, headers=auth(key)).json()
    assert refund["state"] == "pending"
    assert calls[-1][1] == "/v1/payments/pay_POS1/refund"  # POS order resolved to the Razorpay payment id
    assert calls[-2][1] == "/v1/orders/order_POS1"

    done = json.dumps({"event": "refund.processed", "payload": {"refund": {"entity": {
        "id": "rfnd_1", "receipt": refund["id"], "status": "processed"}}}}).encode()
    out = client.post("/v1/providers/razorpay/webhook", content=done, headers={**rzp_sig(done), "x-razorpay-event-id": "evt_r1"})
    assert out.json()["outcome"] == "applied"
    assert get_payment(client, key, p["id"])["state"] == "partially_refunded"


def test_razorpay_pos_poll_reconciles_without_webhook(client, tenant, monkeypatch):
    """If the webhook cannot reach the server, polling the payment (which the app does every 2s) still
    learns the tap happened, via Razorpay's fetch-order fallback."""
    monkeypatch.setattr(get_settings(), "provider_mode", "live")
    monkeypatch.setattr(get_settings(), "razorpay_pos_enabled", True)
    calls: list = []
    a = razorpay_pos_adapter(calls)
    install_adapter(a)
    key = tenant["secret_key"]
    m = make_merchant(client, key, "IN", pos_device_id="device_123")
    p = pay(client, key, m["id"], 50000, "INR", "card_tap").json()
    a._pos_paid["paid"] = True  # customer taps on the device; no webhook ever arrives
    got = get_payment(client, key, p["id"])
    assert got["state"] == "captured"
    assert calls[-1][1] == "/v1/orders/order_POS1"  # the reconcile poll, not a webhook
    assert got["ledger_balance"]["provider_receivable"] == 50000


def test_razorpay_pos_cancel_closes_the_device_checkout(client, tenant, monkeypatch):
    monkeypatch.setattr(get_settings(), "provider_mode", "live")
    monkeypatch.setattr(get_settings(), "razorpay_pos_enabled", True)
    calls: list = []
    a = razorpay_pos_adapter(calls)
    install_adapter(a)
    key = tenant["secret_key"]
    m = make_merchant(client, key, "IN", pos_device_id="device_123")
    p = pay(client, key, m["id"], 10000, "INR", "card_tap").json()
    assert client.post(f"/v1/payments/{p['id']}/cancel", headers=auth(key)).json()["state"] == "cancelled"
    _, path, sent, headers = calls[-1]
    assert path == "/v1/devices/activity" and sent == {"device_id": "device_123", "action": "close_checkout"}
    assert headers["authorization"] == a._key_only_basic


def test_razorpay_pos_needs_a_device_and_a_rupee(client, tenant, monkeypatch):
    monkeypatch.setattr(get_settings(), "provider_mode", "live")
    monkeypatch.setattr(get_settings(), "razorpay_pos_enabled", True)
    install_adapter(razorpay_pos_adapter([]))  # no default device configured on the adapter
    key = tenant["secret_key"]
    m = make_merchant(client, key, "IN")  # and none on the merchant either
    r = pay(client, key, m["id"], 10000, "INR", "card_tap")
    assert r.status_code == 502 and "POS device is not configured" in r.json()["error"]["message"]

    m2 = make_merchant(client, key, "IN", pos_device_id="device_123")
    assert pay(client, key, m2["id"], 50, "INR", "card_tap").status_code == 502  # below the 100 paise minimum


def test_razorpay_qr_closed_cancels_unpaid_but_ignores_paid(client, tenant, monkeypatch):
    from app.db import SessionLocal
    from app.models import Payment
    from app.providers.razorpay_adapter import RazorpayAdapter

    monkeypatch.setattr(get_settings(), "provider_mode", "live")
    state = {"paid": False}

    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/v1/payments/qr_codes":
            return httpx.Response(200, json={"id": "qr_ABC", "image_url": "https://x/qr.png", "image_content": "upi://pay?pa=x"})
        if req.url.path == "/v1/payments/qr_codes/qr_ABC/payments":
            items = [{"id": "pay_XYZ", "status": "captured"}] if state["paid"] else []
            return httpx.Response(200, json={"items": items})
        return httpx.Response(404)

    install_adapter(RazorpayAdapter("rzp_test_k", "s", RZP_SECRET, client=httpx.Client(transport=httpx.MockTransport(handler))))
    key = tenant["secret_key"]
    m = make_merchant(client, key, "IN")
    p = pay(client, key, m["id"], 10000, "INR", "upi_qr").json()

    paid_closed = json.dumps({"event": "qr_code.closed", "payload": {"qr_code": {
        "entity": {"id": "qr_ABC", "payments_count_received": 1, "payments_amount_received": 10000,
                   "notes": {"payment_id": p["id"]}}}}}).encode()
    r = client.post("/v1/providers/razorpay/webhook", content=paid_closed,
                    headers={**rzp_sig(paid_closed), "x-razorpay-event-id": "evt_qr_paid_closed"})
    assert r.json()["outcome"] == "ignored"
    with SessionLocal() as db:
        assert db.get(Payment, p["id"]).state == "requires_action"

    unpaid_closed = json.dumps({"event": "qr_code.closed", "payload": {"qr_code": {
        "entity": {"id": "qr_ABC", "payments_count_received": 0, "payments_amount_received": 0,
                   "notes": {"payment_id": p["id"]}}}}}).encode()
    r = client.post("/v1/providers/razorpay/webhook", content=unpaid_closed,
                    headers={**rzp_sig(unpaid_closed), "x-razorpay-event-id": "evt_qr_unpaid_closed"})
    assert r.json()["outcome"] == "applied"
    assert get_payment(client, key, p["id"])["state"] == "cancelled"


def test_razorpay_qr_cancel_already_closed_checks_paid():
    import pytest

    from app.providers.base import ProviderError
    from app.providers.razorpay_adapter import RazorpayAdapter

    state = {"paid": False}

    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/v1/payments/qr_codes/qr_1/close":
            return httpx.Response(400, json={"error": {"description": "QR Code is already closed"}})
        if req.url.path == "/v1/payments/qr_codes/qr_1/payments":
            items = [{"id": "pay_1", "status": "captured"}] if state["paid"] else []
            return httpx.Response(200, json={"items": items})
        return httpx.Response(404)

    a = RazorpayAdapter("rzp_test_k", "s", RZP_SECRET, client=httpx.Client(transport=httpx.MockTransport(handler)))
    a.cancel("qr_1", None)  # unpaid + already closed -> succeeds idempotently
    state["paid"] = True
    with pytest.raises(ProviderError, match="already paid"):
        a.cancel("qr_1", None)  # paid + already closed -> refuse to cancel


def test_razorpay_qr_poll_reconciles_without_webhook(client, tenant, monkeypatch):
    from app.providers.razorpay_adapter import RazorpayAdapter

    monkeypatch.setattr(get_settings(), "provider_mode", "live")
    calls: list = []

    def handler(req: httpx.Request) -> httpx.Response:
        calls.append((req.method, req.url.path))
        if req.url.path == "/v1/payments/qr_codes":
            return httpx.Response(200, json={"id": "qr_POLL1", "image_url": "https://x/qr.png", "image_content": "upi://pay?pa=x"})
        if req.url.path == "/v1/payments/qr_codes/qr_POLL1/payments":
            return httpx.Response(200, json={"items": [{"id": "pay_QR1", "status": "captured"}]})
        return httpx.Response(404)

    install_adapter(RazorpayAdapter("rzp_test_k", "s", RZP_SECRET, client=httpx.Client(transport=httpx.MockTransport(handler))))
    key = tenant["secret_key"]
    m = make_merchant(client, key, "IN")
    p = pay(client, key, m["id"], 25000, "INR", "upi_qr").json()
    got = get_payment(client, key, p["id"])
    assert got["state"] == "captured"
    assert ("GET", "/v1/payments/qr_codes/qr_POLL1/payments") in calls


def test_razorpay_transfer_account_and_dispute_webhooks(client, tenant, monkeypatch):
    from app.db import SessionLocal
    from app.models import Merchant, Payment

    monkeypatch.setattr(get_settings(), "provider_mode", "live")
    install_adapter(razorpay_adapter([]))
    key = tenant["secret_key"]
    m = make_merchant(client, key, "IN")
    p = pay(client, key, m["id"], 40000, "INR", "upi_qr").json()

    # Seed linked account + transfer ref as Route would have done.
    with SessionLocal() as db:
        mm = db.get(Merchant, m["id"])
        mm.provider_account_id = "acc_SHOP99"
        mm.route_status = "activated"
        pp = db.get(Payment, p["id"])
        pp.transfer_ref = "trf_99"
        pp.transfer_state = "done"
        db.commit()

    # transfer.failed flips transfer_state -> failed
    trf_fail = json.dumps({"event": "transfer.failed", "payload": {"transfer": {
        "entity": {"id": "trf_99", "status": "failed", "failure_reason": "bank_rejected",
                   "notes": {"payment_id": p["id"]}}}}}).encode()
    assert client.post("/v1/providers/razorpay/webhook", content=trf_fail,
                       headers={**rzp_sig(trf_fail), "x-razorpay-event-id": "evt_trf_fail"}).json()["outcome"] == "applied"
    with SessionLocal() as db:
        assert db.get(Payment, p["id"]).transfer_state == "failed"

    # transfer.processed flips transfer_state -> done
    trf_ok = json.dumps({"event": "transfer.processed", "payload": {"transfer": {
        "entity": {"id": "trf_99", "status": "processed", "notes": {"payment_id": p["id"]}}}}}).encode()
    assert client.post("/v1/providers/razorpay/webhook", content=trf_ok,
                       headers={**rzp_sig(trf_ok), "x-razorpay-event-id": "evt_trf_ok"}).json()["outcome"] == "applied"
    with SessionLocal() as db:
        assert db.get(Payment, p["id"]).transfer_state == "done"

    # account.suspended updates merchant.route_status
    acc_susp = json.dumps({"event": "account.suspended", "payload": {"account": {
        "entity": {"id": "acc_SHOP99", "status": "suspended"}}}}).encode()
    assert client.post("/v1/providers/razorpay/webhook", content=acc_susp,
                       headers={**rzp_sig(acc_susp), "x-razorpay-event-id": "evt_acc_susp"}).json()["outcome"] == "applied"
    with SessionLocal() as db:
        assert db.get(Merchant, m["id"]).route_status == "suspended"

    # payment.dispute.created flags needs_review
    disp = json.dumps({"event": "payment.dispute.created", "payload": {"dispute": {
        "entity": {"id": "disp_1", "payment_id": "pay_XYZ", "reason_code": "fraudulent",
                   "notes": {"payment_id": p["id"]}}}}}).encode()
    assert client.post("/v1/providers/razorpay/webhook", content=disp,
                       headers={**rzp_sig(disp), "x-razorpay-event-id": "evt_disp_1"}).json()["outcome"] == "needs_review"
    got = get_payment(client, key, p["id"])
    assert got["needs_review"] is True
    assert any(e["type"] == "dispute_created" for e in got["events"])

    # payment.dispute.won logs outcome
    disp_won = json.dumps({"event": "payment.dispute.won", "payload": {"dispute": {
        "entity": {"id": "disp_1", "payment_id": "pay_XYZ", "notes": {"payment_id": p["id"]}}}}}).encode()
    assert client.post("/v1/providers/razorpay/webhook", content=disp_won,
                       headers={**rzp_sig(disp_won), "x-razorpay-event-id": "evt_disp_won"}).json()["outcome"] == "applied"
    assert any(e["type"] == "dispute_won" for e in get_payment(client, key, p["id"])["events"])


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
