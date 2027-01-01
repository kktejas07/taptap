import itertools

_counter = itertools.count(1)


def auth(key: str) -> dict:
    return {"Authorization": f"Bearer {key}"}


def make_merchant(client, key, country="IN", **extra):
    r = client.post("/v1/merchants", json={"name": f"Shop {country}", "country": country, **extra}, headers=auth(key))
    assert r.status_code == 201, r.text
    return r.json()


def pay(client, key, merchant_id, amount=50000, currency="INR", method="upi_qr", idem=None, **extra):
    headers = {**auth(key), "Idempotency-Key": idem or f"idem-key-{next(_counter):06d}"}
    return client.post(
        "/v1/payments",
        json={"merchant_id": merchant_id, "amount_minor": amount, "currency": currency, "method": method, **extra},
        headers=headers,
    )


def get_payment(client, key, payment_id):
    r = client.get(f"/v1/payments/{payment_id}", headers=auth(key))
    assert r.status_code == 200, r.text
    return r.json()


def simulate(client, key, payment_id, outcome):
    r = client.post(f"/v1/dev/payments/{payment_id}/simulate", json={"outcome": outcome}, headers=auth(key))
    assert r.status_code == 200, r.text
    return r.json()
