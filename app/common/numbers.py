"""Decimal inputs stay exact until presentation."""
import re
from decimal import Decimal, ROUND_HALF_UP

SYMBOLS = {"$": "USD", "€": "EUR", "£": "GBP"}
MONEY = re.compile(r"([$€£]?)(-?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{1,2})?)(?:\s+([A-Z]{3}))?")


def small_decimal(raw):
    """Unsigned DECIMAL(5,2) syntax shared by discounts and FX rates."""
    token = raw.strip()
    return Decimal(token) if re.fullmatch(r"\d{1,3}(?:\.\d{1,2})?", token) else None


def bounded_integer(raw, low, high):
    token = raw.strip()
    if not re.fullmatch(r"\d{1,10}", token):
        return None
    number = int(token)
    return number if low <= number <= high else None


def local_amount(raw, currency):
    match = MONEY.fullmatch(raw.strip().upper())
    if not match:
        return None
    symbol, number, suffix = match.groups()
    if (symbol and SYMBOLS[symbol] != currency) or (suffix and suffix != currency):
        return None
    value = Decimal(number.replace(",", ""))
    return value if abs(value) < 10**16 else None


def display(value):
    if value is None:
        return "unknown"
    if isinstance(value, (Decimal, float)):
        rounded = Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        return f"{rounded:,}"
    return str(value)
