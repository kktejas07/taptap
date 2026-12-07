"""Per-country currency and contactless no-PIN limits.

Limits are hints for the app only; the issuer and provider make the real decision.
Values come from the architecture doc and must be re-checked against each provider
before launch (verified=False means taken from an older comparison table).
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class CountryConfig:
    currency: str
    no_pin_limit_minor: int | None  # None = no national limit, issuers decide
    pin_supported: bool | None  # None = confirm with provider
    verified: bool
    note: str = ""


_EUR = dict(currency="EUR", no_pin_limit_minor=5000, pin_supported=True, verified=True, note="EU rules, 50 EUR")

COUNTRIES: dict[str, CountryConfig] = {
    "IN": CountryConfig("INR", 500000, None, True, "RBI no-PIN limit Rs 5,000"),
    "US": CountryConfig("USD", None, True, True, "No national limit; issuers decide"),
    "GB": CountryConfig("GBP", 10000, True, True, "FCA cap removed March 2026; most banks kept 100 GBP"),
    "CA": CountryConfig("CAD", 25000, True, True, "Interac limit is CAD 100"),
    "AU": CountryConfig("AUD", 20000, True, True, "AUD 100 to 200 by scheme"),
    "NZ": CountryConfig("NZD", 20000, True, False),
    "SG": CountryConfig("SGD", 20000, True, False),
    # Middle East: limits not confirmed, so the app should not enforce them. Kuwait, Bahrain and Oman use
    # 3-decimal currencies and are left out until minor-unit handling is added for them.
    "AE": CountryConfig("AED", None, None, False, "Confirm contactless limit with the provider"),
    "SA": CountryConfig("SAR", None, None, False, "Confirm contactless limit with the provider"),
    "QA": CountryConfig("QAR", None, None, False, "Confirm contactless limit with the provider"),
    "HK": CountryConfig("HKD", 100000, None, False),
    "CZ": CountryConfig("CZK", 50000, True, True),
    "DK": CountryConfig("DKK", 35000, True, True),
    "SE": CountryConfig("SEK", 40000, True, False),
    "NO": CountryConfig("NOK", 50000, True, False),
    "PL": CountryConfig("PLN", 10000, True, False),
    "CH": CountryConfig("CHF", 8000, True, False),
}
for _c in ("AT", "BE", "FI", "FR", "DE", "IE", "IT", "LU", "NL", "PT", "ES"):
    COUNTRIES[_c] = CountryConfig(**_EUR)


# Referral bonus per qualified referral, in minor units. Tracking only: nothing pays this out automatically.
REFERRAL_BONUS_MINOR = {"IN": 2000, "US": 500, "AE": 1000}


def get_country(code: str) -> CountryConfig | None:
    return COUNTRIES.get(code.upper())
