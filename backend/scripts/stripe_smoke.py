"""Create a $1 card-present PaymentIntent on Stripe TEST mode, print what came back, then cancel it.

    export STRIPE_SECRET_KEY=sk_test_...
    python3 scripts/stripe_smoke.py

Refuses live keys. Safe to run before going live: nothing is charged (test mode, cancelled immediately).
For a full tap test, use a dev build with the simulated reader (test keys select it automatically).
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.providers.base import CreatePaymentInput  # noqa: E402
from app.providers.stripe_adapter import StripeAdapter  # noqa: E402

key = os.environ.get("STRIPE_SECRET_KEY", "")
if not key.startswith("sk_test_"):
    sys.exit("Set STRIPE_SECRET_KEY to an sk_test_ key (live keys are refused).")

adapter = StripeAdapter(key, "unused")
result = adapter.create_payment(CreatePaymentInput("pay_smoke_001", None, 100, "USD", "card_tap", "smoke test"))
print("created:", json.dumps({"payment_intent": result.provider_ref, "next_action": result.next_action}, indent=2))
print("client_secret present:", bool(result.client_token))
adapter.cancel(result.provider_ref, None)
print("cancelled OK")
