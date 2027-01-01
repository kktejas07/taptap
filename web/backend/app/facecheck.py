"""Face check for sign-up. A short selfie clip goes to a VisionaryX server you host, which measures it and keeps
nothing. Tap Tap keeps only the numbers, in a case a person reviews. No picture is stored here or there.

What it can and cannot tell: asking the person to turn their head left and right stops a still photo held up to the
camera. It does not stop a replayed video or a deepfake, so a person always makes the final decision."""
from __future__ import annotations

import asyncio
import statistics
import threading
from contextlib import contextmanager

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .config import get_settings
from .errors import ApiError

MIN_FRAMES, MAX_FRAMES = 4, 8
MAX_FRAME_BYTES = 2_000_000
MIN_SPREAD = 0.35   # head turn must swing at least this far across the clip
MIN_TURN = 0.12     # and reach this far to each side of the middle


def enabled() -> bool:
    return bool(get_settings().face_url)


# Checks wait for another server, so only a few may run at once and none may run for long.
MAX_AT_ONCE = 4
TOTAL_SECONDS = 40.0           # for the whole call: connecting, sending and the full answer
MAX_ANSWER_BYTES = 100_000     # a real answer is a few hundred bytes
_slots = threading.BoundedSemaphore(MAX_AT_ONCE)

FAILED = "The face check could not be completed. Try again soon."


@contextmanager
def slot():
    """One of the few places for a check in progress. Refuses at once when all are taken, so nobody queues."""
    if not _slots.acquire(blocking=False):
        raise ApiError(503, "face_check_busy", "Too many face checks at the moment. Try again in a minute.", headers={"Retry-After": "60"})
    try:
        yield
    finally:
        _slots.release()


class _Part(BaseModel):
    model_config = ConfigDict(strict=True, allow_inf_nan=False)


class _Frame(_Part):
    faces: int = Field(ge=0, le=10_000)
    turn: float | None = Field(ge=-10_000, le=10_000)
    match: float | None = Field(default=None, ge=-1.01, le=1.01)


class _Reference(_Part):
    usable: bool


class _Answer(_Part):
    frames: list[_Frame]
    reference: _Reference | None = None


def measure(frames: list[str], reference: str | None, transport: httpx.AsyncBaseTransport | None = None) -> dict:
    s = get_settings()
    if not s.face_url:
        raise ApiError(503, "face_check_unavailable", "The face check is not set up yet")
    body = {"frames": frames, **({"reference": reference} if reference else {})}

    async def ask() -> bytes:
        async with httpx.AsyncClient(timeout=TOTAL_SECONDS, transport=transport) as http:
            async with http.stream("POST", s.face_url.rstrip("/") + "/api/v1/ext/verify/face", json=body,
                                   headers={"X-API-Key": s.face_key, "Accept-Encoding": "identity"}) as r:
                if r.status_code != 200:
                    raise ApiError(502, "face_check_failed", FAILED)
                raw = b""
                async for part in r.aiter_raw():
                    raw += part
                    if len(raw) > MAX_ANSWER_BYTES:
                        raise ApiError(502, "face_check_failed", FAILED)
                return raw

    async def in_time() -> bytes:  # httpx only limits each read, so a server that answers byte by byte could hold on for ever
        async with asyncio.timeout(TOTAL_SECONDS):
            return await ask()

    try:
        answer = _Answer.model_validate_json(asyncio.run(in_time()))
    except (httpx.HTTPError, httpx.InvalidURL, TimeoutError):
        raise ApiError(502, "face_check_failed", "The face check could not be reached. Try again soon.") from None
    except ValidationError:  # not a VisionaryX server, or not an answer we know
        raise ApiError(502, "face_check_failed", FAILED) from None
    if len(answer.frames) != len(frames) or (answer.reference is None) != (reference is None):
        raise ApiError(502, "face_check_failed", FAILED)
    return answer.model_dump()


def features(m: dict) -> dict:
    """Numbers only, from VisionaryX's answer. Nothing here identifies a face."""
    fr, ref = m["frames"], m["reference"]
    one = [f for f in fr if f["faces"] == 1 and f["turn"] is not None]
    turns = [f["turn"] for f in one]
    floor = get_settings().face_match_min
    match = [f["match"] for f in fr if f["match"] is not None]
    return {
        "frames": len(fr),
        "with_face": sum(f["faces"] > 0 for f in fr),
        "usable": len(one),
        "multi_face": any(f["faces"] > 1 for f in fr),
        "turn_min": round(min(turns), 3) if turns else None,
        "turn_max": round(max(turns), 3) if turns else None,
        "reference_given": ref is not None,
        "reference_usable": bool(ref and ref["usable"]),
        "match_min": round(min(match), 3) if match else None,
        "match_median": round(statistics.median(match), 3) if match else None,
        "match_best": round(max(match), 3) if match else None,
        "match_frames": sum(x >= floor for x in match),
        "match_needed": floor,
    }


def rules(f: dict) -> dict:
    pts, why = 0, []
    if f["usable"] < MIN_FRAMES:
        pts += 3; why.append(f"Only {f['usable']} clear picture(s) with exactly one face. At least {MIN_FRAMES} are needed.")
    if f["multi_face"]:
        pts += 3; why.append("More than one face appeared in the clip.")
    lo, hi = f["turn_min"], f["turn_max"]
    if lo is None or hi - lo < MIN_SPREAD or lo > -MIN_TURN or hi < MIN_TURN:
        pts += 3; why.append("The head did not turn left and right as asked. This can happen with a still photo.")
    if not f["reference_given"]:
        pts += 1; why.append("There was no ID photo to compare the face with.")
    elif not f["reference_usable"]:
        pts += 1; why.append("No face could be read on the ID photo.")
    elif f["match_median"] is None:
        pts += 3; why.append("The selfie face could not be compared with the ID photo.")
    else:
        # Every picture counts. One good match proves little: it could be the ID itself held up to the camera.
        floor = f["match_needed"]
        if f["match_median"] < floor:
            pts += 3; why.append(f"The face does not look like the one on the ID: only {f['match_frames']} of {f['frames']} pictures match it.")
        else:
            if f["match_frames"] < f["with_face"]:
                pts += 1; why.append(f"Only {f['match_frames']} of {f['frames']} pictures match the ID photo. Another face may be in the rest.")
            if f["match_median"] < floor + 0.1:
                pts += 1; why.append("The face is only a weak match for the ID photo. Look at it with care.")
    risk = "low" if pts == 0 else ("medium" if pts <= 2 else "high")
    return {"risk": risk, "reasons": why or ["The head turned as asked and the face matches the ID."]}
