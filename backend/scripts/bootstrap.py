"""Create a tenant, one merchant and a 12h phone token against a running server, and print the values to
paste into the app's Connect screen.

    python3 scripts/bootstrap.py --url http://localhost:8000 --admin-token dev-admin-token --country IN --name "My Shop"
"""
import argparse
import json
import urllib.request


def call(url, method="POST", body=None, headers=None):
    req = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"content-type": "application/json", **(headers or {})})
    with urllib.request.urlopen(req) as r:
        return json.load(r)


ap = argparse.ArgumentParser()
ap.add_argument("--url", default="http://localhost:8000")
ap.add_argument("--admin-token", required=True)
ap.add_argument("--country", default="IN")
ap.add_argument("--name", default="Test Shop")
a = ap.parse_args()

tenant = call(f"{a.url}/v1/admin/tenants", body={"name": a.name}, headers={"X-Admin-Token": a.admin_token})
auth = {"Authorization": f"Bearer {tenant['secret_key']}"}
merchant = call(f"{a.url}/v1/merchants", body={"name": a.name, "country": a.country}, headers=auth)
token = call(f"{a.url}/v1/merchants/{merchant['id']}/device_tokens", headers=auth)["token"]

print("Server secret key (keep on the server side, never in the app):", tenant["secret_key"])
print("\nEnter these in the app's Connect screen:")
print("  Server URL :", a.url)
print("  Device token:", token)
print("  Merchant ID:", merchant["id"])
print("  Country    :", a.country)
