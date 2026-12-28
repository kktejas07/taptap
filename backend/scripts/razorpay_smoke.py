"""Create a Rs 1 UPI QR on Razorpay TEST mode, print what came back, then close it.

    export RZP_KEY_ID=rzp_test_...  RZP_KEY_SECRET=...
    python3 scripts/razorpay_smoke.py

This checks the keys and that QR codes can be created and closed. It cannot check a payment: Razorpay only lets
customers scan QR codes made with live keys. See "Going live" in the README for the first Rs 1 payment.

Refuses live keys. Paste the output back to Claude if anything looks wrong.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.providers.base import CreatePaymentInput  # noqa: E402
from app.providers.razorpay_adapter import RazorpayAdapter  # noqa: E402

key_id, key_secret = os.environ.get("RZP_KEY_ID", ""), os.environ.get("RZP_KEY_SECRET", "")
if not key_id.startswith("rzp_test_"):
    sys.exit("Set RZP_KEY_ID to a rzp_test_ key (live keys are refused).")

adapter = RazorpayAdapter(key_id, key_secret, "unused")
result = adapter.create_payment(CreatePaymentInput("pay_smoke_001", None, 100, "INR", "upi_qr", "smoke test"))
print("created:", json.dumps({"qr_id": result.provider_ref, "next_action": result.next_action}, indent=2))
adapter.cancel(result.provider_ref, None)
print("closed OK")
