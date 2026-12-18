"""Real-tap smoke test for Razorpay POS (Wireless Push) in TEST mode.

    export RZP_KEY_ID=rzp_test_... RZP_KEY_SECRET=... RZP_POS_DEVICE_ID=<device id from Razorpay POS team>
    python3 scripts/razorpay_pos_smoke.py            # polls 2 minutes for the tap
    python3 scripts/razorpay_pos_smoke.py --wait-seconds 300

Creates a Rs 1 order, pushes the checkout to your POS device, polls the order while you tap a test card
on the device, and closes the checkout if nobody pays. Refuses live keys; no money moves in test mode
(the device must also be in test mode — ask Razorpay POS support to switch it when you go live).
"""
import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.providers.base import CreatePaymentInput, ProviderError  # noqa: E402
from app.providers.razorpay_adapter import RazorpayAdapter  # noqa: E402

key_id = os.environ.get("RZP_KEY_ID", "")
key_secret = os.environ.get("RZP_KEY_SECRET", "")
device_id = os.environ.get("RZP_POS_DEVICE_ID", "")
if not key_id.startswith("rzp_test_"):
    sys.exit("Set RZP_KEY_ID to an rzp_test_ key (live keys are refused).")
if not key_secret:
    sys.exit("Set RZP_KEY_SECRET.")
if not device_id:
    sys.exit("Set RZP_POS_DEVICE_ID to the device id from Razorpay's POS Integrations team.")

ap = argparse.ArgumentParser()
ap.add_argument("--wait-seconds", type=int, default=120)
args = ap.parse_args()

adapter = RazorpayAdapter(key_id, key_secret, "unused")
result = adapter.create_payment(CreatePaymentInput(
    "pay_pos_smoke_001", None, 100, "INR", "card_tap", "POS smoke test",
    device_id=device_id, merchant_name="Tap Tap smoke test"))
order_id = result.provider_ref
print(f"order {order_id} pushed to device {device_id}. Tap a card on the POS device now...")
deadline = time.time() + args.wait_seconds
paid = False
while time.time() < deadline:
    try:
        paid = adapter.pos_payment_paid(order_id)
    except ProviderError as exc:
        print("poll failed:", exc)
        break
    if paid:
        break
    time.sleep(5)
if paid:
    print("PAID: Razorpay reports the tap as authorized/captured. Gateway + device OK.")
else:
    print("Not paid within the wait window; closing the checkout on the device.")
    adapter.cancel(order_id, None, device_id=device_id)
    print("closed OK")
