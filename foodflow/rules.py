"""Business rules shared by the web app and the data generator."""
from datetime import datetime

FREE_DELIVERY_ABOVE = 499
FEE_SAME_AREA = 25
FEE_OTHER_AREA = 45
GST_RATE = 0.05

STATUS_FLOW = ["PLACED", "CONFIRMED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
FINAL_STATUSES = {"DELIVERED", "CANCELLED"}
PAYMENT_METHODS = ["UPI", "Card", "COD", "Wallet"]


def delivery_fee(subtotal: float, same_area: bool) -> int:
    if subtotal >= FREE_DELIVERY_ABOVE:
        return 0
    return FEE_SAME_AREA if same_area else FEE_OTHER_AREA


def coupon_discount(subtotal: float, pct: int, max_discount: float) -> int:
    """Discount in whole rupees (rounded down) - capped at max_discount."""
    return int(min(subtotal * pct / 100.0, max_discount))


def _minutes(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def is_open(opens_at: str, closes_at: str, when: datetime) -> bool:
    """Handles restaurants that close after midnight (e.g. 12:00 - 01:00)."""
    now = when.hour * 60 + when.minute
    o, c = _minutes(opens_at), _minutes(closes_at)
    if o <= c:
        return o <= now <= c
    return now >= o or now <= c


def next_status(current: str):
    if current in STATUS_FLOW and current != "DELIVERED":
        return STATUS_FLOW[STATUS_FLOW.index(current) + 1]
    return None
