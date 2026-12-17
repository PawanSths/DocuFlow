from datetime import date
from decimal import Decimal

import pytest

from app.extraction.normalize import normalize_amount, normalize_currency, normalize_date, to_text


@pytest.mark.parametrize("raw,expected", [
    ("1,234.50", "1234.50"), ("1.234,50", "1234.50"), ("$1,234.50", "1234.50"), ("EUR 1.234,50", "1234.50"),
    ("1 234,50", "1234.50"), ("1'234.50", "1234.50"), ("12,5", "12.5"), ("1.234.567", "1234567"),
    ("(12.00)", "-12.00"), ("-5", "-5"), ("18%", "18"), (1234.5, "1234.5"), (3, "3"), ("0", "0"),
])
def test_amounts(raw, expected):
    assert normalize_amount(raw) == Decimal(expected)


@pytest.mark.parametrize("raw", ["abc", "", None, "1.2.3", "12-34-56", True, "N/A"])
def test_invalid_amounts_are_none(raw):
    assert normalize_amount(raw) is None


@pytest.mark.parametrize("raw,expected", [
    ("2026-03-12", date(2026, 3, 12)), ("12/03/2026", date(2026, 3, 12)), ("12 March 2026", date(2026, 3, 12)),
    ("March 12, 2026", date(2026, 3, 12)), ("12.03.2026", date(2026, 3, 12)), ("12-Mar-2026", date(2026, 3, 12)),
])
def test_dates(raw, expected):
    assert normalize_date(raw) == expected


def test_ambiguous_date_follows_setting():
    assert normalize_date("03/04/2026", dayfirst=True) == date(2026, 4, 3)
    assert normalize_date("03/04/2026", dayfirst=False) == date(2026, 3, 4)


@pytest.mark.parametrize("raw", ["31/02/2026", "not a date", "", None, "2026-13-01"])
def test_invalid_dates_are_none(raw):
    assert normalize_date(raw) is None


def test_currency_and_text_form():
    assert normalize_currency("€") == "EUR" and normalize_currency("Total usd") == "USD"
    assert normalize_currency("dollars") is None
    assert to_text(Decimal("1234.5000")) == "1234.5" and to_text(Decimal("100")) == "100"
    assert to_text(date(2026, 1, 2)) == "2026-01-02" and to_text(None) is None
