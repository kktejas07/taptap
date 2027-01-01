"""Tap: the audit agent. It reads a shop's facts, applies fixed rules (and, if switched on, asks Claude for a second
opinion), writes down what it found, and waits. It never changes a shop by itself: a person approves or rejects in the
admin dashboard, and only then does anything happen.

What goes to Claude: computed features only (scores, counts, ratios). No names, emails, phone numbers, UPI IDs or
account numbers leave the server. Claude may add reasons and raise risk one level; it can never lower it.
"""
from __future__ import annotations

import difflib
import hashlib
import json
import re
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .config import get_settings
from .errors import ApiError
from . import facecheck, kyc
from . import settlement
from .models import AgentCase, Feedback, Merchant, Payment, User, as_utc, utcnow

PAID = ("captured", "partially_refunded", "refunded")
LEVELS = ["low", "medium", "high"]
RECOMMEND = {"low": "approve", "medium": "escalate", "high": "reject"}
COMPANY_TYPES = {"Mall or large store"}


def _norm(name: str | None) -> str:
    return re.sub(r"[^a-z ]", "", (name or "").lower()).strip()


def payout_fingerprint(m: Merchant) -> str:
    raw = f"{m.bank_holder}|{m.bank_upi}|{m.bank_last4}|{m.bank_code}"
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def gather(db: Session, m: Merchant) -> dict:
    """Facts about one shop. Private details stay here; only `features` is ever sent anywhere else."""
    owner = db.scalar(select(User).where(User.tenant_id == m.tenant_id, User.deleted_at.is_(None)).order_by(User.created_at))
    since = utcnow() - timedelta(days=30)
    rows = db.execute(select(Payment.state, func.count(), func.coalesce(func.sum(Payment.amount_minor), 0),
                             func.coalesce(func.sum(Payment.refunded_minor), 0))
                      .where(Payment.merchant_id == m.id, Payment.created_at >= since).group_by(Payment.state)).all()
    total = sum(r[1] for r in rows)
    paid = [r for r in rows if r[0] in PAID]
    declined = sum(r[1] for r in rows if r[0] == "declined")
    paid_n = sum(r[1] for r in paid)
    review = db.scalar(select(func.count()).select_from(Payment).where(Payment.merchant_id == m.id, Payment.needs_review.is_(True))) or 0
    rating_n = db.scalar(select(func.count()).select_from(Feedback).where(Feedback.merchant_id == m.id)) or 0
    rating = db.scalar(select(func.avg(Feedback.rating)).where(Feedback.merchant_id == m.id))
    ratio = None
    if owner and owner.name and m.bank_holder:
        ratio = round(difflib.SequenceMatcher(None, _norm(owner.name), _norm(m.bank_holder)).ratio(), 2)
    return {"features": {
        "account_age_days": (utcnow() - as_utc(m.created_at)).days, "country": m.country, "business_type": m.business_type,
        "company": (m.business_type in COMPANY_TYPES), "owner_phone_verified": bool(owner and owner.phone_verified_at),
        "owner_name_on_file": bool(owner and owner.name),
        "payout": "upi" if m.bank_upi else ("bank" if m.bank_last4 else None), "payout_status": m.bank_status,
        "holder_name_match": ratio, "payments_30d": total, "paid_30d": paid_n,
        "gross_30d_minor": sum(r[2] for r in paid), "refunded_30d_minor": sum(r[3] for r in paid),
        "declined_ratio": round(declined / total, 2) if total else 0, "needs_review": review,
        "ratings": rating_n, "avg_rating": round(float(rating), 1) if rating else None}}


def rules(kind: str, f: dict) -> dict:
    pts, why = 0, []
    if kind == "payout_verify":
        if not f["owner_phone_verified"]:
            pts += 1; why.append("Owner's phone number is not confirmed.")
        r = f["holder_name_match"]
        if r is None:
            pts += 1; why.append("Owner's name is not on file, so the account holder's name cannot be compared.")
        elif r < 0.5:
            if f["company"]:
                pts += 1; why.append("Account holder differs from the owner's name. This is a business: check the company name against its registration.")
            else:
                pts += 3; why.append("Account holder's name is very different from the owner's name.")
        elif r < 0.75:
            pts += 1; why.append("Account holder's name only partly matches the owner's name.")
        if f["payout"] is None:
            pts += 3; why.append("No payout details on file.")
    else:  # shop_audit
        if f["payments_30d"] >= 10 and f["declined_ratio"] > 0.5:
            pts += 2; why.append(f"{int(f['declined_ratio'] * 100)}% of payments in 30 days were declined.")
        gross = f["gross_30d_minor"]
        if f["paid_30d"] >= 5 and gross and f["refunded_30d_minor"] / gross > 0.3:
            pts += 2; why.append("More than 30% of sales in 30 days were refunded.")
        if f["needs_review"] >= 3:
            pts += 2; why.append(f"{f['needs_review']} payments are waiting for a check.")
        if gross >= 5_000_000 and f["payout_status"] != "verified":
            pts += 3; why.append("High sales volume but the payout details are not verified.")
        if f["account_age_days"] < 3 and gross >= 1_000_000:
            pts += 2; why.append("Very new account already taking large payments.")
        if f["ratings"] >= 5 and f["avg_rating"] is not None and f["avg_rating"] < 2.5:
            pts += 1; why.append("Customers rate this shop poorly.")
    risk = "low" if pts == 0 else ("medium" if pts <= 2 else "high")
    if not why:
        why.append("Nothing unusual found.")
    return {"risk": risk, "reasons": why}


def claude_opinion(kind: str, features: dict, client: httpx.Client | None = None) -> dict | None:
    """Optional second opinion. Returns {"raise_risk": bool, "reasons": [..]} or None (off, unreachable, or unreadable)."""
    s = get_settings()
    openai = s.tap_llm_provider == "openai"
    if not s.tap_llm_enabled or not (openai or s.anthropic_api_key):
        return None
    prompt = ("You audit a payments platform's merchants. Given these computed features (no personal data), say whether anything "
              "looks risky that simple rules would miss. Reply with JSON only: "
              '{"raise_risk": true|false, "reasons": ["short plain sentence", ...]} with at most 3 reasons.\n'
              f"Task: {kind}\nFeatures: {json.dumps(features)}")
    try:
        http = client or httpx.Client(timeout=60)
        if openai:  # open model behind an OpenAI-compatible server
            hdr = {"content-type": "application/json", **({"authorization": f"Bearer {s.tap_llm_api_key}"} if s.tap_llm_api_key else {})}
            r = http.post(s.tap_llm_url.rstrip("/") + "/chat/completions", headers=hdr,
                          json={"model": s.tap_model, "max_tokens": 400, "temperature": 0, "messages": [{"role": "user", "content": prompt}]})
            text = r.json()["choices"][0]["message"]["content"]
        else:
            r = http.post(
                "https://api.anthropic.com/v1/messages",
                headers={"x-api-key": s.anthropic_api_key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
                json={"model": s.tap_model, "max_tokens": 400, "messages": [{"role": "user", "content": prompt}]})
            text = r.json()["content"][0]["text"]
        data = json.loads(text[text.index("{"): text.rindex("}") + 1])
        reasons = [str(x)[:200] for x in (data.get("reasons") or [])][:3]
        return {"raise_risk": bool(data.get("raise_risk")), "reasons": reasons, "who": "Claude" if not openai else "Open model"}
    except Exception:
        return None


def _assess(kind: str, features: dict) -> dict:
    out = rules(kind, features)
    op = claude_opinion(kind, features)
    decider = "rules"
    if op:
        decider = "rules+model"
        out["reasons"] += [f"{op['who']}: {x}" for x in op["reasons"]]
        if op["raise_risk"] and out["risk"] != "high":
            out["risk"] = LEVELS[LEVELS.index(out["risk"]) + 1]  # raise only, never lower
    return {**out, "recommendation": RECOMMEND[out["risk"]], "decider": decider}


def _open_case(db: Session, m: Merchant, kind: str, extra: dict | None = None) -> AgentCase | None:
    if db.scalar(select(AgentCase).where(AgentCase.merchant_id == m.id, AgentCase.kind == kind, AgentCase.status == "pending_human")):
        return None
    ev = gather(db, m)
    a = _assess(kind, ev["features"])
    case = AgentCase(kind=kind, merchant_id=m.id, risk=a["risk"], recommendation=a["recommendation"], decider=a["decider"],
                     reasons=a["reasons"], evidence={**ev, **(extra or {})},
                     history=[{"at": utcnow().isoformat(), "who": "tap", "what": f"Opened with recommendation: {a['recommendation']}"}])
    db.add(case)
    db.commit()
    return case


def open_document_case(db: Session, m: Merchant | None, feats: dict, consented_at: datetime, user: User | None = None) -> AgentCase:
    """A new document replaces any earlier unreviewed one. Only checked results are stored, never the image.
    The subject is a shop (`m`) or, for a customer's own ID check, a user."""
    who = AgentCase.merchant_id == m.id if m else AgentCase.user_id == user.id
    for old in db.scalars(select(AgentCase).where(who, AgentCase.kind == "document_check", AgentCase.status == "pending_human")):
        old.status = "superseded"
        old.history = (old.history or []) + [{"at": utcnow().isoformat(), "who": "tap", "what": "Withdrawn: a newer document was sent"}]
    a = kyc.rules(feats)
    rec = RECOMMEND[a["risk"]]
    case = AgentCase(kind="document_check", merchant_id=m.id if m else None, user_id=None if m else user.id, risk=a["risk"], recommendation=rec, decider="rules",
                     reasons=a["reasons"], evidence=feats,
                     history=[{"at": consented_at.isoformat(), "who": "owner", "what": "Agreed to the document check"},
                              {"at": utcnow().isoformat(), "who": "tap", "what": f"Opened with recommendation: {rec}"}])
    db.add(case)
    db.commit()
    return case


def open_face_case(db: Session, user: User, feats: dict, consented_at: datetime) -> AgentCase:
    """A new face check replaces any earlier unreviewed one. Only the measurements are stored, never a picture."""
    db.refresh(user, with_for_update=True)  # one at a time per person, so two sent together cannot both stay open
    if user.deleted_at:  # the account was deleted while the pictures were being measured
        raise ApiError(403, "forbidden", "This account has been deleted")
    for old in db.scalars(select(AgentCase).where(AgentCase.user_id == user.id, AgentCase.kind == "face_check", AgentCase.status == "pending_human")):
        old.status = "superseded"
        old.history = (old.history or []) + [{"at": utcnow().isoformat(), "who": "tap", "what": "Withdrawn: a newer face check was sent"}]
    a = facecheck.rules(feats)
    rec = RECOMMEND[a["risk"]]
    case = AgentCase(kind="face_check", merchant_id=None, user_id=user.id, risk=a["risk"], recommendation=rec, decider="rules",
                     reasons=a["reasons"], evidence=feats,
                     history=[{"at": consented_at.isoformat(), "who": "owner", "what": "Agreed to the face check"},
                              {"at": utcnow().isoformat(), "who": "tap", "what": f"Opened with recommendation: {rec}"}])
    db.add(case)
    db.commit()
    return case


def on_payout_submitted(db: Session, m: Merchant) -> AgentCase | None:
    """New payout details: any open review of the old details is withdrawn, and the new details get a fresh one."""
    fp = payout_fingerprint(m)
    for old in db.scalars(select(AgentCase).where(AgentCase.merchant_id == m.id, AgentCase.kind == "payout_verify", AgentCase.status == "pending_human")):
        if (old.evidence or {}).get("fingerprint") != fp:
            old.status = "superseded"
            old.history = (old.history or []) + [{"at": utcnow().isoformat(), "who": "tap", "what": "Withdrawn: the payout details changed"}]
    db.commit()
    return _open_case(db, m, "payout_verify", {"fingerprint": fp})


def run_audit(db: Session) -> dict:
    """Look at every live shop once. Returns how many new cases were opened. Nothing is changed on any shop."""
    settlement.retry_pending(db)  # also tries again any payout transfer that failed earlier
    opened = 0
    week = utcnow() - timedelta(days=7)
    for m in db.scalars(select(Merchant).where(Merchant.status.is_distinct_from("closed"))).all():
        if m.bank_status == "submitted":
            last = db.scalar(select(AgentCase).where(AgentCase.merchant_id == m.id, AgentCase.kind == "payout_verify")
                             .order_by(AgentCase.created_at.desc()).limit(1))
            if not last or (last.evidence or {}).get("fingerprint") != payout_fingerprint(m):
                opened += bool(on_payout_submitted(db, m))
        recent = db.scalar(select(AgentCase).where(AgentCase.merchant_id == m.id, AgentCase.kind == "shop_audit", AgentCase.created_at > week))
        if recent:
            continue
        if rules("shop_audit", gather(db, m)["features"])["risk"] != "low":
            opened += bool(_open_case(db, m, "shop_audit"))
    return {"opened": opened}


def case_dict(c: AgentCase, shop_name: str | None = None) -> dict:
    # A face case is nothing but measurements, and the person deciding needs to see them.
    features = (c.evidence or {}) if c.kind == "face_check" else (c.evidence or {}).get("features", {})
    return {"id": c.id, "kind": c.kind, "merchant_id": c.merchant_id, "user_id": c.user_id, "shop": shop_name, "status": c.status, "risk": c.risk,
            "recommendation": c.recommendation, "decider": c.decider, "reasons": c.reasons or [],
            "features": features, "history": c.history or [], "note": c.note,
            "decided_by": c.decided_by, "created_at": c.created_at.isoformat()}


def _decide_customer(db: Session, case: AgentCase, admin: User, decision: str, note: str | None) -> AgentCase:
    """A person's decision on a customer's ID check. Nothing else about the customer changes."""
    u = db.get(User, case.user_id)
    if not u or u.deleted_at:
        raise ApiError(404, "not_found", "Customer not found")
    if u.id == admin.id or u.tenant_id == admin.tenant_id:
        raise ApiError(403, "conflict_of_interest", "You cannot decide a case about your own account")
    note = (note or "").strip()
    if (decision == "approve") != (case.recommendation == "approve") and len(note) < 3:
        raise ApiError(422, "note_required", "Add a short reason when you go against Tap's recommendation")
    if case.kind == "face_check":
        u.face_review = "reviewed" if decision == "approve" else "rejected"
    else:
        u.id_review = "reviewed" if decision == "approve" else "rejected"
        u.kyc_doc, u.kyc_last4 = (case.evidence or {}).get("doc_type"), (case.evidence or {}).get("number_last4")
    case.status = "approved" if decision == "approve" else "rejected"
    case.decided_by, case.decided_at, case.note = admin.email, utcnow(), note or None
    case.history = (case.history or []) + [{"at": utcnow().isoformat(), "who": admin.email, "what": f"{case.status}" + (f": {note}" if note else "")}]
    db.commit()
    return case


def decide(db: Session, case: AgentCase, admin: User, decision: str, note: str | None) -> AgentCase:
    """A person's decision. This is the only place a case changes a shop."""
    if case.status != "pending_human":
        raise ApiError(409, "already_decided", "This case has already been decided")
    if case.user_id:
        return _decide_customer(db, case, admin, decision, note)
    m = db.get(Merchant, case.merchant_id)
    if not m or m.status == "closed":
        raise ApiError(404, "not_found", "Shop not found")
    if m.tenant_id == admin.tenant_id:
        raise ApiError(403, "conflict_of_interest", "You cannot decide a case about your own shop")
    if case.kind == "payout_verify" and (case.evidence or {}).get("fingerprint") != payout_fingerprint(m):
        raise ApiError(409, "payout_changed", "The payout details changed after this review. Run the audit again.")
    note = (note or "").strip()
    agrees = (decision == "approve") == (case.recommendation == "approve")
    if not agrees and len(note) < 3:
        raise ApiError(422, "note_required", "Add a short reason when you go against Tap's recommendation")
    if case.kind == "payout_verify":
        m.bank_status = "verified" if decision == "approve" else "rejected"
    elif case.kind == "document_check":
        m.id_review = "reviewed" if decision == "approve" else "rejected"
        m.kyc_doc, m.kyc_last4 = (case.evidence or {}).get("doc_type"), (case.evidence or {}).get("number_last4")
    elif decision == "reject":
        m.status = "suspended"
    case.status = "approved" if decision == "approve" else "rejected"
    case.decided_by, case.decided_at, case.note = admin.email, utcnow(), note or None
    case.history = (case.history or []) + [{"at": utcnow().isoformat(), "who": admin.email, "what": f"{case.status}" + (f": {note}" if note else "")}]
    db.commit()
    return case
