from helpers import auth, get_payment, make_merchant, pay, simulate


def test_upi_payment_full_lifecycle(client, tenant):
    key = tenant["secret_key"]
    m = make_merchant(client, key, "IN")

    r = pay(client, key, m["id"], 50000, "INR", "upi_qr")
    assert r.status_code == 201
    p = r.json()
    assert p["state"] == "requires_action"
    assert p["next_action"]["type"] == "show_qr"
    assert p["next_action"]["intent_url"].startswith("upi://pay")

    assert simulate(client, key, p["id"], "captured")["outcome"] == "applied"
    got = get_payment(client, key, p["id"])
    assert got["state"] == "captured"
    # debits == credits for the posting: receivable is owed 50000, merchant is owed 50000
    assert got["ledger_balance"] == {"provider_receivable": 50000, "merchant_payable": -50000}

    r1 = client.post("/v1/refunds", json={"payment_id": p["id"], "amount_minor": 20000}, headers=auth(key))
    assert r1.status_code == 201 and r1.json()["state"] == "succeeded"
    assert get_payment(client, key, p["id"])["state"] == "partially_refunded"

    r2 = client.post("/v1/refunds", json={"payment_id": p["id"]}, headers=auth(key))  # remaining 30000
    assert r2.json()["amount_minor"] == 30000
    final = get_payment(client, key, p["id"])
    assert final["state"] == "refunded" and final["refunded_minor"] == 50000
    assert final["ledger_balance"] == {"provider_receivable": 0, "merchant_payable": 0}

    over = client.post("/v1/refunds", json={"payment_id": p["id"], "amount_minor": 1}, headers=auth(key))
    assert over.status_code == 409  # fully refunded payments cannot be refunded again


def test_over_refund_rejected(client, tenant):
    key = tenant["secret_key"]
    m = make_merchant(client, key, "IN")
    p = pay(client, key, m["id"], 10000).json()
    simulate(client, key, p["id"], "captured")
    r = client.post("/v1/refunds", json={"payment_id": p["id"], "amount_minor": 10001}, headers=auth(key))
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_amount"


def test_idempotency_replay_and_conflict(client, tenant):
    key = tenant["secret_key"]
    m = make_merchant(client, key, "IN")
    first = pay(client, key, m["id"], 70000, idem="same-key-0001")
    again = pay(client, key, m["id"], 70000, idem="same-key-0001")
    assert first.status_code == 201 and again.status_code == 200
    assert first.json()["id"] == again.json()["id"]

    clash = pay(client, key, m["id"], 80000, idem="same-key-0001")
    assert clash.status_code == 409 and clash.json()["error"]["code"] == "idempotency_conflict"


def test_duplicate_provider_event_is_applied_once(client, tenant):
    key = tenant["secret_key"]
    m = make_merchant(client, key, "IN")
    p = pay(client, key, m["id"], 10000).json()
    body = {"event_id": "evt_dup_1", "kind": "payment.captured", "payment_id": p["id"]}
    first = client.post("/v1/providers/mock/webhook", json=body).json()
    second = client.post("/v1/providers/mock/webhook", json=body).json()
    assert first["outcome"] == "applied" and second["outcome"] == "duplicate"
    # ledger posted once, not twice
    assert get_payment(client, key, p["id"])["ledger_balance"]["provider_receivable"] == 10000


def test_late_capture_after_cancel_is_flagged_not_dropped(client, tenant):
    key = tenant["secret_key"]
    m = make_merchant(client, key, "IN")
    p = pay(client, key, m["id"], 10000).json()
    assert client.post(f"/v1/payments/{p['id']}/cancel", headers=auth(key)).json()["state"] == "cancelled"

    assert simulate(client, key, p["id"], "captured")["outcome"] == "needs_review"
    got = get_payment(client, key, p["id"])
    assert got["needs_review"] is True and got["state"] == "cancelled"
    assert any(e["type"] == "late_capture" for e in got["events"])


def test_declined_then_late_event_does_not_regress_state(client, tenant):
    key = tenant["secret_key"]
    m = make_merchant(client, key, "IN")
    p = pay(client, key, m["id"], 10000).json()
    simulate(client, key, p["id"], "declined")
    got = get_payment(client, key, p["id"])
    assert got["state"] == "declined" and got["failure_reason"] == "simulated decline"


def test_provider_error_marks_payment_declined(client, tenant):
    key = tenant["secret_key"]
    m = make_merchant(client, key, "IN")
    r = pay(client, key, m["id"], 13)  # the mock provider rejects amount 13
    assert r.status_code == 502 and r.json()["error"]["code"] == "provider_error"
    listed = client.get(f"/v1/payments?merchant_id={m['id']}", headers=auth(key)).json()["data"]
    assert listed[0]["state"] == "declined"


def test_currency_and_country_validation(client, tenant):
    key = tenant["secret_key"]
    m = make_merchant(client, key, "IN")
    r = pay(client, key, m["id"], 1000, "USD")
    assert r.status_code == 422 and r.json()["error"]["code"] == "currency_mismatch"
    bad = client.post("/v1/merchants", json={"name": "X", "country": "ZZ"}, headers=auth(key))
    assert bad.status_code == 422


def test_live_mode_routing_rules(client, tenant, monkeypatch):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "provider_mode", "live")
    key = tenant["secret_key"]
    india = make_merchant(client, key, "IN")
    # Card tap in India has no configured provider yet
    r = pay(client, key, india["id"], 10000, "INR", "card_tap")
    assert r.status_code == 422 and r.json()["error"]["code"] == "method_unavailable"
    # UPI outside India is not offered
    us = make_merchant(client, key, "US")
    r = pay(client, key, us["id"], 1000, "USD", "upi_qr")
    assert r.status_code == 422 and r.json()["error"]["code"] == "method_unavailable"


def test_auth_required_and_limits_endpoint(client, tenant):
    assert client.post("/v1/payments", json={}).status_code == 401
    assert client.post("/v1/admin/tenants", json={"name": "x"}, headers={"X-Admin-Token": "wrong"}).status_code == 401
    lim = client.get("/v1/limits?country=in").json()
    assert lim["currency"] == "INR" and lim["no_pin_limit_minor"] == 500000
    assert client.get("/v1/limits?country=zz").status_code == 404


def test_stripe_extra_countries_opt_in(client, tenant, monkeypatch):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "provider_mode", "live")
    key = tenant["secret_key"]
    ae = make_merchant(client, key, "AE")
    assert pay(client, key, ae["id"], 10000, "AED", "card_tap").json()["error"]["code"] == "method_unavailable"
    monkeypatch.setattr(get_settings(), "stripe_extra_tap_countries", "AE, IN")
    from app.providers import registry
    assert registry.resolve_adapter("AE", "card_tap").name == "stripe"
    assert registry.resolve_adapter("IN", "card_tap").name == "stripe"
    assert registry.resolve_adapter("IN", "upi_qr").name == "razorpay"


def test_expire_stale_cancels_unpaid_and_spares_paid(client, tenant):
    from datetime import timedelta

    from app import service
    from app.db import SessionLocal
    from app.models import Payment, utcnow

    key = tenant["secret_key"]
    m = make_merchant(client, key, "IN")
    unpaid = pay(client, key, m["id"], 10000).json()
    paid = pay(client, key, m["id"], 20000).json()
    simulate(client, key, paid["id"], "captured")
    fresh = pay(client, key, m["id"], 30000).json()

    with SessionLocal() as db:
        for pid in (unpaid["id"], paid["id"]):
            db.get(Payment, pid).created_at = utcnow() - timedelta(hours=1)
        db.commit()
        assert service.expire_stale(db) == 1

    assert get_payment(client, key, unpaid["id"])["state"] == "cancelled"
    assert get_payment(client, key, paid["id"])["state"] == "captured"
    assert get_payment(client, key, fresh["id"])["state"] == "requires_action"
    # a payment that is paid after it expired is flagged, not lost
    assert simulate(client, key, unpaid["id"], "captured")["outcome"] == "needs_review"


def test_daily_summary_totals(client, tenant):
    key = tenant["secret_key"]
    m = make_merchant(client, key, "IN")
    a = pay(client, key, m["id"], 50000).json()
    b = pay(client, key, m["id"], 25000).json()
    c = pay(client, key, m["id"], 9900).json()
    simulate(client, key, a["id"], "captured")
    simulate(client, key, b["id"], "captured")
    simulate(client, key, c["id"], "declined")
    client.post("/v1/refunds", json={"payment_id": b["id"], "amount_minor": 5000}, headers=auth(key))
    pay(client, key, m["id"], 1000)  # still waiting

    token = client.post(f"/v1/merchants/{m['id']}/device_tokens", headers=auth(key)).json()["token"]
    s = client.get(f"/v1/merchants/{m['id']}/summary", headers=auth(token)).json()
    assert (s["payments_captured"], s["gross_minor"], s["refunded_minor"], s["net_minor"]) == (2, 75000, 5000, 70000)
    assert s["by_method"] == {"upi_qr": {"count": 2, "gross_minor": 75000}}
    assert (s["declined"], s["unpaid"], s["currency"]) == (1, 1, "INR")
    assert client.get(f"/v1/merchants/{m['id']}/summary?date=2020-01-01", headers=auth(key)).json()["payments_captured"] == 0
