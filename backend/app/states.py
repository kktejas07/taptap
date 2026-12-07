"""Payment state machine. States only move forward; only verified provider events move a
payment to captured or later."""

CREATED = "created"
REQUIRES_ACTION = "requires_action"  # waiting for the tap or the QR scan
AUTHORIZED = "authorized"
CAPTURED = "captured"
DECLINED = "declined"
CANCELLED = "cancelled"
PARTIALLY_REFUNDED = "partially_refunded"
REFUNDED = "refunded"

TRANSITIONS: dict[str, set[str]] = {
    CREATED: {REQUIRES_ACTION, AUTHORIZED, CAPTURED, DECLINED, CANCELLED},
    REQUIRES_ACTION: {AUTHORIZED, CAPTURED, DECLINED, CANCELLED},
    AUTHORIZED: {CAPTURED, DECLINED, CANCELLED},
    CAPTURED: {PARTIALLY_REFUNDED, REFUNDED},
    PARTIALLY_REFUNDED: {PARTIALLY_REFUNDED, REFUNDED},
    DECLINED: set(),
    CANCELLED: set(),
    REFUNDED: set(),
}

# A capture arriving in one of these states means money moved after we gave up on the payment.
DEAD_STATES = {DECLINED, CANCELLED}


def can_transition(current: str, new: str) -> bool:
    return new in TRANSITIONS.get(current, set())
