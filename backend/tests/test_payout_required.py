import pytest
from helpers import auth

from app.config import get_settings
from test_tap import add_upi, shop


@pytest.fixture(autouse=True)
def on(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "auth_dev_codes", True)
    monkeypatch.setattr(s, "require_payout", True)


def charge(client, t, m, key="idem-12345678"):
    return client.post("/v1/payments", json={"merchant_id": m["id"], "amount_minor": 5000, "currency": "INR", "method": "upi_qr"},
                       headers={**auth(t), "Idempotency-Key": key})


def test_no_payments_until_there_is_somewhere_to_send_the_money(client):
    t, m = shop(client, "a@example.com")
    r = charge(client, t, m)
    assert r.status_code == 403 and r.json()["error"]["code"] == "payout_required"
    add_upi(client, t, m, "Raju Kumar")
    assert charge(client, t, m, "idem-22222222").status_code == 201


def test_rejected_payout_pauses_payments_until_corrected(client):
    t, m = shop(client, "a@example.com")
    add_upi(client, t, m, "Raju Kumar")
    from app.db import SessionLocal
    from app.models import Merchant
    with SessionLocal() as db:
        db.get(Merchant, m["id"]).bank_status = "rejected"
        db.commit()
    r = charge(client, t, m)
    assert r.status_code == 403 and r.json()["error"]["code"] == "payout_rejected"
    add_upi(client, t, m, "Raju Kumar", upi="new@okicici")  # corrected details go back to "submitted"
    assert charge(client, t, m, "idem-33333333").status_code == 201


def test_health_says_when_payments_are_only_practice(client, monkeypatch):
    assert client.get("/health").json()["test_mode"] is True
    monkeypatch.setattr(get_settings(), "provider_mode", "live")
    assert client.get("/health").json()["test_mode"] is False


def test_health_reports_gateway_configuration_without_secrets(client, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "stripe_secret_key", "sk_live_should_not_leak")
    monkeypatch.setattr(s, "stripe_webhook_secret", "whsec_should_not_leak")
    monkeypatch.setattr(s, "razorpay_key_id", "rzp_live_should_not_leak")
    monkeypatch.setattr(s, "razorpay_key_secret", "rzpsecret_should_not_leak")
    monkeypatch.setattr(s, "razorpay_webhook_secret", "rzpwhsec_should_not_leak")
    monkeypatch.setattr(s, "razorpay_pos_enabled", True)
    r = client.get("/health")
    body = r.json()
    assert body["stripe_configured"] is True and body["razorpay_configured"] is True
    assert body["razorpay_pos_enabled"] is True
    assert "should_not_leak" not in r.text
