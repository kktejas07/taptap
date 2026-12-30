"""Face check for sign-up. A short selfie clip goes to a VisionaryX server you host, which measures it and keeps
nothing. Tap Tap keeps only the numbers, in a case a person reviews. No picture is stored here or there.

What it can and cannot tell: asking the person to turn their head left and right stops a still photo held up to the
camera. It does not stop a replayed video or a deepfake, so a person always makes the final decision."""
from __future__ import annotations

import statistics

import httpx

from .config import get_settings
from .errors import ApiError

MIN_FRAMES, MAX_FRAMES = 4, 8
MAX_FRAME_BYTES = 2_000_000
MIN_SPREAD = 0.35   # head turn must swing at least this far across the clip
MIN_TURN = 0.12     # and reach this far to each side of the middle


def enabled() -> bool:
    return bool(get_settings().face_url)


def measure(frames: list[str], reference: str | None, client: httpx.Client | None = None) -> dict:
    s = get_settings()
    if not s.face_url:
        raise ApiError(503, "face_check_unavailable", "The face check is not set up yet")
    body = {"frames": frames, **({"reference": reference} if reference else {})}
    own = client or httpx.Client(timeout=40)
    try:
        r = own.post(s.face_url.rstrip("/") + "/api/v1/ext/verify/face", json=body, headers={"X-API-Key": s.face_key})
    except httpx.HTTPError:
        raise ApiError(502, "face_check_failed", "The face check could not be reached. Try again soon.") from None
    finally:
        if client is None:
            own.close()
    if r.status_code != 200:
        raise ApiError(502, "face_check_failed", "The face check could not be completed. Try again soon.")
    try:
        return r.json()
    except ValueError:  # the address answers, but it is not a VisionaryX server
        raise ApiError(502, "face_check_failed", "The face check could not be completed. Try again soon.") from None


def features(m: dict) -> dict:
    """Numbers only, from VisionaryX's answer. Nothing here identifies a face."""
    fr = m.get("frames") or []
    one = [f for f in fr if f.get("faces") == 1 and f.get("turn") is not None]
    turns = [f["turn"] for f in one]
    ref = m.get("reference")
    match = m.get("match")
    return {
        "frames": len(fr),
        "usable": len(one),
        "multi_face": any((f.get("faces") or 0) > 1 for f in fr),
        "turn_min": round(min(turns), 3) if turns else None,
        "turn_max": round(max(turns), 3) if turns else None,
        "turn_median": round(statistics.median(turns), 3) if turns else None,
        "reference_given": ref is not None,
        "reference_usable": bool(ref and ref.get("usable")),
        "match_best": match["best"] if match else None,
        "match_median": match["median"] if match else None,
    }


def rules(f: dict) -> dict:
    pts, why = 0, []
    if f["usable"] < MIN_FRAMES:
        pts += 3; why.append(f"Only {f['usable']} clear frame(s) with exactly one face. At least {MIN_FRAMES} are needed.")
    if f["multi_face"]:
        pts += 3; why.append("More than one face appeared in the clip.")
    lo, hi = f["turn_min"], f["turn_max"]
    if lo is None or hi - lo < MIN_SPREAD or lo > -MIN_TURN or hi < MIN_TURN:
        pts += 3; why.append("The head did not turn left and right as asked. This can happen with a still photo.")
    if not f["reference_given"]:
        pts += 1; why.append("There was no ID photo to compare the face with.")
    elif not f["reference_usable"]:
        pts += 1; why.append("No face could be read on the ID photo.")
    elif f["match_best"] is None:
        pts += 3; why.append("The selfie face could not be compared with the ID photo.")
    else:
        floor = get_settings().face_match_min
        if f["match_best"] < floor:
            pts += 3; why.append("The face does not look like the one on the ID.")
        elif f["match_best"] < floor + 0.1:
            pts += 1; why.append("The face is only a weak match for the ID photo. Look at it with care.")
    risk = "low" if pts == 0 else ("medium" if pts <= 2 else "high")
    return {"risk": risk, "reasons": why or ["The head turned as asked and the face matches the ID."]}
