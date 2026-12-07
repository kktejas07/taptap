import hashlib
import hmac
import json

import httpx
from helpers import auth, make_merchant, pay

from app import webhooks_out
from app.db import SessionLocal
from app.models import WebhookDelivery


def test_device_key_is_scoped_to_one_merchant_and_cannot_refund(client, tenant):
    key = tenant["secret_key"]
    a = make_merchant(client, key, "IN")
    b = make_merchant(client, key, "IN")
    token = client.post(f"/v1/merchants/{a['id']}/device_tokens", headers=auth(key)).json()["token"]
    assert token.startswith("dk_")

    ok = pay(client, token, a["id"], 10000)
    assert ok.status_code == 201
    assert pay(client, token, b["id"], 10000).status_code == 403  # another merchant of the same tenant

    refund = client.post("/v1/refunds", json={"payment_id": ok.json()["id"]}, headers=auth(token))
    assert refund.status_code == 403  # device keys cannot refund
    assert client.post("/v1/webhook_endpoints", json={"url": "https://x.test/h"}, headers=auth(token)).status_code == 403


def test_other_tenant_cannot_see_payment(client, tenant):
    key = tenant["secret_key"]
    m = make_merchant(client, key, "IN")
    p = pay(client, key, m["id"], 10000).json()
    other = client.post("/v1/admin/tenants", json={"name": "Other"}, headers={"X-Admin-Token": "test-admin"}).json()
    r = client.get(f"/v1/payments/{p['id']}", headers=auth(other["secret_key"]))
    assert r.status_code == 404


def test_outbound_webhook_is_signed_delivered_and_retried(client, tenant):
    key = tenant["secret_key"]
    ep = client.post("/v1/webhook_endpoints", json={"url": "https://dev.test/hook"}, headers=auth(key)).json()
    m = make_merchant(client, key, "IN")
    pay(client, key, m["id"], 10000)  # queues payment.requires_action

    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["body"] = request.content.decode()
        seen["sig"] = request.headers["x-tappay-signature"]
        return httpx.Response(200)

    with SessionLocal() as db:
        assert webhooks_out.deliver_due(db, httpx.Client(transport=httpx.MockTransport(handler))) == 1

    t, v1 = (part.split("=", 1)[1] for part in seen["sig"].split(","))
    expected = hmac.new(ep["secret"].encode(), f"{t}.{seen['body']}".encode(), hashlib.sha256).hexdigest()
    assert hmac.compare_digest(v1, expected)
    assert json.loads(seen["body"])["type"] == "payment.requires_action"

    # failing endpoint: stays pending, attempt counted, next try is in the future
    pay(client, key, m["id"], 20000)
    with SessionLocal() as db:
        webhooks_out.deliver_due(db, httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(500))))
        d = db.query(WebhookDelivery).filter(WebhookDelivery.status == "pending").one()
        assert d.attempts == 1 and d.last_error == "http 500"
        assert db.query(WebhookDelivery).filter(WebhookDelivery.status == "delivered").count() == 1
