"""GST invoice for one payment, and a sales export for the shop's accountant."""
from __future__ import annotations

import csv
import html
import io
from datetime import date as date_type, datetime, time, timedelta, timezone

from fastapi import APIRouter, Depends, Query, Response
from fastapi.responses import HTMLResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import tax
from .auth import Principal, merchant_for, require_principal, require_secret
from .db import get_db
from .errors import ApiError
from .models import Merchant, Payment

router = APIRouter()
PAID_STATES = ("captured", "partially_refunded", "refunded")
MAX_EXPORT_DAYS = 366
MAX_EXPORT_ROWS = 20000


def _gst_ready(m: Merchant) -> bool:
    return m.country == "IN" and m.gst_rate_bps is not None and tax.valid_gstin(m.tax_id)


def _invoice(payment: Payment) -> dict:
    m = payment.merchant
    if not _gst_ready(m):
        raise ApiError(409, "gst_not_set", "Add the shop's GSTIN and GST rate in Settings to get GST invoices")
    if payment.state not in PAID_STATES:
        raise ApiError(409, "invalid_state", "Only a paid payment has an invoice")
    split = tax.split_inclusive(payment.amount_minor, m.gst_rate_bps)
    return {"invoice_no": "TT-" + payment.id[-8:].upper(), "date": payment.created_at.date().isoformat(),
            "seller": {"name": m.name, "gstin": m.tax_id.strip().upper(), "address": m.address},
            "currency": payment.currency, "gst_rate_bps": m.gst_rate_bps, "total_minor": payment.amount_minor,
            "refunded_minor": payment.refunded_minor, "tax_included": True, **split}


@router.get("/v1/payments/{payment_id}/invoice")
def payment_invoice(payment_id: str, p: Principal = Depends(require_principal), db: Session = Depends(get_db)):
    payment = db.get(Payment, payment_id)
    if not payment:
        raise ApiError(404, "not_found", "Payment not found")
    merchant_for(db, p, payment.merchant_id)
    return _invoice(payment)


def _m(minor: int, cur: str) -> str:
    return f"{cur} {minor / 100:,.2f}"


@router.get("/r/{token}/invoice", response_class=HTMLResponse)
def public_invoice(token: str, db: Session = Depends(get_db)):
    """The customer's printable GST invoice, opened from the same private link as the receipt."""
    payment = db.scalar(select(Payment).where(Payment.receipt_token == token))
    if not payment or payment.state not in PAID_STATES or not _gst_ready(payment.merchant):
        return HTMLResponse("<h1>Invoice not found</h1>", status_code=404)
    i = _invoice(payment)
    c, r = payment.currency, i["seller"]
    rate = f"{i['gst_rate_bps'] / 100:g}%"
    half = f"{i['gst_rate_bps'] / 200:g}%"
    addr = f"<div>{html.escape(r['address'])}</div>" if r["address"] else ""
    return HTMLResponse(f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex"><title>Invoice {i['invoice_no']}</title>
<style>body{{font-family:Roboto,system-ui,sans-serif;background:#F5F6FA;color:#0F1A3D;margin:0;padding:24px}}
main{{max-width:480px;margin:0 auto;background:#fff;border:1px solid #DDE1EC;border-radius:22px;padding:28px}}
h1{{font-size:22px;margin:0 0 4px}}table{{width:100%;border-collapse:collapse;margin-top:16px}}
td{{padding:10px 0;border-top:1px solid #DDE1EC}}td:last-child{{text-align:right;font-weight:700}}
.tot td{{font-size:20px}}button{{margin-top:20px;width:100%;padding:16px;border:0;border-radius:16px;background:#2447F9;color:#fff;font-size:17px;font-weight:700}}
small{{display:block;margin-top:16px;color:#55607A}}@media print{{button{{display:none}}body{{background:#fff}}}}</style></head>
<body><main><h1>Tax invoice</h1><div><strong>{html.escape(r['name'])}</strong></div>{addr}<div>GSTIN {html.escape(r['gstin'])}</div>
<table><tr><td>Invoice no.</td><td>{i['invoice_no']}</td></tr><tr><td>Date</td><td>{i['date']}</td></tr>
<tr><td>Taxable value</td><td>{_m(i['taxable_minor'], c)}</td></tr>
<tr><td>CGST {half}</td><td>{_m(i['cgst_minor'], c)}</td></tr><tr><td>SGST {half}</td><td>{_m(i['sgst_minor'], c)}</td></tr>
<tr class="tot"><td>Total (GST {rate} included)</td><td>{_m(i['total_minor'], c)}</td></tr></table>
<button onclick="window.print()">Print or save as PDF</button>
<small>Counter sale within one state. Issued with Tap Tap. This invoice holds no card or account details.</small></main></body></html>""")


def _safe(value: object) -> str:
    """Stop a spreadsheet from running text that starts like a formula (CSV injection)."""
    s = "" if value is None else str(value)
    return "'" + s if s[:1] in ("=", "+", "-", "@", "\t", "\r") else s


@router.get("/v1/merchants/{merchant_id}/export.csv")
def export_csv(merchant_id: str, start: date_type = Query(alias="from"), end: date_type = Query(alias="to"),
               p: Principal = Depends(require_secret), db: Session = Depends(get_db)):
    """Every payment from one UTC day to another (both included), for the accountant. Owner or secret key only."""
    m = merchant_for(db, p, merchant_id)
    if end < start:
        raise ApiError(422, "bad_range", "The end date is before the start date")
    if (end - start).days + 1 > MAX_EXPORT_DAYS:
        raise ApiError(422, "range_too_long", "Pick at most one year at a time")
    lo = datetime.combine(start, time.min, tzinfo=timezone.utc)
    hi = datetime.combine(end + timedelta(days=1), time.min, tzinfo=timezone.utc)
    rows = db.scalars(select(Payment).where(Payment.merchant_id == m.id, Payment.created_at >= lo, Payment.created_at < hi)
                      .order_by(Payment.created_at).limit(MAX_EXPORT_ROWS + 1)).all()
    if len(rows) > MAX_EXPORT_ROWS:
        raise ApiError(422, "too_many_rows", "Too many payments in this range. Pick a shorter range.")
    gst = _gst_ready(m)
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["date_utc", "receipt_no", "state", "method", "currency", "amount", "refunded", "net", "reference"]
               + (["taxable_value", "cgst", "sgst"] if gst else []))
    for r in rows:
        paid = r.state in PAID_STATES
        net = r.amount_minor - r.refunded_minor if paid else 0
        line = [r.created_at.strftime("%Y-%m-%d %H:%M:%S"), "TT-" + r.id[-8:].upper(), r.state, r.method, r.currency,
                f"{r.amount_minor / 100:.2f}", f"{r.refunded_minor / 100:.2f}", f"{net / 100:.2f}", _safe(r.reference)]
        if gst:
            s = tax.split_inclusive(r.amount_minor, m.gst_rate_bps) if paid else {"taxable_minor": 0, "cgst_minor": 0, "sgst_minor": 0}
            line += [f"{s['taxable_minor'] / 100:.2f}", f"{s['cgst_minor'] / 100:.2f}", f"{s['sgst_minor'] / 100:.2f}"]
        w.writerow(line)
    name = f"tap-tap-sales-{start.isoformat()}-to-{end.isoformat()}.csv"
    return Response(out.getvalue(), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{name}"'})
