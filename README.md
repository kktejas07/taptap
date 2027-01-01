# Tap Tap

Take card taps and UPI payments on a phone, with no card machine.

| Folder | What it is |
| --- | --- |
| `web/src/`, `web/assets/`, `web/app.json` | Merchant app (Expo + React Native, Expo Router). Runs on Android, iOS and the web. |
| `web/backend/` | Payments API (FastAPI, SQLAlchemy). SQLite for local work, PostgreSQL in production. |
| `Dockerfile`, `web/nginx.conf` | Web build of the app, served by nginx. |
| `web/backend/Dockerfile` | The API container. |
| `mobile-kmp/` | A second phone app, in Kotlin Multiplatform. Early work. |

## Run locally

```bash
# API (mock provider, no keys needed)
cd web/backend
pip install -r requirements.txt
python3 -m pytest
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

**1. API** — build type Dockerfile, Dockerfile path `web/backend/Dockerfile`, build context `web/backend`, port **3000**.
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

The database is created, or brought up to date, when the API starts (see "Database changes"). Run one instance only: the
unpaid-payment sweeper, the webhook sender and the rate limit counts live inside the process.
Health check: `GET /health`.

**2. Web app** — build type Dockerfile, root `Dockerfile`, port **80**, build argument
`EXPO_PUBLIC_API_URL=https://<your API address>`.

### Database changes

The schema is versioned with Alembic (`web/backend/migrations`). The API runs any missing migrations each time it starts, inside one
transaction on PostgreSQL, so a failed step changes nothing and the API does not start. A database made by an older version, before
migrations existed, is picked up as it is: the first migration adds what is missing and deletes nothing. Back up the database before
deploying a new migration.

After changing `web/backend/app/models.py`, run this in `web/backend/` and commit the file it writes:

```bash
TAPPAY_DATABASE_URL=sqlite:///./scratch.db alembic upgrade head
TAPPAY_DATABASE_URL=sqlite:///./scratch.db alembic revision --autogenerate --rev-id 0002 -m "what changed"
```

Read the file before committing: a renamed column shows up as one dropped and one added, which would lose its data. A test fails if the
models and the migrations disagree.

### Rate limits

| What | Limit |
| --- | --- |
| All requests with one key | 600 a minute (`TAPPAY_RATE_LIMIT_PER_KEY`, 0 = off) |
| All requests from one address | 3000 a minute (`TAPPAY_RATE_LIMIT_PER_ADDRESS`, 0 = off) |
| Wrong owner PINs (refunds, changing the PIN) | 5, then locked for up to 15 minutes |
| Customer Tap Tap codes | 15 a minute per address and 30 a minute per shop |
| Sign-in, join and phone codes, ID checks, face checks, admin token | small limits per address |

A refused call gets HTTP 429 with `Retry-After`. Provider webhooks and `/health` are never refused. The limits need the caller's real
address, so the container believes `X-Forwarded-For` only from a proxy on a private network, which is how Dokploy's Traefik reaches it.
Set `FORWARDED_ALLOW_IPS` if your proxy has a public address. If a CDN such as Cloudflare sits in front, make Traefik trust the CDN's
addresses too, otherwise all visitors count as the CDN.

### Backups

Set them up in Dokploy and prove one restore with `web/backend/scripts/check_backup.py`: [`web/docs/backups.md`](web/docs/backups.md).

### Refunds and lost answers

`POST /v1/refunds` accepts an `Idempotency-Key`, like payments do: sending the same request again returns the first refund (200 instead of
201). Send one, and reuse it when an answer is lost. A refund whose answer from the provider was lost stays `pending` with its amount set
aside. The API then asks Razorpay or Stripe what happened, and marks it `failed` only if the provider still does not know it after 15
minutes. PhonePe refunds are settled by its webhook only.

A refund made in the Razorpay or Stripe dashboard is booked here too when its webhook arrives. If the provider first says a refund
failed and later that it succeeded, it is booked and the payment is flagged for a person to check.

Known gap, for the card machine (`TAPPAY_RAZORPAY_POS_ENABLED`, off by default): if the API itself stops in the moment between sending
a bill to the machine and saving it, that bill is on the machine but not in the database. Close this before switching the machine on.

Developer webhooks must point to a public address. For tests against localhost set `TAPPAY_WEBHOOK_ALLOW_PRIVATE=true`.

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

On the charge screen, "Scan the customer's code" opens the camera (`web/src/app/scan.tsx`). The customer's Pay with Tap Tap screen shows a
QR holding `taptap:` and the 6 digits; a good read returns to the charge screen with the code filled in, and the shop can still type over it.
Tested in a browser with a fake camera: the camera shows the QR and a scanned code fills the box. The final decode of the QR was not seen
because the test sandbox blocks the scanner download the web build needs; try it on a real phone. Camera access is only asked for when the
shop opens the scan screen.

## UPI tap (trial, not tested on a phone)

On an Android build, while a UPI QR is on screen the shop's phone also answers NFC taps with the same UPI link
(`web/modules/upi-tap`, a small native module that behaves like a read-only NFC tag). A customer could then tap their Android
phone instead of scanning. It compiles in the Android build, but has never been run on a device. NPCI only certifies bank-issued NFC tags, so
PhonePe, Google Pay and other apps may ignore the tap. The QR always stays on screen, and nothing changes on iPhone, the web
or Expo Go.

## Landing page

`public/landing/index.html` is a static page served by the web build at `/landing/`. Its buttons open the web app at `/`.

## Native builds

```bash
npx eas-cli@latest build --platform android
```

The Android app needs Android 8 or newer, because the Stripe Terminal library does (`minSdkVersion` in `web/app.json`).
Steps for trying it on real phones: `web/docs/phone-test.md`.

Card tap on the phone (Stripe) needs a native dev build (not Expo Go), a Stripe account with Terminal, and an NFC phone — see "Demo accounts and manual tap testing" above for Android, iPhone and the India/Razorpay POS paths.
The web build stores the device token in the browser's local storage; phones use the OS keystore.

## What has been verified

- Backend: automated tests, run on SQLite and on PostgreSQL 16.
- Web app, in a headless browser against the API in mock mode: sign in with an emailed code, shop and bank setup, a sale, refund, owner PIN, staff charge limit, a second phone joining with a code and being removed, notifications, profile, sales by day, help, terms, delete account, and the landing page.
- App: TypeScript check, lint, Android and web bundles.
- Android release build in an Android 9 emulator against the API in mock mode: sign in, a UPI QR payment, a refund.

Not verified: real Razorpay, PhonePe, Stripe or Postal calls (tested against mocked HTTP only), the app on a physical phone, and card tap.

## Before taking real money

Follow the "Going live: real payments" checklist below (env, webhook subscriptions, one test-mode tap per gateway). Set up database backups first (`web/docs/backups.md`).
Not built yet: bank verification and payouts (these go through the payment provider's onboarding; only the last 4 digits of the account are kept).

## Alerts, app lock, languages, GST (new)

- **Push alerts** ("₹1,250 received", declined, needs-a-check, and the customer's approval request) go through Expo's push service. To receive them on a phone you need a real build with a push key: run `eas init` (adds the project id to `app.json`), then `eas credentials` and add a Firebase (FCM) key for Android, and an Apple push key for iPhone. Alerts do nothing in the web build or Expo Go. Turn them off server-wide with `TAPPAY_PUSH_ENABLED=false` or the Gateways screen (below).
- **Email, SMS and WhatsApp payment alerts**: the same events (received, declined, needs a check, approval requested, refund completed/failed, and Route transfers released/failed to the shop's payout account) also go to the shop owner by email, and to their verified phone number by SMS and WhatsApp when those gateways are configured. Email uses Postal (`TAPPAY_POSTAL_*`, also used for sign-in codes and receipts). SMS/WhatsApp use a generic HTTPS gateway each — `POST {"to","from","text"}` with `Authorization: Bearer <key>` to `TAPPAY_SMS_URL`/`TAPPAY_WHATSAPP_URL` with `TAPPAY_SMS_*`/`TAPPAY_WHATSAPP_*` keys and sender — point them at your provider or a small bridge service; template approval for WhatsApp lives on your provider side. Owners can turn individual events off under Notifications; alerts never block a payment. Developer webhooks (`payment.*`, `refund.*`) fire alongside all of these.
- **Superadmin Gateways screen** (Admin dashboard → Gateways, emails in `TAPPAY_ADMIN_EMAILS` only): shows each gateway's status (configured or not, test/live preview, source) and can save Razorpay/Stripe keys and POS settings without a redeploy. Saved values are Fernet-encrypted in the database and win over environment variables; empty clears back to the environment. It needs `TAPPAY_SETTINGS_ENCRYPTION_KEY` (generate with `python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`); without it the screen is read-only. The same screen switches the email/SMS/WhatsApp/push alert channels on or off platform-wide (sign-in codes, receipts and daily summaries are unaffected).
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

Face check (`POST /v1/me/face`, app screen "Face check"): the person turns their head left and right while the app takes 7 frames. A VisionaryX server you host (`TAPPAY_FACE_URL`, `TAPPAY_FACE_KEY` with the `verify` scope; its version must have `/api/v1/ext/verify/face`) measures them and keeps nothing. Tap Tap stores only numbers (pictures with one face, head-turn range, lowest, middle and highest match to the ID photo) in a `face_check` case, and shows them to the admin. It suggests approval only when every clear picture matches the ID photo. At most 4 checks run at once, each for at most 40 seconds, and none holds a database connection while it waits. Without `TAPPAY_FACE_URL` the check is off: `GET /v1/me` says `face_check: false`, the app does not offer it, and the endpoint answers `face_check_unavailable`. Signing up never needs it. The ID photo is held in app memory only, to compare against, and dropped when the person leaves the screen. The camera's own cached copies on the phone are deleted as soon as they are read. A head turn stops a photo held up to the camera; it does not stop a replayed video or a deepfake, which is why a person decides.

Document check (`POST /v1/merchants/{id}/documents`, app screen "ID check"): a person photographs a PAN, Aadhaar or passport. A vision model **you host** (`TAPPAY_DOC_CHECK_ENABLED=true`, `TAPPAY_DOC_LLM_URL` for an OpenAI-compatible server such as vLLM or Ollama running for example Qwen2.5-VL, `TAPPAY_DOC_MODEL`) reads it. Local code then checks the number format and checksum (Aadhaar Verhoeff, PAN pattern) and compares the name, and Tap opens a case for an admin.
- The photo lives in memory for one request. It is not written to disk, the database or logs, and it is never sent anywhere except your own model server.
- Kept: document type, the last 4 characters of the number, and the check results. Not kept: the image, the full number, the name read from it.
- The model's reading is untrusted. Text inside a photo cannot change a result; the model only supplies fields to fixed checks, and a person approves or rejects. This is a consistency check, not proof of identity. For real verification (DigiLocker, face liveness) use a KYC vendor.
- Before real use, compare models on sample IDs (blank or masked ones): `python web/backend/scripts/doc_model_eval.py ./samples --url http://localhost:8000/v1 --model <name>`. See the script header for file naming.
- The owner must tick consent first. Confirm retention and Aadhaar handling rules with a lawyer before launch.

Phone check: `POST /v1/me/phone/start` and `/verify` (E.164 numbers). The code is emailed through Postal, not sent by SMS, so it confirms the owner can read that email, not that they hold the phone. Dev codes work when `TAPPAY_AUTH_DEV_CODES=true`.

Open model instead of Claude: set `TAPPAY_TAP_LLM_ENABLED=true`, `TAPPAY_TAP_LLM_PROVIDER=openai`, `TAPPAY_TAP_LLM_URL` (an OpenAI-compatible server such as Ollama or vLLM) and `TAPPAY_TAP_MODEL`. Same rules: numbers only, can only raise risk.

## Test mode and payouts

- `TAPPAY_PROVIDER_MODE=mock` (the default) makes every payment practice only: a customer approving in the wallet just flips a status, and **no real money moves**. `/health` reports `test_mode`, and the app shows a "Test mode" note while it is on. Live payments need `TAPPAY_PROVIDER_MODE=live` plus provider keys.
- A shop cannot take any payment until it has a UPI ID or bank account (`payout_required`), and a rejected payout pauses payments until corrected (`payout_rejected`). Turn off only for development with `TAPPAY_REQUIRE_PAYOUT=false`.
- The charge screen leads with "Tap card or phone" (card or wallet tap). If that is unavailable or the card is declined, the app switches to UPI / QR. The Tap Tap customer-code wallet is under "More". In India, card tap runs on the shop's Razorpay POS device (see below); in Stripe Terminal countries it reads the card on the merchant's own phone.
- Saving bank details only records them. Money reaches a shop through the payment provider's own linked account (`provider_account_id`: Razorpay Route or Stripe Connect), which is not set up automatically yet.

## Card tap in India with Razorpay POS

Razorpay has no public SDK that turns the merchant's own phone here into a card reader (its SoftPOS app is Razorpay's own, and the POS Android SDK — a native `.aar` — runs on a POS device). The documented integration is Razorpay POS Unified APIs (Wireless Push): our API creates an order, pushes `initiate_checkout` to the shop's POS device, the customer taps their contactless card or wallet **on that device**, and `payment.authorized`/`payment.captured` webhooks mark the Tap Tap payment captured. Cancelling closes the checkout on the device; refunds resolve the order to its Razorpay payment first. A declined tap is ignored (the customer can retry on the device while the checkout is open). The app shows a waiting screen meanwhile, with UPI / QR one tap away. On iPhone the same flow works — the tap is on the POS device, not the iPhone; Razorpay's iOS DigiPOS is for Apple Premium Resellers and still needs a PAX reader. True tap-on-iPhone needs a PSP with Apple's Tap to Pay entitlement in the merchant's country (the existing Stripe Terminal path covers Stripe's countries, not India).

Setup: POS account + device running the Razorpay POS app, `device_id`/`store_id` from the Razorpay POS Integrations team (`pos-support@razorpay.com`), then `TAPPAY_RAZORPAY_POS_ENABLED=true` (the env device/store ids are fallbacks; a shop's own `pos_device_id` set via the merchant create/update API wins). Subscribe the Razorpay webhook (`/v1/providers/razorpay/webhook`) to `payment.authorized`, `payment.captured`, `refund.processed` and `refund.failed`. Minimum ₹1; above the RBI contactless limit the device asks for PIN/contact handling itself. Not verified against a real POS device yet: run one test-mode tap first.

## Demo accounts and manual tap testing

Create demo shops (India + US, payout details filled, 12-hour phone tokens printed) against a running API:

```bash
cd web/backend
TAPPAY_PROVIDER_MODE=mock uvicorn app.main:app --port 3000   # mock: no keys, no real money
python3 scripts/demo_accounts.py --url http://localhost:3000 --admin-token dev-admin-token
# live placeholders to replace: --pos-device-id <Razorpay POS device> --stripe-location-id tml_...
```

Enter one shop at a time in the app's Connect screen (Server URL, Device token, Merchant ID, Country). Then charge:

| Shop | Android phone | iPhone |
| --- | --- | --- |
| India (mock) | "Tap card or phone" → **Simulate the customer's tap**; UPI QR simulates the same way | Same — the app is identical, only the phone differs |
| India (live Razorpay POS) | Amount appears on the POS device; customer taps their card **on the POS device** | Same waiting screen; tap is still on the POS device (iOS has no Razorpay phone reader) |
| US (mock) | Simulate the tap, on web or phone | Simulate the tap |
| US (live Stripe, test keys) | Dev build (not Expo Go): the SDK's **simulated reader** presents the card itself — no physical card needed. Success card `4242 4242 4242 4242`, Mastercard `5555 5555 5555 4444`, decline `4000 0000 0000 0002` | Same simulated reader in a dev build |
| US (live Stripe, real card) | Tap to Pay on Android: eligible NFC Android phone (Android 13+, recent security patch, non-rooted), dev build, real `tml_...` location | Tap to Pay on iPhone: iPhone XS or later with a passcode. **First** request the Tap to Pay entitlement for this bundle id in the Apple Developer portal (PSP: Stripe) — `app.json` already carries `com.apple.developer.proximity-reader.payment.acceptance`, and iOS builds will fail signing until Apple approves it. App Store review also requires Apple's "How to Tap" education overlay (native tweak, iOS 18+ API) before submission |

Notes: Stripe test keys (`sk_test_`) automatically switch the SDK to the simulated reader; live keys tap for real. Physical Stripe test cards use amount endings `.00` (approve) / `.01` (decline). India has no Stripe Tap to Pay (not a supported country) and no Razorpay phone reader, so an Indian shop's real card tap is the POS device; the phone (Android or iPhone) only displays the bill. Razorpay test mode: `rzp_test_` keys plus a POS device in test mode (ask the POS team to turn test mode off on the device when going live).

## Going live: real payments (no mock)

Live mode is a server setting, not an app build: with `TAPPAY_PROVIDER_MODE=live` every charge goes to the real gateway, the mock simulate endpoint answers 404, and there is no practice mode. Do it in this order — test keys first, one real tap, then live keys.

**1. Server environment** (e.g. in Dokploy, never in the repo): `TAPPAY_PROVIDER_MODE=live`, a long random `TAPPAY_ADMIN_TOKEN`, `TAPPAY_PUBLIC_BASE_URL=https://<your API>`, and **no** `TAPPAY_AUTH_DEV_CODES`. Then `GET /health` must show `"test_mode": false` and `"stripe_configured"/"razorpay_configured": true` for the gateways you use — it reports configuration only, never key values.

**2. Stripe** (merchants in Stripe-supported countries only; India is not one — see the Razorpay path): create a Terminal location in the Stripe Dashboard and put its `tml_...` id on the merchant (`terminal_location_id` at creation, or `--stripe-location-id` in `demo_accounts.py`). Add a webhook endpoint `https://<API>/v1/providers/stripe/webhook` subscribed to `payment_intent.succeeded`, `payment_intent.payment_failed`, `payment_intent.canceled`, `refund.created`, `refund.updated`, `refund.failed`. Ship a dev build (not Expo Go) on an eligible phone (Android 13+ NFC / iPhone XS+); for iPhone, Apple must first approve the Tap to Pay entitlement for this bundle id (see above). Verify credentials with `STRIPE_SECRET_KEY=sk_test_... python3 backend/scripts/stripe_smoke.py`, tap with test keys (the simulated reader needs no physical card), then swap in `sk_live_...`.

**3. Razorpay** (India): `rzp_live_...` keys plus `TAPPAY_RAZORPAY_WEBHOOK_SECRET`; for card tap also a POS account/device with its `device_id` (per shop, or `TAPPAY_RAZORPAY_POS_DEVICE_ID` as fallback) and `TAPPAY_RAZORPAY_POS_ENABLED=true` — ask Razorpay POS support to turn test mode off on the device when you go live. Webhook `https://<API>/v1/providers/razorpay/webhook` subscribed to `payment.authorized`, `payment.captured`, `qr_code.credited`, `refund.processed`, `refund.failed`, and `payment.dispute.created`, `payment.dispute.won`, `payment.dispute.lost`, `payment.dispute.closed` so a questioned payment is flagged. Verify with `backend/scripts/razorpay_smoke.py` (UPI QR) and `backend/scripts/razorpay_pos_smoke.py` (POS tap on the device it pushes to) using test keys, plus one test-mode POS tap through the app before live keys. **A UPI QR made with test keys cannot be paid**: Razorpay says only live-mode QR codes can be scanned ([FAQ](https://razorpay.com/docs/payments/qr-codes/faqs)), and UPI QR through the API is a feature you ask Razorpay support to switch on ([docs](https://razorpay.com/docs/api/qr-codes/create)). So test keys prove that QR codes can be created and closed, and the first full check is a real ₹1 payment with live keys: charge ₹1, pay it from your own UPI app, open the receipt, refund it in the app, and confirm both in the Razorpay dashboard. If the webhook cannot reach your server yet (e.g. laptop testing), the app still completes: polling a POS payment reconciles it from Razorpay's order status. `TAPPAY_RAZORPAY_ROUTE=true` additionally settles each shop through its linked account (see below); without it, Razorpay settles the POS/UPI account directly.

**4. Shops:** each real shop must save payout details before its first charge (enforced in live mode too), and Stripe shops need their real `tml_...`. Roll out to one shop, take one small real tap, check the provider dashboard and the receipt, then open it up. Rollback is `TAPPAY_PROVIDER_MODE=mock` — in-flight provider webhooks are still processed, because they are verified per provider, not by mode. Set up and prove database backups first (`web/docs/backups.md`).

## Settling shops with Razorpay Route

With `TAPPAY_RAZORPAY_ROUTE=true`, saving payout details creates the shop's Razorpay linked account (UPI ID or bank
account; a PAN only for registered businesses). Each captured UPI payment is then transferred to it, minus our fee,
and Razorpay settles it to the shop. If Razorpay refuses the account, nothing is saved. A failed transfer never
undoes the payment; "Run audit" in the admin dashboard retries it. UPI settlement needs live keys and VPA settlements
enabled by Razorpay (limit 1,00,000 per transfer). The transfer and refund-reversal calls are not verified against the
real API yet: check them with the ₹1 live payment described above, on one shop, before switching Route on for others.
