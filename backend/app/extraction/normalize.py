"""Turn raw strings like "1.234,50 EUR" or "12 March 2026" into Decimal / date. Never guesses:
anything that cannot be read cleanly returns None, and the caller keeps the raw text."""
import re
from datetime import date
from decimal import Decimal, InvalidOperation

from dateutil import parser as date_parser

CURRENCY_SYMBOLS = {"$": "USD", "€": "EUR", "£": "GBP", "₹": "INR", "¥": "JPY"}
_CURRENCY_CODE = re.compile(r"\b[A-Z]{3}\b")
_ISO_DATE = re.compile(r"^\s*(\d{4})-(\d{1,2})-(\d{1,2})\s*$")


def normalize_text(value) -> str | None:
    if value is None:
        return None
    text = " ".join(str(value).split())
    return text or None


def normalize_amount(value) -> Decimal | None:
    """Accepts numbers or strings in either 1,234.50 or 1.234,50 style; strips currency and %."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float, Decimal)):
        return Decimal(str(value))
    text = str(value).strip()
    if not text:
        return None
    text = re.sub(r"[A-Za-z$€£₹¥%\s'’+]", "", text)
    negative = text.startswith("(") and text.endswith(")") or text.startswith("-") or text.endswith("-")
    text = text.strip("()-")
    if not text or not re.fullmatch(r"[\d.,]+", text) or not re.search(r"\d", text):
        return None
    if "," in text and "." in text:
        decimal_sep = "," if text.rfind(",") > text.rfind(".") else "."
        thousands = "." if decimal_sep == "," else ","
        text = text.replace(thousands, "").replace(decimal_sep, ".")
    elif "," in text:
        text = text.replace(",", "") if re.fullmatch(r"\d{1,3}(,\d{3})+", text) else text.replace(",", ".")
    elif text.count(".") > 1:
        if not re.fullmatch(r"\d{1,3}(\.\d{3})+", text):
            return None
        text = text.replace(".", "")
    try:
        amount = Decimal(text)
    except InvalidOperation:
        return None
    return -amount if negative else amount


def normalize_date(value, dayfirst: bool = True) -> date | None:
    """ISO dates are read as year-month-day; other numeric dates use `dayfirst` when ambiguous."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    iso = _ISO_DATE.match(text)
    try:
        if iso:
            return date(int(iso[1]), int(iso[2]), int(iso[3]))
        return date_parser.parse(text, dayfirst=dayfirst, fuzzy=False).date()
    except (ValueError, OverflowError, date_parser.ParserError):
        return None


def normalize_currency(value) -> str | None:
    text = normalize_text(value)
    if not text:
        return None
    for symbol, code in CURRENCY_SYMBOLS.items():
        if symbol in text:
            return code
    match = _CURRENCY_CODE.search(text.upper())
    return match.group(0) if match else None


def to_text(value) -> str | None:
    """How a normalized value is stored as text in extracted_fields / correction_history."""
    if value is None:
        return None
    if isinstance(value, Decimal):
        return format(value.normalize(), "f")
    if isinstance(value, date):
        return value.isoformat()
    return str(value)
