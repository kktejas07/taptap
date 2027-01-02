from functools import lru_cache

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="TAPPAY_", env_file=".env", extra="ignore")

    # Hosting platforms usually provide DATABASE_URL and CORS_ORIGIN without a prefix, so both spellings work.
    database_url: str = Field(default="sqlite:///./tappay.db", validation_alias=AliasChoices("TAPPAY_DATABASE_URL", "DATABASE_URL"))
    # Web origins allowed to call the API from a browser, comma separated. Empty = no browser access.
    cors_origin: str = Field(default="", validation_alias=AliasChoices("TAPPAY_CORS_ORIGIN", "CORS_ORIGIN"))
    admin_token: str = "dev-admin-token"
    # Comma-separated emails allowed to open the admin dashboard (signed in with the normal emailed code).
    admin_emails: str = ""
    # SMS for phone checks: a generic HTTPS gateway (POST json {to, from, text} with a bearer key). Adapt sms.py to your vendor.
    # The Tap agent decides with fixed rules. Optionally Claude can add a second opinion that can only raise risk.
    # Document checking: a vision model YOU host (OpenAI-compatible, for example Qwen2.5-VL on vLLM or Ollama). Images never go anywhere else.
    doc_check_enabled: bool = False
    doc_llm_url: str = ""
    doc_llm_api_key: str = ""
    doc_model: str = "qwen2.5vl"
    # Face check: a VisionaryX server YOU host (its /api/v1/ext/verify/face endpoint, an API key with the 'verify' scope).
    # Selfie frames are sent for measuring and thrown away on both sides. Empty URL = the face check is off.
    face_url: str = ""
    face_key: str = ""
    face_match_min: float = 0.35  # how closely the selfie must match the face on the ID (cosine, 0 to 1)
    tap_llm_enabled: bool = False
    # "anthropic" (Claude API) or "openai": any OpenAI-compatible server, such as a self-hosted open model on Ollama or vLLM.
    tap_llm_provider: str = "anthropic"
    tap_llm_url: str = "http://localhost:11434/v1"
    tap_llm_api_key: str = ""
    anthropic_api_key: str = ""
    tap_model: str = "claude-sonnet-5-5"
    # "mock": every country and method routes to the mock adapter (local dev, app testing)
    # "live": routes to Stripe / PhonePe by country and method
    provider_mode: str = "mock"
    # A shop must have somewhere to receive money (UPI ID or bank account) before it can take any payment.
    require_payout: bool = True
    platform_fee_bps: int = 0
    # Postal mail server for receipts. Keep the key in the environment or .env, never in code.
    postal_url: str = ""
    postal_api_key: str = ""
    postal_from: str = ""       # e.g. receipts@yourdomain.com, on a domain verified in Postal
    postal_from_name: str = "Tap Tap"
    # Sign-in codes go by email (Postal). When true, the code is also returned in the API response so the app
    # can be tried without a mail server. NEVER enable on a server that holds real shops.
    auth_dev_codes: bool = False
    public_base_url: str = ""  # e.g. https://pay.example.com; used in receipt links. Empty = the request host
    payment_expiry_minutes: int = 20  # unpaid payments older than this are cancelled by the sweeper
    run_webhook_worker: bool = True
    # Developer webhooks may not point into the server's own network. Turn on only to test against localhost.
    webhook_allow_private: bool = False
    # Ceilings on all requests per minute, on top of the small limits on sign-in codes and PINs. 0 = no ceiling.
    # Many shops can share one address (mobile networks), so the address ceiling is much higher.
    rate_limit_per_key: int = 600
    rate_limit_per_address: int = 3000
    # Push notifications go through Expo's push service. Turn off with TAPPAY_PUSH_ENABLED=false.
    push_enabled: bool = True
    push_url: str = "https://exp.host/--/api/v2/push/send"
    # SMS and WhatsApp alerts use a generic HTTPS gateway per channel: POST json {"to","from","text"}
    # with Authorization: Bearer <key>. Point these at your SMS/WhatsApp provider's API (or a small bridge
    # service you control); empty = that channel stays off and alerts simply skip it. See app/alerts.py.
    sms_url: str = ""
    sms_api_key: str = ""
    sms_from: str = ""       # sender id/number your gateway sends from
    whatsapp_url: str = ""
    whatsapp_api_key: str = ""
    whatsapp_from: str = ""  # WhatsApp sender number (template approval lives on your provider side)
    # Superadmin channel switches for payment alerts (Gateways screen). These gate alert sending only;
    # sign-in codes, receipts and daily summaries are unaffected. Default on; a channel also needs its
    # gateway configured above before anything is sent on it.
    email_alerts_enabled: bool = True
    sms_alerts_enabled: bool = True
    whatsapp_alerts_enabled: bool = True
    push_alerts_enabled: bool = True
    # Fernet key encrypting gateway keys saved from the superadmin Gateways screen (generate with
    # cryptography.fernet.Fernet.generate_key()). Empty = keys stay environment-only and the screen is read-only.
    settings_encryption_key: str = ""
    # The daily summary email covers the previous UTC day and is sent after this hour (UTC).
    daily_summary_hour_utc: int = 3

    stripe_secret_key: str = ""
    stripe_webhook_secret: str = ""
    stripe_api_base: str = "https://api.stripe.com"

    # Extra countries to send card_tap to Stripe, comma separated (e.g. "IN,AE") once Stripe enables
    # Terminal / Tap to Pay for that account. Empty by default because availability is not confirmed.
    stripe_extra_tap_countries: str = ""
    # Which gateway serves UPI in India: razorpay | phonepe
    india_upi_provider: str = "razorpay"
    razorpay_key_id: str = ""
    razorpay_key_secret: str = ""
    razorpay_webhook_secret: str = ""
    # Razorpay Route: money is collected in our Razorpay account, then moved to each shop's linked account,
    # which Razorpay settles to the shop's bank or UPI ID. Off until Route is enabled on the Razorpay account.
    razorpay_route: bool = False
    # Razorpay POS (card tap in India): create an order, push the checkout to the shop's POS device, and the
    # customer taps their card on that device. Wireless Push mode; the wired gateway (localhost:8080 on the
    # billing machine) is not used. Off until the shop has a POS account and device with the Razorpay POS app.
    razorpay_pos_enabled: bool = False
    razorpay_pos_device_id: str = ""  # default device when a merchant has none of its own (single-shop pilot)
    razorpay_pos_store_id: str = ""  # optional in Wireless Push; mandatory for Wired
    phonepe_env: str = "sandbox"  # sandbox | production
    phonepe_client_id: str = ""
    phonepe_client_version: str = ""
    phonepe_client_secret: str = ""
    phonepe_webhook_username: str = ""
    phonepe_webhook_password: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
