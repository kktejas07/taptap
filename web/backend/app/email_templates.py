"""Branded transactional emails: sign-in codes, phone checks, receipts and daily summaries.

The markup is deliberately plain: tables, inline styles, no external CSS, images, scripts or tracking.
That is what keeps it looking the same in Gmail, Outlook, Apple Mail and the phone clients, and it keeps
the messages out of spam. Every function returns (subject, plain_text, html).
"""
from __future__ import annotations

import html
from datetime import datetime

BRAND = "#2447F9"
ACCENT = "#D81F2A"
INK = "#0F1A3D"
MUTE = "#55607A"
LINE = "#DDE1EC"
BG = "#F5F6FA"
CARD = "#FFFFFF"
FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif"


def _e(value: object) -> str:
    return html.escape(str(value), quote=True)


def money(minor: int, currency: str | None) -> str:
    return f"{(currency or '').strip()} {minor / 100:,.2f}".strip()


def _wordmark() -> str:
    return (
        f'<table role="presentation" cellpadding="0" cellspacing="0" border="0"><tr>'
        f'<td style="padding-right:10px;line-height:0">'
        f'<span style="display:inline-block;width:22px;height:22px;border-radius:11px;background:{BRAND}"></span>'
        f'<span style="display:inline-block;width:22px;height:22px;border-radius:11px;background:{ACCENT};'
        f'margin-left:-7px;opacity:.92"></span></td>'
        f'<td style="font-family:{FONT};font-size:21px;font-weight:800;color:{INK};letter-spacing:-.4px">tap tap</td>'
        f'</tr></table>'
    )


def _button(label: str, url: str) -> str:
    return (
        f'<table role="presentation" cellpadding="0" cellspacing="0" border="0" style="margin:24px 0 0"><tr>'
        f'<td style="border-radius:14px;background:{BRAND}">'
        f'<a href="{_e(url)}" target="_blank" rel="noopener" '
        f'style="display:inline-block;padding:15px 30px;font-family:{FONT};font-size:16px;font-weight:700;'
        f'color:#ffffff;text-decoration:none;border-radius:14px">{_e(label)}</a></td></tr></table>'
    )


def _code_box(code: str) -> str:
    return (
        f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" '
        f'style="background:{BG};border:1px solid {LINE};border-radius:16px;margin:22px 0">'
        f'<tr><td align="center" style="padding:22px 12px;font-family:{FONT};font-size:38px;font-weight:800;'
        f'color:{INK};letter-spacing:10px;line-height:1">{_e(code)}</td></tr></table>'
    )


def _details(rows: list[tuple[str, str]]) -> str:
    body = "".join(
        f'<tr><td style="padding:12px 0;border-top:1px solid {LINE};font-family:{FONT};font-size:15px;'
        f'color:{MUTE};white-space:nowrap">{_e(label)}</td>'
        f'<td style="padding:12px 0;border-top:1px solid {LINE};font-family:{FONT};font-size:15px;'
        f'font-weight:600;color:{INK};text-align:right">{_e(value)}</td></tr>'
        for label, value in rows
    )
    return f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">{body}</table>'


def _layout(preheader: str, title: str, body: str) -> str:
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="light">
<meta name="supported-color-schemes" content="light">
<title>{_e(title)}</title>
</head>
<body style="margin:0;padding:0;background:{BG};-webkit-text-size-adjust:100%">
<div style="display:none;max-height:0;overflow:hidden;opacity:0;color:transparent;font-size:1px">{_e(preheader)}</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="background:{BG};padding:32px 12px">
<tr><td align="center">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width:560px;background:{CARD};border:1px solid {LINE};border-radius:22px;overflow:hidden">
<tr><td style="padding:28px 34px 0">{_wordmark()}</td></tr>
<tr><td style="padding:24px 34px 34px">{body}</td></tr>
</table>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width:560px">
<tr><td style="padding:18px 10px 0;text-align:center;font-family:{FONT};font-size:12px;line-height:18px;color:{MUTE}">
Sent by Tap Tap. This email holds no card or account details.
</td></tr>
</table>
</td></tr></table>
</body>
</html>"""


def sign_in_code(code: str, expires_minutes: int = 10) -> tuple[str, str, str]:
    subject = "Your Tap Tap sign-in code"
    text = (f"Your Tap Tap sign-in code is {code}. It works for {expires_minutes} minutes.\n\n"
            "Tap Tap staff will never ask you for this code. If you did not ask for it, ignore this email.")
    body = (
        f'<h1 style="margin:0 0 6px;font-family:{FONT};font-size:24px;line-height:32px;color:{INK}">'
        f'Sign in to Tap Tap</h1>'
        f'<p style="margin:0;font-family:{FONT};font-size:15px;line-height:23px;color:{MUTE}">'
        f'Enter this code in the app. It works once and expires in {expires_minutes} minutes.</p>'
        f'{_code_box(code)}'
        f'<p style="margin:0;font-family:{FONT};font-size:13px;line-height:20px;color:{MUTE}">'
        f'Tap Tap staff will never ask you for this code. If you did not ask to sign in, you can ignore this email.</p>'
    )
    return subject, text, _layout("Your Tap Tap sign-in code", subject, body)


def phone_code(phone: str, code: str, expires_minutes: int = 10) -> tuple[str, str, str]:
    subject = "Confirm your phone number on Tap Tap"
    text = (f"Your Tap Tap code to confirm {phone} is {code}. It works for {expires_minutes} minutes.\n\n"
            "Tap Tap staff will never ask you for this code. If you did not ask for it, ignore this email.")
    body = (
        f'<h1 style="margin:0 0 6px;font-family:{FONT};font-size:24px;line-height:32px;color:{INK}">'
        f'Confirm your phone number</h1>'
        f'<p style="margin:0;font-family:{FONT};font-size:15px;line-height:23px;color:{MUTE}">'
        f'Enter this code in the app to confirm <strong style="color:{INK}">{_e(phone)}</strong>. '
        f'It expires in {expires_minutes} minutes.</p>'
        f'{_code_box(code)}'
        f'<p style="margin:0;font-family:{FONT};font-size:13px;line-height:20px;color:{MUTE}">'
        f'Tap Tap staff will never ask you for this code. If you did not ask to confirm a number, ignore this email.</p>'
    )
    return subject, text, _layout("Confirm your phone number on Tap Tap", subject, body)


_METHOD = {"card_tap": "Card tap", "upi_qr": "UPI", "upi_intent": "UPI", "taptap": "Tap Tap code"}


def receipt(*, shop: str, amount_minor: int, currency: str, receipt_no: str, url: str,
            method: str, paid_at: datetime, refunded_minor: int = 0) -> tuple[str, str, str]:
    amount = money(amount_minor, currency)
    subject = f"Receipt from {shop} · {amount}"
    method_label = _METHOD.get(method, method.replace("_", " "))
    when = paid_at.strftime("%d %b %Y, %H:%M UTC")
    rows = [("Receipt no.", receipt_no), ("Paid by", method_label), ("Date", when)]
    if refunded_minor:
        rows.append(("Refunded", money(refunded_minor, currency)))
    text = (f"Thank you for your payment of {amount} to {shop}.\n\n"
            f"Receipt no. {receipt_no}\nPaid by {method_label}\n{when}\n"
            + (f"Refunded: {money(refunded_minor, currency)}\n" if refunded_minor else "")
            + f"\nView, print or save your receipt: {url}\n\nThis receipt holds no card or account details.")
    body = (
        f'<p style="margin:0 0 4px;font-family:{FONT};font-size:14px;font-weight:700;letter-spacing:.4px;'
        f'text-transform:uppercase;color:{MUTE}">Payment received</p>'
        f'<h1 style="margin:0;font-family:{FONT};font-size:22px;line-height:30px;color:{INK}">{_e(shop)}</h1>'
        f'<p style="margin:18px 0 2px;font-family:{FONT};font-size:42px;line-height:48px;font-weight:800;'
        f'color:{INK};letter-spacing:-1px">{_e(amount)}</p>'
        f'<p style="margin:0 0 18px;font-family:{FONT};font-size:14px;color:{MUTE}">Thank you for your payment.</p>'
        f'{_details(rows)}'
        f'{_button("View or print receipt", url)}'
        f'<p style="margin:22px 0 0;font-family:{FONT};font-size:13px;line-height:20px;color:{MUTE}">'
        f'This receipt holds no card, account or phone details. Keep it for your records.</p>'
    )
    return subject, text, _layout(f"Your receipt from {shop}", subject, body)


_ALERT_TITLES = {
    "captured": "Payment received",
    "declined": "Payment declined",
    "needs_review": "Payment needs a check",
    "refund_succeeded": "Refund completed",
    "refund_failed": "Refund failed",
    "approval": "Payment approval requested",
    "released": "Payment released to your payout account",
    "settlement_failed": "Payout release failed — retrying automatically",
}
_ALERT_LINES = {
    "captured": "The payment was collected successfully.",
    "declined": "The customer's bank said no. No money has moved.",
    "needs_review": "Either money arrived after this bill was closed, or the customer or their bank questioned the payment. Open it in the app before handing over goods or refunding.",
    "refund_succeeded": "The refund below has completed.",
    "refund_failed": "This refund did not go through. Please check it in the app.",
    "approval": "A shop is waiting for you to approve this amount in Tap Tap.",
    "released": "This payment's share was transferred to your payout account. Your bank or UPI settlement follows on Razorpay's cycle.",
    "settlement_failed": "We could not transfer this payment's share to your payout account. Tap Tap retries automatically; no action is needed unless it keeps failing.",
}


def payment_alert(*, shop: str, kind: str, amount_minor: int, currency: str,
                  payment_id: str, detail: str | None = None) -> tuple[str, str, str]:
    """Shop/customer alert email for a payment event (sent by app/alerts.py, alongside push/SMS/WhatsApp)."""
    title = _ALERT_TITLES.get(kind, "Tap Tap payment update")
    amount = money(amount_minor, currency)
    rows = [("Amount", amount), ("Reference", "…" + payment_id[-8:].upper())]
    if detail:
        rows.append(("Detail", detail))
    text = (f"{title}: {amount} at {shop}.\n\n{_ALERT_LINES.get(kind, '')}\n"
            + "".join(f"{k}: {v}\n" for k, v in rows)
            + "\nOpen Tap Tap for details. Security alerts cannot be turned off." if kind == "approval"
            else f"{title}: {amount} at {shop}.\n\n{_ALERT_LINES.get(kind, '')}\n"
            + "".join(f"{k}: {v}\n" for k, v in rows) + "\nManage alerts in the app under Notifications.")
    body = (
        f'<p style="margin:0 0 4px;font-family:{FONT};font-size:14px;font-weight:700;letter-spacing:.4px;'
        f'text-transform:uppercase;color:{MUTE}">Tap Tap alert</p>'
        f'<h1 style="margin:0;font-family:{FONT};font-size:24px;line-height:32px;color:{INK}">{_e(title)}</h1>'
        f'<p style="margin:12px 0;font-family:{FONT};font-size:15px;line-height:23px;color:{MUTE}">{_e(_ALERT_LINES.get(kind, ""))}</p>'
        f'<p style="margin:18px 0;font-family:{FONT};font-size:34px;line-height:40px;font-weight:800;color:{INK}">{_e(amount)}</p>'
        f'{_details(rows)}'
    )
    return f"{title} · {amount}", text, _layout(title, title, body)


def daily_summary(*, shop: str, day, currency: str | None, payments: int, gross_minor: int,
                  refunded_minor: int, net_minor: int, methods: dict[str, dict]) -> tuple[str, str, str]:
    net = money(net_minor, currency)
    subject = f"Your sales for {day:%d %b}: {net}"
    by_method = ", ".join(f"{k.replace('_', ' ')} {v['count']}" for k, v in methods.items()) or "No payments"
    text = (f"Sales for {shop} on {day:%d %b %Y} (UTC day)\n\nPayments: {payments}\n"
            f"Total: {money(gross_minor, currency)}\nRefunded: {money(refunded_minor, currency)}\n"
            f"Net: {net}\nBy method: {by_method}\n\nSent by Tap Tap. Turn this off in Notifications.")
    body = (
        f'<p style="margin:0 0 4px;font-family:{FONT};font-size:14px;font-weight:700;letter-spacing:.4px;'
        f'text-transform:uppercase;color:{MUTE}">Daily summary</p>'
        f'<h1 style="margin:0;font-family:{FONT};font-size:22px;line-height:30px;color:{INK}">{_e(shop)}</h1>'
        f'<p style="margin:2px 0 0;font-family:{FONT};font-size:14px;color:{MUTE}">{day:%d %b %Y} · UTC day</p>'
        f'<p style="margin:18px 0 2px;font-family:{FONT};font-size:42px;line-height:48px;font-weight:800;'
        f'color:{INK};letter-spacing:-1px">{_e(net)}</p>'
        f'<p style="margin:0 0 18px;font-family:{FONT};font-size:14px;color:{MUTE}">Net after refunds</p>'
        f'{_details([("Payments", str(payments)), ("Total taken", money(gross_minor, currency)), ("Refunded", money(refunded_minor, currency))])}'
        f'<p style="margin:18px 0 0;font-family:{FONT};font-size:13px;line-height:20px;color:{MUTE}">'
        f'By method: {_e(by_method)}</p>'
        f'<p style="margin:14px 0 0;font-family:{FONT};font-size:13px;line-height:20px;color:{MUTE}">'
        f'Turn this email off in the app under Notifications.</p>'
    )
    return subject, text, _layout(f"Sales for {shop} on {day:%d %b}", subject, body)
