# Tap Tap

Take card taps and UPI payments on a phone, with no card machine.

| Folder | What it is |
| --- | --- |
| `src/`, `assets/`, `app.json` | Merchant app (Expo + React Native, Expo Router). Runs on Android, iOS and the web. |
| `backend/` | Payments API (FastAPI, SQLAlchemy). SQLite for local work, PostgreSQL in production. |
| `Dockerfile`, `nginx.conf` | Web build of the app, served by nginx. |
| `backend/Dockerfile` | The API container. |

## Run locally

```bash
# API (mock provider, no keys needed)
cd backend
pip install -r requirements.txt
python3 -m pytest                      # 43 tests
uvicorn app.main:app --port 3000       # http://localhost:3000/docs
python3 scripts/bootstrap.py --url http://localhost:3000 --admin-token dev-admin-token

# App
cd ..
npm install
cp .env.example .env                   # set EXPO_PUBLIC_API_URL
npm start                              # press w for web, or scan the QR in Expo Go
```

The bootstrap script prints a device token and merchant id. Enter them on the app's Connect screen.
In mock mode, `POST /v1/dev/payments/{id}/simulate {"outcome":"captured"}` plays the provider.

## Deploy on Dokploy

Create two applications from this repository.

**1. API** — build type Dockerfile, Dockerfile path `backend/Dockerfile`, build context `backend`, port **3000**.
Environment (set these in Dokploy, never in the repository):

| Variable | Purpose |
| --- | --- |
| `PORT` | Port to listen on (3000). |
| `DATABASE_URL` | PostgreSQL URL from the Dokploy database. `postgresql://` URLs work as they are. |
| `CORS_ORIGIN` | Web origin allowed to call the API, e.g. the web app's HTTPS address. Comma separated for several. |
| `TAPPAY_ADMIN_TOKEN` | Long random value. **Required**: the API refuses to start on PostgreSQL with the default. |
| `TAPPAY_PUBLIC_BASE_URL` | Public HTTPS address of the API, used in receipt links. |
| `TAPPAY_PROVIDER_MODE` | `mock` (default) or `live`. |
| `TAPPAY_RAZORPAY_KEY_ID`, `TAPPAY_RAZORPAY_KEY_SECRET`, `TAPPAY_RAZORPAY_WEBHOOK_SECRET` | UPI in India. Use `rzp_test_` keys first. |
| `TAPPAY_STRIPE_SECRET_KEY`, `TAPPAY_STRIPE_WEBHOOK_SECRET` | Card tap through Stripe Terminal. |
| `TAPPAY_POSTAL_URL`, `TAPPAY_POSTAL_API_KEY`, `TAPPAY_POSTAL_FROM` | Postal mail server. **Needed for sign-in**: owners sign in with a code sent by email. Also sends receipts. |
| `TAPPAY_AUTH_DEV_CODES` | `true` returns the sign-in code in the API response so the app can be tried without a mail server. Test servers only: with it on, anyone can sign in as any email. |

Tables are created on first start. Run one instance only: the unpaid-payment sweeper and webhook sender run inside the process.
Health check: `GET /health`.

**2. Web app** — build type Dockerfile, root `Dockerfile`, port **80**, build argument
`EXPO_PUBLIC_API_URL=https://<your API address>`.

Provider webhooks: point Razorpay at `/v1/providers/razorpay/webhook` and Stripe at `/v1/providers/stripe/webhook`.

## Accounts

Owners sign in with a 6-digit code sent to their email, then add their shop and bank account. Staff phones join with a one-time
code from the owner (Settings, Staff phones); they can take payments but cannot refund. The owner can set a PIN that is asked before
every refund, set the largest sale a staff phone may charge, remove phones, and delete the account.
The older "Connect with a token" screen (`/setup`) still works for testing with `scripts/bootstrap.py`.

## Pay with Tap Tap (test mode only)

A customer signs in, chooses "I want to pay with Tap Tap" and shows a 6-digit code (also drawn as a QR). The shop picks the
Tap Tap method, enters the amount and the code, and the customer approves the exact amount on their own phone. The code works once
and changes every 2 minutes. Tap Tap stores no card and holds no balance.
This works in mock mode only. In live mode the approval must charge the customer through a payment provider (a card saved with the
provider, or UPI); that step is not built, so the API answers `method_unavailable`. Person-to-person transfers are not built.

## Scanning the customer's code

On the charge screen, "Scan the customer's code" opens the camera (`src/app/scan.tsx`). The customer's Pay with Tap Tap screen shows a
QR holding `taptap:` and the 6 digits; a good read returns to the charge screen with the code filled in, and the shop can still type over it.
Tested in a browser with a fake camera: the camera shows the QR and a scanned code fills the box. The final decode of the QR was not seen
because the test sandbox blocks the scanner download the web build needs; try it on a real phone. Camera access is only asked for when the
shop opens the scan screen.

## UPI tap (trial, not tested on a phone)

On an Android build, while a UPI QR is on screen the shop's phone also answers NFC taps with the same UPI link
(`modules/upi-tap`, a small native module that behaves like a read-only NFC tag). A customer could then tap their Android
phone instead of scanning. This has never been compiled or run on a device. NPCI only certifies bank-issued NFC tags, so
PhonePe, Google Pay and other apps may ignore the tap. The QR always stays on screen, and nothing changes on iPhone, the web
or Expo Go.

## Landing page

`public/landing/index.html` is a static page served by the web build at `/landing/`. Its buttons open the web app at `/`.

## Native builds

```bash
npx eas-cli@latest build --platform android
```

Card tap needs a native build (not Expo Go), a Stripe account with Terminal, and an NFC phone.
The web build stores the device token in the browser's local storage; phones use the OS keystore.

## What has been verified

- Backend: 53 automated tests, run on SQLite and on PostgreSQL 16.
- Web app, in a headless browser against the API in mock mode: sign in with an emailed code, shop and bank setup, a sale, refund, owner PIN, staff charge limit, a second phone joining with a code and being removed, notifications, profile, sales by day, help, terms, delete account, and the landing page.
- App: TypeScript check, lint, Android and web bundles.

Not verified: real Razorpay, PhonePe, Stripe or Postal calls (tested against mocked HTTP only), the app on a physical phone, and card tap.

## Before taking real money

Add database migrations (Alembic), rate limiting, backups, and sandbox tests for each provider.
Not built yet: bank verification and payouts (these go through the payment provider's onboarding; only the last 4 digits of the account are kept).

## Alerts, app lock, languages, GST (new)

- **Push alerts** ("₹1,250 received", declined, and the customer's approval request) go through Expo's push service. To receive them on a phone you need a real build with a push key: run `eas init` (adds the project id to `app.json`), then `eas credentials` and add a Firebase (FCM) key for Android, and an Apple push key for iPhone. Alerts do nothing in the web build or Expo Go. Turn them off server-wide with `TAPPAY_PUSH_ENABLED=false`.
- **App lock**: Settings, Security. Asks for fingerprint, face or the phone's screen lock when the owner opens the app and after 30 seconds in the background. Staff and customer phones are not locked. Phone app only.
- **Languages**: English, Hindi, Telugu and Arabic (right-to-left). Settings, Language. The main screens are translated; the rest are still English. The translations were drafted by Claude and need a native speaker's review before launch. On a phone, switching to or from Arabic changes the layout direction after the app is closed and reopened.
- **GST and accounting**: Settings, GST and accounting. Add the shop's GSTIN and the GST rate included in prices; paid receipts then get a printable tax invoice (CGST and SGST split, counter sale in one state). Sales export gives a CSV of payments for the accountant. Not tax advice.
- **Daily summary email**: sent after 03:00 UTC for the previous UTC day, only on days with sales, once per shop, when Postal is set up. Owners can switch it off in Notifications.

## Admin dashboard and simple payouts

- **Who receives money**: sign-up now asks "You are a" cab or auto driver, shopkeeper, mall or large store, cafe, or other. In India the payout step defaults to just a **UPI ID**; a bank account works too (and is the only way outside India).
- **Admin dashboard**: Settings, Admin dashboard (also at `/admin` on the web app). Shows active and paused shops, payments that need a check, average rating, 14-day volume, and every shop with its 30-day volume and payout status. A shop can be paused and resumed (a paused shop cannot take new payments). Only emails in `TAPPAY_ADMIN_EMAILS` (comma-separated) can open it, using the normal emailed sign-in code. Staff phones and secret keys can never be admins.

## Tap, the audit agent (new)

Tap is an agent inside the admin dashboard. It audits new payout details and shops that look risky, then **recommends**. It never changes anything by itself: a person on the admin list approves or rejects every case.

- Cases: `payout_verify` (opened when a bank or UPI ID is saved) and `shop_audit` (opened by "Run audit now" for shops with risky signals).
- Decider: fixed rules always run. Optionally Claude gives a second opinion (`TAPPAY_TAP_LLM_ENABLED=true`, `ANTHROPIC_API_KEY`, `TAPPAY_TAP_MODEL`). Claude only sees computed numbers (no names, emails, phones or account numbers) and can only raise risk, never lower it.
- Guards: an admin cannot decide a case about their own shop; going against Tap needs a written note; approving stale payout details is refused; changing payout details withdraws the old case.
- Rejecting a payout marks it "needs correction". Rejecting a shop audit pauses the shop.
- Approving a payout is an internal review, not proof of account ownership. Add a bank penny-drop (for example Razorpay) for that.

Face check (`POST /v1/me/face`, app screen "Face check"): the person turns their head left and right while the app takes 7 frames. A VisionaryX server you host (`TAPPAY_FACE_URL`, `TAPPAY_FACE_KEY`; needs VisionaryX PR "verify/face") measures them and keeps nothing. Tap Tap stores only numbers (frames with one face, head-turn range, match to the ID photo) in a `face_check` case for an admin. The ID photo is held in app memory only, to compare against. A head turn stops a photo held up to the camera; it does not stop a replayed video or a deepfake, which is why a person decides.

Document check (`POST /v1/merchants/{id}/documents`, app screen "ID check"): a person photographs a PAN, Aadhaar or passport. A vision model **you host** (`TAPPAY_DOC_CHECK_ENABLED=true`, `TAPPAY_DOC_LLM_URL` for an OpenAI-compatible server such as vLLM or Ollama running for example Qwen2.5-VL, `TAPPAY_DOC_MODEL`) reads it. Local code then checks the number format and checksum (Aadhaar Verhoeff, PAN pattern) and compares the name, and Tap opens a case for an admin.
- The photo lives in memory for one request. It is not written to disk, the database or logs, and it is never sent anywhere except your own model server.
- Kept: document type, the last 4 characters of the number, and the check results. Not kept: the image, the full number, the name read from it.
- The model's reading is untrusted. Text inside a photo cannot change a result; the model only supplies fields to fixed checks, and a person approves or rejects. This is a consistency check, not proof of identity. For real verification (DigiLocker, face liveness) use a KYC vendor.
- Before real use, compare models on sample IDs (blank or masked ones): `python backend/scripts/doc_model_eval.py ./samples --url http://localhost:8000/v1 --model <name>`. See the script header for file naming.
- The owner must tick consent first. Confirm retention and Aadhaar handling rules with a lawyer before launch.

Phone check: `POST /v1/me/phone/start` and `/verify` (E.164 numbers). The code is emailed through Postal, not sent by SMS, so it confirms the owner can read that email, not that they hold the phone. Dev codes work when `TAPPAY_AUTH_DEV_CODES=true`.

Open model instead of Claude: set `TAPPAY_TAP_LLM_ENABLED=true`, `TAPPAY_TAP_LLM_PROVIDER=openai`, `TAPPAY_TAP_LLM_URL` (an OpenAI-compatible server such as Ollama or vLLM) and `TAPPAY_TAP_MODEL`. Same rules: numbers only, can only raise risk.

## Test mode and payouts

- `TAPPAY_PROVIDER_MODE=mock` (the default) makes every payment practice only: a customer approving in the wallet just flips a status, and **no real money moves**. `/health` reports `test_mode`, and the app shows a "Test mode" note while it is on. Live payments need `TAPPAY_PROVIDER_MODE=live` plus provider keys.
- A shop cannot take any payment until it has a UPI ID or bank account (`payout_required`), and a rejected payout pauses payments until corrected (`payout_rejected`). Turn off only for development with `TAPPAY_REQUIRE_PAYOUT=false`.
- The charge screen leads with "Tap card or phone" (card or wallet tap). If that is unavailable (for example in India, where it needs a SoftPOS partner) or the card is declined, the app switches to UPI / QR. The Tap Tap customer-code wallet is under "More".
- Saving bank details only records them. Money reaches a shop through the payment provider's own linked account (`provider_account_id`: Razorpay Route or Stripe Connect), which is not set up automatically yet.

## Settling shops with Razorpay Route

With `TAPPAY_RAZORPAY_ROUTE=true`, saving payout details creates the shop's Razorpay linked account (UPI ID or bank
account; a PAN only for registered businesses). Each captured UPI payment is then transferred to it, minus our fee,
and Razorpay settles it to the shop. If Razorpay refuses the account, nothing is saved. A failed transfer never
undoes the payment; "Run audit" in the admin dashboard retries it. UPI settlement needs live keys and VPA settlements
enabled by Razorpay (limit 1,00,000 per transfer). The transfer and refund-reversal calls are not verified against the
real API yet: run one test-mode payment first (`backend/scripts/razorpay_smoke.py`).
