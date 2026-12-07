from helpers import auth, make_merchant, pay, simulate


def _paid(client, key, merchant_id, amount=125000):
    p = pay(client, key, merchant_id, amount).json()
    simulate(client, key, p["id"], "captured")
    return p


def test_receipt_link_and_public_page(client, tenant):
    key = tenant["secret_key"]
    m = make_merchant(client, key, "IN", name="Sharma <b>Stores</b>")
    unpaid = pay(client, key, m["id"], 5000).json()
    assert client.get(f"/v1/payments/{unpaid['id']}/receipt", headers=auth(key)).status_code == 409

    p = _paid(client, key, m["id"])
    token = client.post(f"/v1/merchants/{m['id']}/device_tokens", headers=auth(key)).json()["token"]
    r = client.get(f"/v1/payments/{p['id']}/receipt", headers=auth(token)).json()
    assert r["receipt_no"].startswith("TT-") and p["id"] not in r["url"]  # link does not expose the payment id

    page = client.get(r["url"].split("testserver")[1])
    assert page.status_code == 200 and "INR 1,250.00" in page.text and "UPI" in page.text
    assert "<b>Stores</b>" not in page.text and "&lt;b&gt;" in page.text  # merchant name is escaped
    assert client.get("/r/not-a-real-token").status_code == 404


def test_feedback_once_per_paid_payment_and_daily_rating(client, tenant):
    key = tenant["secret_key"]
    m = make_merchant(client, key, "IN")
    a, b = _paid(client, key, m["id"]), _paid(client, key, m["id"], 5000)
    waiting = pay(client, key, m["id"], 7000).json()

    ok = client.post(f"/v1/payments/{a['id']}/feedback", json={"rating": 5, "tags": ["Quick payment"]}, headers=auth(key))
    assert ok.status_code == 201
    assert client.post(f"/v1/payments/{a['id']}/feedback", json={"rating": 1}, headers=auth(key)).status_code == 409
    assert client.post(f"/v1/payments/{b['id']}/feedback", json={"rating": 2, "note": "Long wait"}, headers=auth(key)).status_code == 201
    assert client.post(f"/v1/payments/{waiting['id']}/feedback", json={"rating": 4}, headers=auth(key)).status_code == 409
    assert client.post(f"/v1/payments/{b['id']}/feedback", json={"rating": 9}, headers=auth(key)).status_code == 422

    s = client.get(f"/v1/merchants/{m['id']}/summary", headers=auth(key)).json()
    assert (s["rating_count"], s["rating_avg"]) == (2, 3.5)


def test_referral_tracking(client, tenant):
    key = tenant["secret_key"]
    owner = make_merchant(client, key, "IN")
    code = owner["referral_code"]
    assert code.startswith("TAP")
    bad = client.post("/v1/merchants", json={"name": "X", "country": "IN", "referral_code": "NOPE"}, headers=auth(key))
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "invalid_referral_code"

    friend1 = make_merchant(client, key, "IN", referral_code=code.lower())  # case-insensitive
    make_merchant(client, key, "IN", referral_code=code)
    r = client.get(f"/v1/merchants/{owner['id']}/referral", headers=auth(key)).json()
    assert (r["joined"], r["qualified"], r["owed_minor"], r["bonus_minor"]) == (2, 0, 0, 2000)

    _paid(client, key, friend1["id"])
    _paid(client, key, friend1["id"])  # a second payment does not count twice
    r = client.get(f"/v1/merchants/{owner['id']}/referral", headers=auth(key)).json()
    assert (r["qualified"], r["owed_minor"], r["currency"]) == (1, 2000, "INR")
    us = make_merchant(client, key, "US")
    assert client.get(f"/v1/merchants/{us['id']}/referral", headers=auth(key)).json()["bonus_minor"] == 500


def test_receipt_email_via_postal(client, tenant, monkeypatch):
    import json

    import httpx

    from app import mailer
    from app.config import get_settings

    key = tenant["secret_key"]
    m = make_merchant(client, key, "IN", name="Sharma Stores")
    p = _paid(client, key, m["id"])
    url = f"/v1/payments/{p['id']}/receipt/email"

    # not configured -> clear error, nothing sent
    assert client.post(url, json={"to": "a@b.co"}, headers=auth(key)).json()["error"]["code"] == "email_not_configured"

    s = get_settings()
    for k, v in (("postal_url", "https://mail.example.test/"), ("postal_api_key", "k_test"), ("postal_from", "receipts@example.test")):
        monkeypatch.setattr(s, k, v)
    seen = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append((str(req.url), req.headers["x-server-api-key"], json.loads(req.content)))
        return httpx.Response(200, json={"status": "success", "data": {"message_id": "m1"}})

    real = mailer.send_email
    fake = httpx.Client(transport=httpx.MockTransport(handler))
    monkeypatch.setattr(mailer, "send_email", lambda *a: real(*a, client=fake))

    bad = client.post(url, json={"to": "not-an-email"}, headers=auth(key))
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "invalid_email" and not seen

    ok = client.post(url, json={"to": " customer@example.com "}, headers=auth(key))
    assert ok.status_code == 200 and ok.json() == {"sent": True, "remaining": 2}
    sent_url, sent_key, body = seen[0]
    assert sent_url == "https://mail.example.test/api/v1/send/message" and sent_key == "k_test"
    assert body["to"] == ["customer@example.com"] and body["from"] == "Tap Tap <receipts@example.test>"
    assert "INR 1,250.00" in body["plain_body"] and "/r/" in body["plain_body"] and "Sharma Stores" in body["subject"]

    # the address is not stored anywhere on the payment
    detail = client.get(f"/v1/payments/{p['id']}", headers=auth(key)).text
    assert "customer@example.com" not in detail and "receipt_emailed" in detail

    client.post(url, json={"to": "customer@example.com"}, headers=auth(key))
    client.post(url, json={"to": "customer@example.com"}, headers=auth(key))
    assert client.post(url, json={"to": "customer@example.com"}, headers=auth(key)).status_code == 429


def test_receipt_email_reports_mail_server_failure(client, tenant, monkeypatch):
    from app import mailer

    key = tenant["secret_key"]
    m = make_merchant(client, key, "IN")
    p = _paid(client, key, m["id"])

    def boom(*a):
        raise mailer.MailError("email_failed", "mail server refused the message: secret detail")

    monkeypatch.setattr(mailer, "send_email", boom)
    r = client.post(f"/v1/payments/{p['id']}/receipt/email", json={"to": "c@example.com"}, headers=auth(key))
    assert r.status_code == 502 and "secret detail" not in r.text
    # a failed send does not use up one of the three tries
    assert "receipt_emailed" not in client.get(f"/v1/payments/{p['id']}", headers=auth(key)).text
