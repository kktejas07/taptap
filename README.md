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
python3 -m pytest                      # 31 tests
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
| `TAPPAY_POSTAL_URL`, `TAPPAY_POSTAL_API_KEY`, `TAPPAY_POSTAL_FROM` | Postal mail server for emailed receipts. |

Tables are created on first start. Run one instance only: the unpaid-payment sweeper and webhook sender run inside the process.
Health check: `GET /health`.

**2. Web app** — build type Dockerfile, root `Dockerfile`, port **80**, build argument
`EXPO_PUBLIC_API_URL=https://<your API address>`.

Provider webhooks: point Razorpay at `/v1/providers/razorpay/webhook` and Stripe at `/v1/providers/stripe/webhook`.

## Native builds

```bash
npx eas-cli@latest build --platform android
```

Card tap needs a native build (not Expo Go), a Stripe account with Terminal, and an NFC phone.
The web build stores the device token in the browser's local storage; phones use the OS keystore.

## What has been verified

- Backend: 31 automated tests, run on SQLite and on PostgreSQL 16.
- Web app: a full sale in a headless browser against the API in mock mode (welcome, connect, charge, UPI QR, paid, receipt, thank-you, feedback).
- App: TypeScript check, lint, Android and web bundles.

Not verified: real Razorpay, PhonePe, Stripe or Postal calls (tested against mocked HTTP only), the app on a physical phone, and card tap.

## Before taking real money

Add database migrations (Alembic), rate limiting, backups, and sandbox tests for each provider.
Sign-in, bank onboarding, in-app refunds, payouts and push notifications are designed but not built.
