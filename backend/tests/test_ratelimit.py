import pytest
from fastapi.testclient import TestClient

from app import main as main_module, ratelimit
from app.config import get_settings
from app.ratelimit import Limiter, client_address
from helpers import auth, make_merchant, pay, simulate
from test_accounts import sign_in


@pytest.fixture
def clock(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(ratelimit.time, "monotonic", lambda: now[0])
    return now


def test_window_slides_and_says_how_long_to_wait(clock):
    lim = Limiter()
    assert [lim.hit("a", 2, 60) for _ in range(3)] == [0, 0, 60]
    assert lim.hit("b", 2, 60) == 0  # another caller is not affected
    clock[0] += 45
    assert lim.hit("a", 2, 60) == 15
    clock[0] += 16
    assert lim.hit("a", 2, 60) == 0


def test_idle_callers_are_forgotten(clock):
    lim = Limiter()
    for i in range(500):
        lim.hit(f"caller-{i}", 5, 60)
    lim.hit("slow", 5, 900)
    clock[0] += 120
    lim.hit("new", 5, 60)
    assert set(lim._hits) == {"slow", "new"}  # a long window is kept until it has really passed


def test_ipv6_neighbours_count_as_one_address():
    assert client_address(("2001:db8:1:2::1", 1)) == client_address(("2001:db8:1:2:ffff::9", 1))
    assert client_address(("2001:db8:1:3::1", 1)) != client_address(("2001:db8:1:2::1", 1))
    assert client_address(("203.0.113.7", 1)) == "203.0.113.7"


def test_ceiling_per_key_leaves_other_keys_alone(client, tenant, monkeypatch):
    key = tenant["secret_key"]
    other = client.post("/v1/admin/tenants", json={"name": "Other"}, headers={"X-Admin-Token": "test-admin"}).json()["secret_key"]
    m, m2 = make_merchant(client, key), make_merchant(client, other)
    monkeypatch.setattr(get_settings(), "rate_limit_per_key", 3)
    ratelimit.limiter.reset()
    url = f"/v1/merchants/{m['id']}"
    assert [client.get(url, headers=auth(key)).status_code for _ in range(4)] == [200, 200, 200, 429]
    r = client.get(url, headers=auth(key))
    assert r.json()["error"]["code"] == "too_many_requests" and 1 <= int(r.headers["Retry-After"]) <= 60
    assert client.get(f"/v1/merchants/{m2['id']}", headers=auth(other)).status_code == 200


def test_ceiling_per_address_cannot_be_dodged_with_made_up_keys(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "rate_limit_per_address", 3)
    codes = [client.get("/v1/me", headers=auth(f"made-up-{i}")).status_code for i in range(4)]
    assert codes == [401, 401, 401, 429]


def test_provider_webhooks_and_health_are_never_refused(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "rate_limit_per_address", 1)
    for _ in range(3):
        assert client.post("/v1/providers/mock/webhook", content=b"{}").status_code != 429
        assert client.get("/health").status_code == 200


def test_zero_turns_the_ceilings_off(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "rate_limit_per_address", 0)
    monkeypatch.setattr(get_settings(), "rate_limit_per_key", 0)
    assert {client.get("/v1/me", headers=auth("x")).status_code for _ in range(5)} == {401}


def test_wrong_pins_lock_refunds_until_the_wait_is_over(client, clock, monkeypatch):
    monkeypatch.setattr(get_settings(), "auth_dev_codes", True)
    token = sign_in(client)["token"]
    m = make_merchant(client, token)
    p = pay(client, token, m["id"]).json()
    simulate(client, token, p["id"], "captured")
    client.post("/v1/me/pin", json={"pin": "4821"}, headers=auth(token))

    def refund(pin=None):
        return client.post("/v1/refunds", json={"payment_id": p["id"], "amount_minor": 100, "pin": pin}, headers=auth(token))

    assert [refund("0000").status_code for _ in range(4)] == [403] * 4
    assert refund("4821").status_code == 201  # a right PIN starts the count again
    assert [refund().status_code for _ in range(6)] == [403] * 6  # no PIN sent: nothing was guessed
    assert [refund(f"000{i}").status_code for i in range(5)] == [403] * 5
    locked = refund("4821")
    assert locked.status_code == 429 and "15 min" in locked.json()["error"]["message"]
    # the change-PIN call shares the same count, so it is not a way round
    assert client.post("/v1/me/pin", json={"pin": "1111", "current_pin": "4821"}, headers=auth(token)).status_code == 429
    clock[0] += 15 * 60 + 1
    assert refund("4821").status_code == 201


def test_admin_token_guesses_are_limited(client):
    codes = [client.post("/v1/admin/tenants", json={"name": "x"}, headers={"X-Admin-Token": f"guess-{i}"}).status_code for i in range(21)]
    assert codes[:20] == [401] * 20 and codes[20] == 429


def test_refusal_carries_cors_headers(monkeypatch):
    """Without them a browser shows a network error instead of the message."""
    from fastapi import FastAPI
    from fastapi.middleware.cors import CORSMiddleware

    order = [m.cls for m in main_module.app.user_middleware]  # outermost first
    if CORSMiddleware in order:
        assert order.index(CORSMiddleware) < order.index(ratelimit.RateLimitMiddleware)
    app = FastAPI()
    app.add_middleware(ratelimit.RateLimitMiddleware)
    app.add_middleware(CORSMiddleware, allow_origins=["https://shop.example"])
    monkeypatch.setattr(get_settings(), "rate_limit_per_address", 1)
    c = TestClient(app)
    c.get("/x", headers={"Origin": "https://shop.example"})
    r = c.get("/x", headers={"Origin": "https://shop.example"})
    assert r.status_code == 429 and r.headers["access-control-allow-origin"] == "https://shop.example"
