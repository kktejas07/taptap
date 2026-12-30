"""Lost answers, repeated taps and things that happen at the same moment must never move money twice or lose track of it."""
import hashlib
import hmac
import json
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import httpx
import pytest
from helpers import auth, get_payment, make_merchant, pay, simulate

from app import main as main_module
from app import push, service, webhooks_out
from app.config import get_settings
from app.db import SessionLocal
from app.models import LedgerEntry, WebhookDelivery, utcnow
from app.providers.base import NormalizedEvent, ProviderError, ProviderRefund, ProviderUnclear
from app.providers.mock import MockAdapter
from app.providers.razorpay_adapter import RazorpayAdapter
from app.providers.registry import install_adapter
from app.providers.stripe_adapter import StripeAdapter

PG = os.environ.get("TAPPAY_TEST_DATABASE_URL", "")


@pytest.fixture(autouse=True)
def no_memory_of_other_tests():
    service._refund_checks.clear()


class Bank(MockAdapter):
    """A provider whose refund answer and refund list we choose."""

    def __init__(self, answer=None, listed=None):
        self.answer, self.listed, self.calls, self.lookups = answer, listed, 0, 0

    def refund(self, data):
        self.calls += 1
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer or super().refund(data)

    def find_refund(self, data):
        self.lookups += 1
        return self.listed


@pytest.fixture
def paid(client, tenant):
    key = tenant["secret_key"]
    m = make_merchant(client, key)
    p = pay(client, key, m["id"], 50000).json()
    simulate(client, key, p["id"], "captured")
    return key, p["id"]


def refund(client, key, pid, amount=None, idem=None):
    body = {"payment_id": pid} | ({"amount_minor": amount} if amount else {})
    return client.post("/v1/refunds", json=body, headers=auth(key) | ({"Idempotency-Key": idem} if idem else {}))


def sweep(minutes):
    with SessionLocal() as db:
        return service.reconcile_refunds(db, utcnow() + timedelta(minutes=minutes))


# ---- Refunds ------------------------------------------------------------------------------------
def test_pressing_refund_again_with_the_same_key_refunds_once(client, paid):
    key, pid = paid
    bank = Bank()
    install_adapter(bank)
    first, again = refund(client, key, pid, 1000, "refund-key-1"), refund(client, key, pid, 1000, "refund-key-1")
    assert (first.status_code, again.status_code) == (201, 200)
    assert first.json()["id"] == again.json()["id"] and bank.calls == 1
    assert get_payment(client, key, pid)["refunded_minor"] == 1000
    assert refund(client, key, pid, 2000, "refund-key-1").status_code == 409  # same key, other amount
    assert refund(client, key, pid, 1000, "refund-key-2").status_code == 201  # a second refund on purpose

    rest = refund(client, key, pid, 48000, "refund-key-3")
    assert get_payment(client, key, pid)["state"] == "refunded"
    assert refund(client, key, pid, 48000, "refund-key-3").json()["id"] == rest.json()["id"]  # also when nothing is left


def test_lost_answer_keeps_the_refund_pending_until_the_provider_tells(client, paid):
    key, pid = paid
    bank = Bank(ProviderUnclear("timed out"))
    install_adapter(bank)
    r = refund(client, key, pid, 50000)
    assert r.status_code == 201 and r.json()["state"] == "pending"  # not "failed": the money may be on its way
    assert refund(client, key, pid, 1).status_code == 422  # still set aside, so it cannot be refunded twice
    assert sweep(1) == 0 and bank.lookups == 0  # give the webhook a moment first

    bank.listed = ProviderRefund("rfnd_1", "succeeded")
    assert sweep(3) == 1
    p = get_payment(client, key, pid)
    assert (p["state"], p["refunded_minor"], p["refunds"][0]["state"]) == ("refunded", 50000, "succeeded")


def test_refund_the_provider_never_received_is_given_back(client, paid):
    key, pid = paid
    bank = Bank(ProviderUnclear("timed out"))
    install_adapter(bank)
    refund(client, key, pid, 50000)
    assert sweep(3) == 0 and sweep(3.5) == 0 and bank.lookups == 1  # asked once, then waits before asking again
    assert sweep(16) == 1
    assert get_payment(client, key, pid)["refunds"][0]["state"] == "failed"
    bank.answer = None
    assert refund(client, key, pid, 50000).json()["state"] == "succeeded"


def test_refund_is_on_record_even_if_the_server_dies_during_the_call(client, paid):
    key, pid = paid
    install_adapter(Bank(RuntimeError("power cut")))
    with pytest.raises(RuntimeError):
        refund(client, key, pid, 700)
    assert [(r["amount_minor"], r["state"]) for r in get_payment(client, key, pid)["refunds"]] == [(700, "pending")]


def test_late_news_about_a_refund_is_never_dropped(client, paid):
    key, pid = paid
    install_adapter(Bank(ProviderError("refused")))
    assert refund(client, key, pid, 1000).status_code == 502
    rid = get_payment(client, key, pid)["refunds"][0]["id"]

    def event(n, kind):
        with SessionLocal() as db:
            return service.apply_event(db, "mock", NormalizedEvent(f"late-{n}", kind, refund_id=rid))

    assert event(1, "refund.failed") == "noop"
    assert event(2, "refund.succeeded") == "applied"  # we called it failed, but the customer got the money
    p = get_payment(client, key, pid)
    assert p["refunded_minor"] == 1000 and p["ledger_balance"]["provider_receivable"] == 49000
    assert p["needs_review"]  # the shop was told it failed, and may have paid the customer another way
    assert event(3, "refund.succeeded") == "noop"
    assert event(4, "refund.failed") == "applied"  # the customer's bank sent it back
    p = get_payment(client, key, pid)
    assert p["needs_review"] and "refund_returned" in [e["type"] for e in p["events"]]


@pytest.mark.parametrize("failure, unclear", [
    (httpx.ReadTimeout("slow"), True), (httpx.ConnectError("no route"), False), (502, True), (400, False)])
@pytest.mark.parametrize("make", [lambda c: RazorpayAdapter("rzp_test_x", "s", "w", client=c), lambda c: StripeAdapter("sk_test_x", "w", client=c)])
def test_adapters_tell_a_refusal_from_a_lost_answer(make, failure, unclear):
    from app.providers.base import RefundInput

    def handler(req):
        if isinstance(failure, Exception):
            raise failure
        return httpx.Response(failure, text="<html>error</html>")

    adapter = make(httpx.Client(transport=httpx.MockTransport(handler)))
    with pytest.raises(ProviderError) as exc:
        adapter.refund(RefundInput("ref_1", "pay_1", "pay_abc", None, 100, "INR"))
    assert isinstance(exc.value, ProviderUnclear) is unclear


def test_adapters_find_our_refund_in_the_providers_list():
    from app.providers.base import RefundInput

    seen = []

    def handler(req):
        seen.append((req.method, req.url.path, dict(req.url.params)))
        if req.url.path == "/v1/payments/pay_abc/refunds":
            return httpx.Response(200, json={"items": [{"id": "rfnd_0", "receipt": None, "notes": [], "status": "processed"},
                                                       {"id": "rfnd_1", "receipt": "ref_1", "status": "processed"}]})
        return httpx.Response(200, json={"data": [{"id": "re_1", "metadata": {"refund_id": "ref_1"}, "status": "pending"}]})

    http = httpx.Client(transport=httpx.MockTransport(handler))
    rzp, stripe = RazorpayAdapter("rzp_test_x", "s", "w", client=http), StripeAdapter("sk_test_x", "w", client=http)
    mine, other = RefundInput("ref_1", "p", "pay_abc", None, 100, "INR"), RefundInput("ref_2", "p", "pay_abc", None, 100, "INR")
    assert (rzp.find_refund(mine), rzp.find_refund(other)) == (ProviderRefund("rfnd_1", "succeeded"), None)
    assert (stripe.find_refund(mine), stripe.find_refund(other)) == (ProviderRefund("re_1", "pending"), None)
    assert seen[0] == ("GET", "/v1/payments/pay_abc/refunds", {"count": "100"})
    assert seen[-1] == ("GET", "/v1/refunds", {"payment_intent": "pay_abc", "limit": "100"})


# ---- Things that happen at the same moment --------------------------------------------------------
def test_a_payment_that_arrives_while_cancelling_is_not_marked_cancelled(client, tenant):
    key = tenant["secret_key"]
    m = make_merchant(client, key)
    p = pay(client, key, m["id"], 50000).json()

    class PaidMeanwhile(MockAdapter):
        def cancel(self, *a, **k):
            with SessionLocal() as other:
                service.apply_event(other, "mock", NormalizedEvent("meanwhile", "payment.captured", payment_id=p["id"]))

    install_adapter(PaidMeanwhile())
    r = client.post(f"/v1/payments/{p['id']}/cancel", headers=auth(key))
    assert r.status_code == 409 and get_payment(client, key, p["id"])["state"] == "captured"


@pytest.mark.skipif(not PG, reason="SQLite has no row locks")
def test_webhook_and_poll_at_once_book_the_money_once(client, tenant):
    key = tenant["secret_key"]
    m = make_merchant(client, key)
    p = pay(client, key, m["id"], 50000).json()

    def capture(n):
        with SessionLocal() as db:
            return service.apply_event(db, "mock", NormalizedEvent(f"cap-{n}", "payment.captured", payment_id=p["id"]))

    with ThreadPoolExecutor(8) as pool:
        assert sorted(pool.map(capture, range(8))) == ["applied"] + ["noop"] * 7
    with SessionLocal() as db:
        assert db.query(LedgerEntry).filter_by(payment_id=p["id"]).count() == 2


@pytest.mark.skipif(not PG, reason="SQLite has no row locks")
@pytest.mark.parametrize("same_key", [True, False])
def test_refunds_at_once_never_exceed_the_payment(client, paid, same_key):
    key, pid = paid
    bank = Bank()
    install_adapter(bank)
    with ThreadPoolExecutor(6) as pool:
        codes = sorted(pool.map(lambda n: refund(client, key, pid, 30000, "one-refund" if same_key else f"refund-no-{n}").status_code, range(6)))
    assert codes == ([200] * 5 + [201] if same_key else [201] + [422] * 5)
    assert bank.calls == 1 and get_payment(client, key, pid)["refunded_minor"] == 30000


# ---- Disputes -----------------------------------------------------------------------------------
def test_a_razorpay_dispute_finds_the_qr_payment_it_is_about(client, tenant, monkeypatch):
    monkeypatch.setattr(get_settings(), "provider_mode", "live")
    install_adapter(RazorpayAdapter("rzp_test_x", "s", "whsec", client=httpx.Client(transport=httpx.MockTransport(
        lambda req: httpx.Response(200, json={"id": "qr_1", "image_url": "https://rzp.io/x.png"})))))
    key = tenant["secret_key"]
    p = pay(client, key, make_merchant(client, key)["id"], 50000).json()

    def hook(event_id, name, payload):
        body = json.dumps({"event": name, "payload": payload}).encode()
        sig = hmac.new(b"whsec", body, hashlib.sha256).hexdigest()
        return client.post("/v1/providers/razorpay/webhook", content=body,
                           headers={"x-razorpay-signature": sig, "x-razorpay-event-id": event_id}).json()["outcome"]

    assert hook("e1", "qr_code.credited", {"qr_code": {"entity": {"id": "qr_1", "notes": {"payment_id": p["id"]}}},
                                           "payment": {"entity": {"id": "pay_RZP", "status": "captured"}}}) == "applied"
    assert hook("e2", "payment.dispute.created", {"dispute": {"entity": {
        "id": "disp_1", "payment_id": "pay_RZP", "reason_code": "chargeback"}}}) == "needs_review"
    got = get_payment(client, key, p["id"])
    assert got["state"] == "captured" and got["needs_review"]


def razorpay(monkeypatch, routes):
    """A Razorpay whose answers we choose by path, and a way to send its webhooks."""
    monkeypatch.setattr(get_settings(), "provider_mode", "live")
    calls = []

    def handler(req):
        body = json.loads(req.content) if req.content else {}
        calls.append((req.method, req.url.path, body, dict(req.url.params)))
        out = routes[req.method, req.url.path]
        if isinstance(out, Exception):
            raise out
        return httpx.Response(200, json=out) if isinstance(out, dict) else httpx.Response(out)

    install_adapter(RazorpayAdapter("rzp_test_x", "s", "whsec", pos_device_id="dev_1", client=httpx.Client(transport=httpx.MockTransport(handler))))

    def hook(client, event_id, name, payload):
        body = json.dumps({"event": name, "payload": payload}).encode()
        sig = hmac.new(b"whsec", body, hashlib.sha256).hexdigest()
        return client.post("/v1/providers/razorpay/webhook", content=body, headers={"x-razorpay-signature": sig, "x-razorpay-event-id": event_id})

    return calls, hook


def test_disputes_and_dashboard_refunds_find_payments_made_before_ids_were_stored(client, tenant, monkeypatch):
    routes = {("POST", "/v1/payments/qr_codes"): {"id": "qr_1", "image_url": "https://rzp.io/x.png"},
              ("GET", "/v1/payments/qr_codes"): 503}
    calls, hook = razorpay(monkeypatch, routes)
    key = tenant["secret_key"]
    pid = pay(client, key, make_merchant(client, key)["id"], 50000).json()["id"]
    hook(client, "e1", "qr_code.credited", {"qr_code": {"entity": {"id": "qr_1"}}, "payment": {"entity": {"status": "captured"}}})
    dispute = {"dispute": {"entity": {"id": "disp_1", "payment_id": "pay_OLD"}}}
    assert hook(client, "e2", "payment.dispute.created", dispute).status_code == 502  # cannot tell yet: Razorpay sends it again
    routes["GET", "/v1/payments/qr_codes"] = {"items": [{"id": "qr_1"}]}
    assert hook(client, "e2", "payment.dispute.created", dispute).json()["outcome"] == "needs_review"
    assert calls[-1][3] == {"payment_id": "pay_OLD"}

    def refunded(event_id, rid, amount, pay_id="pay_OLD"):
        entity = {"id": rid, "payment_id": pay_id, "amount": amount, "receipt": None, "notes": [], "status": "processed"}
        return hook(client, event_id, "refund.processed", {"refund": {"entity": entity}}).json()["outcome"]

    assert refunded("e3", "rfnd_A", 20000) == "applied" and refunded("e4", "rfnd_A", 20000) == "noop"
    p = get_payment(client, key, pid)
    assert (p["state"], p["refunded_minor"], len(p["refunds"])) == ("partially_refunded", 20000, 1)
    assert refund(client, key, pid, 30001).status_code == 422  # what was refunded there cannot be refunded again here

    routes["GET", "/v1/payments/qr_codes"], routes["GET", "/v1/payments/pay_OTHER"] = {"items": []}, {"order_id": None}
    assert refunded("e5", "rfnd_B", 100, "pay_OTHER") == "unknown_refund"  # not one of ours
    routes["GET", "/v1/payments/qr_codes"] = routes["GET", "/v1/payments/pay_OTHER"] = 400  # "no such thing": not worth a retry
    assert refunded("e6", "rfnd_C", 100, "pay_OTHER") == "unknown_refund"


def test_a_bill_the_card_machine_may_be_showing_stays_open(client, tenant, monkeypatch):
    from app import gateway_settings
    routes = {("POST", "/v1/orders"): {"id": "order_1"}, ("POST", "/v1/devices/activity"): httpx.ReadTimeout("slow")}
    calls, hook = razorpay(monkeypatch, routes)
    monkeypatch.setattr(get_settings(), "razorpay_pos_enabled", True)
    monkeypatch.setattr(gateway_settings, "effective", lambda e=gateway_settings.effective(): e | {"razorpay_pos_enabled": True})
    key = tenant["secret_key"]
    m = make_merchant(client, key)["id"]
    r = pay(client, key, m, 50000, method="card_tap")
    assert r.status_code == 201 and r.json()["state"] == "requires_action"
    routes["POST", "/v1/devices/activity"] = {}
    assert client.post(f"/v1/payments/{r.json()['id']}/cancel", headers=auth(key)).json()["state"] == "cancelled"
    assert calls[-1][2]["action"] == "close_checkout"

    routes["POST", "/v1/devices/activity"] = 400  # a clear refusal is still a refusal
    assert pay(client, key, m, 50000, method="card_tap").status_code == 502


# ---- Webhooks to developers -------------------------------------------------------------------
@pytest.mark.parametrize("url", ["http://127.0.0.1:5432/", "http://localhost/x", "http://169.254.169.254/latest", "http://10.0.0.5/", "http://[::1]/", "http://[bad"])
def test_webhooks_cannot_point_into_the_servers_own_network(client, tenant, url):
    r = client.post("/v1/webhook_endpoints", json={"url": url}, headers=auth(tenant["secret_key"]))
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_url"


def test_one_bad_webhook_address_does_not_block_the_others(client, tenant, monkeypatch):
    key = tenant["secret_key"]
    monkeypatch.setattr(webhooks_out, "is_private", lambda url: False)
    for url in ("http://x.test:notaport/", "http://203.0.113.9/ok"):
        client.post("/v1/webhook_endpoints", json={"url": url}, headers=auth(key))
    pay(client, key, make_merchant(client, key)["id"], 10000)
    with SessionLocal() as db:
        assert webhooks_out.deliver_due(db, httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200)))) == 1
        assert sorted(d.status for d in db.query(WebhookDelivery)) == ["delivered", "pending"]


# ---- Alerts on phones ---------------------------------------------------------------------------
def test_signed_out_phones_and_switched_off_alerts_get_nothing(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "auth_dev_codes", True)
    code = client.post("/v1/auth/start", json={"email": "owner@example.com"}).json()["dev_code"]
    owner = client.post("/v1/auth/verify", json={"email": "owner@example.com", "code": code}).json()["token"]
    m = make_merchant(client, owner)
    join = client.post(f"/v1/merchants/{m['id']}/join_codes", headers=auth(owner)).json()["code"]
    staff = client.post("/v1/join", json={"code": join, "name": "Till"}).json()["token"]
    client.post("/v1/push_token", json={"token": "ExpoPushToken[owner-phone]"}, headers=auth(owner))
    client.post("/v1/push_token", json={"token": "ExpoPushToken[staff-phone]"}, headers=auth(staff))

    def reached(pref="paid"):
        from app.models import Merchant
        with SessionLocal() as db:
            return sorted(t[14:19] for t in push._shop_tokens(db, db.get(Merchant, m["id"]), pref))

    assert reached() == ["owner", "staff"]
    client.patch("/v1/me", json={"notifications": {"paid": False}}, headers=auth(owner))
    assert reached() == ["staff"] and reached("declined") == ["owner", "staff"]
    client.post("/v1/auth/logout", headers=auth(staff))
    assert reached("declined") == ["owner"]
    client.post("/v1/auth/logout_all", headers=auth(owner))
    assert reached("declined") == []


def test_amount_too_large_for_the_database_is_refused_cleanly(client, tenant):
    key = tenant["secret_key"]
    assert pay(client, key, make_merchant(client, key)["id"], 2**31).status_code == 422


def test_a_failing_background_job_does_not_stop_the_rest(monkeypatch):
    import asyncio

    ran = []

    def job(name, fail=False):
        def run(db):
            ran.append(name)
            if fail:
                raise RuntimeError(name)
        run.__name__ = name
        return run

    monkeypatch.setattr(service, "expire_stale", job("expire", fail=True))
    monkeypatch.setattr(service, "reconcile_refunds", job("refunds"))
    monkeypatch.setattr(webhooks_out, "deliver_due", job("webhooks", fail=True))
    monkeypatch.setattr(main_module.summary, "send_daily_summaries", job("summary"))
    naps = iter([None])

    async def nap(_):
        if next(naps, "stop") == "stop":
            raise asyncio.CancelledError

    monkeypatch.setattr(main_module.asyncio, "sleep", nap)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(main_module._webhook_worker())
    assert ran == ["expire", "refunds", "webhooks", "summary"]
