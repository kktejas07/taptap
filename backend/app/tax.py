"""GST helpers for Indian shops. Prices are treated as tax-inclusive, the way small shops quote them.

The tax is split half CGST and half SGST (a sale inside one state). A sale to a customer in another state would
carry IGST instead; Tap Tap does not know the customer's state, so this is a simple counter-sale invoice, not tax advice.
"""
from __future__ import annotations

import re

GSTIN_RE = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")


def valid_gstin(value: str | None) -> bool:
    return bool(value and GSTIN_RE.match(value.strip().upper()))


def split_inclusive(amount_minor: int, rate_bps: int) -> dict:
    """Split a tax-inclusive amount into taxable value and tax, in minor units (paise). Rounds to the nearest paisa."""
    taxable = (amount_minor * 10000 * 2 + (10000 + rate_bps)) // ((10000 + rate_bps) * 2)
    tax = amount_minor - taxable
    cgst = tax // 2
    return {"taxable_minor": taxable, "tax_minor": tax, "cgst_minor": cgst, "sgst_minor": tax - cgst}
