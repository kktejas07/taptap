"""Create demo shop accounts for manually testing card tap, and print the values for the app's
Connect screen (Server URL / Device token / Merchant ID / Country).

    # 1. Start the API in mock mode (no gateway keys needed, no real money moves):
    TAPPAY_PROVIDER_MODE=mock uvicorn app.main:app --port 3000
    # 2. Create the demo accounts:
    python3 scripts/demo_accounts.py --url http://localhost:3000 --admin-token dev-admin-token

Two shops are created under one tenant:
  * India  - UPI QR here, and card tap on a Razorpay POS device in live mode
             (pass --pos-device-id with the real id from Razorpay's POS Integrations team).
  * US     - card tap on this phone through Stripe Terminal (Tap to Pay on Android and iPhone).
             Pass --stripe-location-id with a real tml_... location for live test keys on a dev build.

Both get demo payout details, so charges are not blocked by payout_required. Device tokens last 12h;
re-running creates fresh shops (test servers only: never run this against production).
"""
import argparse
import json
import urllib.request

CUR = {"IN": "INR", "US": "USD"}


def call(url, method="POST", body=None, headers=None):
    req = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"content-type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise SystemExit(f"{method} {url} failed ({e.code}): {e.read().decode()[:300]}") from e


def demo_shop(url, auth, *, name, country, bank, **extra):
    m = call(f"{url}/v1/merchants", body={"name": name, "country": country, **extra}, headers=auth)
    call(f"{url}/v1/merchants/{m['id']}", method="PATCH", body={"bank": bank}, headers=auth)
    token = call(f"{url}/v1/merchants/{m['id']}/device_tokens", headers=auth)["token"]
    return m, token


ap = argparse.ArgumentParser()
ap.add_argument("--url", default="http://localhost:3000")
ap.add_argument("--admin-token", required=True)
ap.add_argument("--pos-device-id", default="demo-device-change-me",
                help="Razorpay POS device id for the India shop (real id needed in live mode)")
ap.add_argument("--stripe-location-id", default="tml_demo_change_me",
                help="Stripe Terminal location id for the US shop (real tml_... needed in live mode)")
ap.add_argument("--stripe-account-id", default=None,
                help="Optional Stripe Connect account (acct_...) the US shop's payments are made on behalf of")
a = ap.parse_args()
url = a.url.rstrip("/")

tenant = call(f"{url}/v1/admin/tenants", body={"name": "Tap Tap Demos"}, headers={"X-Admin-Token": a.admin_token})
auth = {"Authorization": f"Bearer {tenant['secret_key']}"}

shops = [
    ("India — Razorpay POS tap + UPI QR",
     demo_shop(url, auth, name="Demo India Shop", country="IN", pos_device_id=a.pos_device_id,
               bank={"holder": "Demo Owner", "upi_id": "demo.shop@okbank"}),
     "Live: TAPPAY_RAZORPAY_POS_ENABLED=true. Mock: charge with UPI QR, then Simulate tap."),
    ("US — Stripe phone tap (Android & iPhone)",
     demo_shop(url, auth, name="Demo US Shop", country="US", terminal_location_id=a.stripe_location_id,
               provider_account_id=a.stripe_account_id,
               bank={"holder": "Demo Owner", "account_number": "123456789012", "code": "110000000"}),
     "Live test keys: dev build only, simulated reader taps itself (4242… succeeds). Mock: Simulate the tap button."),
]

print("Server secret key (server side only, never in the app):", tenant["secret_key"])
for title, (m, token), how in shops:
    print(f"\n{title}")
    print("  Server URL   :", url)
    print("  Device token :", token)
    print("  Merchant ID  :", m["id"])
    print(f"  Country      : {m['country']} ({CUR[m['country']]})")
    print("  Try it       :", how)
print("\nEnter one shop at a time in the app's Connect screen (Settings → Connect with a token). Tokens expire in 12h.")
