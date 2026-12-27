"""Money and quantity helpers for the Oga Said core.

All money is handled as integer kobo (1 naira = 100 kobo); no floats are used
for money arithmetic.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import re

_NAIRA_RE = re.compile(r"^(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{1,2})?$")
_QTY_RE = re.compile(r"^(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?$")


class MoneyError(ValueError):
    """Raised when a naira amount or a quantity cannot be parsed."""


def parse_naira_to_kobo(value) -> int:
    """Parse a naira amount ("2,500.50") into integer kobo (250050)."""
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        raise MoneyError("naira amount must be text")
    text = str(value).strip()
    if not _NAIRA_RE.match(text):
        raise MoneyError("invalid naira amount: %r" % (str(value),))
    text = text.replace(",", "")
    if "." in text:
        whole, frac = text.split(".", 1)
    else:
        whole, frac = text, ""
    return int(whole) * 100 + int((frac + "00")[:2])


def format_kobo(kobo) -> str:
    """Format integer kobo as 'NGN 1,234.56'."""
    if isinstance(kobo, bool) or not isinstance(kobo, int):
        raise MoneyError("kobo amount must be an integer")
    sign = "-" if kobo < 0 else ""
    whole, frac = divmod(abs(kobo), 100)
    return "%sNGN %s.%02d" % (sign, format(whole, ","), frac)


def parse_qty(value) -> Decimal:
    """Parse a positive quantity ("40", "12.5", "1,200") into a Decimal."""
    if value is None or isinstance(value, bool):
        raise MoneyError("quantity is missing")
    if isinstance(value, int):
        text = str(value)
    elif isinstance(value, Decimal):
        text = format(value, "f")
    elif isinstance(value, float):
        text = repr(value)
    elif isinstance(value, str):
        text = value.strip()
    else:
        raise MoneyError("invalid quantity: %r" % (value,))
    if not _QTY_RE.match(text):
        raise MoneyError("invalid quantity: %r" % (str(value),))
    try:
        number = Decimal(text.replace(",", ""))
    except InvalidOperation:
        raise MoneyError("invalid quantity: %r" % (str(value),)) from None
    if number <= 0:
        raise MoneyError("quantity must be greater than zero: %r" % (str(value),))
    return number


def qty_text(value) -> str:
    """Plain decimal text without exponent or trailing zeros ('40', '12.5')."""
    text = format(Decimal(value), "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text or "0"


def qty_times_rate_kobo(qty, rate_kobo) -> int:
    """qty * rate_kobo rounded half-up to integer kobo. rate_kobo must be int."""
    if isinstance(rate_kobo, bool) or not isinstance(rate_kobo, int):
        raise MoneyError("rate_kobo must be an integer")
    if rate_kobo < 0:
        raise MoneyError("rate_kobo must not be negative")
    amount = Decimal(qty) * Decimal(rate_kobo)
    return int(amount.to_integral_value(rounding=ROUND_HALF_UP))
