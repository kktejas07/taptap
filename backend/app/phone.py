"""Phone number format check (E.164). Codes for the phone step go to the owner's email, not by SMS."""
import re

PHONE_RE = re.compile(r"^\+[1-9]\d{7,14}$")


def is_phone(value: str) -> bool:
    return bool(PHONE_RE.match(value))
