"""Validation rules as pure functions. They flag problems and never change a value.
A rule is skipped when any of its inputs is missing (null), so no tax format is assumed."""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

ERROR, WARNING = "ERROR", "WARNING"
REVIEW_RULES = {"UNSUPPORTED_VALUE", "LOW_OCR_CONFIDENCE"}  # need a human look -> NEEDS_REVIEW


@dataclass
class FieldState:
    """The current state of one field: latest value plus where it came from."""
    path: str
    raw: str | None
    value: str | None  # normalized text form
    value_type: str
    source: str  # model_extraction | rule_based | human
    verified: bool = False
    match_type: str | None = None
    confidence: float | None = None


def issue(path: str | None, code: str, severity: str, message: str, expected=None, actual=None) -> dict:
    return dict(field_path=path, rule_code=code, severity=severity, message=message,
                expected_value=None if expected is None else _fmt(expected),
                actual_value=None if actual is None else _fmt(actual))


def _fmt(v) -> str:
    if isinstance(v, Decimal):
        return format(v.quantize(Decimal("0.01")) if v == v.quantize(Decimal("0.0001")) else v, "f")
    return str(v)


def _close(a: Decimal, b: Decimal, tol: Decimal) -> bool:
    return abs(a - b) <= tol


def _item_position(path: str) -> int | None:
    if not path.startswith("line_items["):
        return None
    return int(path[len("line_items["):path.index("]")])


def field_issues(states: list[FieldState], live_positions: set[int], verified_items: set[int],
                 low_confidence: float) -> list[dict]:
    """Unreadable values, values with no supporting text, and low OCR confidence."""
    issues, flagged_items = [], set()
    for s in states:
        pos = _item_position(s.path)
        if pos is not None and pos not in live_positions:
            continue  # line item deleted by the reviewer
        if s.source == "human":
            continue
        has_raw = s.raw not in (None, "")
        if has_raw and s.value is None and s.value_type in ("date", "decimal"):
            kind = "date" if s.value_type == "date" else "number"
            issues.append(issue(s.path, f"INVALID_{kind.upper()}", ERROR, f"Could not read '{s.raw}' as a {kind}",
                                actual=s.raw))
        if s.verified or (pos is not None and pos in verified_items):
            continue
        if has_raw and s.match_type == "not_found":
            if pos is not None:
                if pos not in flagged_items:
                    flagged_items.add(pos)
                    issues.append(issue(f"line_items[{pos}]", "UNSUPPORTED_VALUE", WARNING,
                                        "Line item text was not found in the document"))
            else:
                issues.append(issue(s.path, "UNSUPPORTED_VALUE", WARNING,
                                    "Value is not supported by any text found in the document", actual=s.value or s.raw))
        if s.value is not None and s.confidence is not None and s.confidence < low_confidence:
            issues.append(issue(s.path, "LOW_OCR_CONFIDENCE", WARNING,
                                f"OCR confidence {s.confidence:.2f} is below {low_confidence:.2f}"))
    return issues


def date_issues(invoice_date: date | None, due_date: date | None) -> list[dict]:
    if invoice_date and due_date and due_date < invoice_date:
        return [issue("due_date", "DUE_BEFORE_INVOICE_DATE", ERROR, "Due date is before the invoice date",
                      expected=f">= {invoice_date.isoformat()}", actual=due_date.isoformat())]
    return []


def line_item_issues(items: list[dict], tol: Decimal) -> list[dict]:
    """items: dicts with position, quantity, unit_price, tax_amount, line_total (Decimal or None)."""
    issues = []
    for it in items:
        p, qty, price, tax, total = it["position"], it["quantity"], it["unit_price"], it["tax_amount"], it["line_total"]
        if qty is not None and qty < 0:
            issues.append(issue(f"line_items[{p}].quantity", "NEGATIVE_QUANTITY", ERROR, "Quantity is negative", actual=qty))
        if price is not None and price < 0:
            issues.append(issue(f"line_items[{p}].unit_price", "NEGATIVE_UNIT_PRICE", ERROR, "Unit price is negative",
                                actual=price))
        if qty is not None and price is not None and total is not None:
            net = qty * price
            ok = _close(net, total, tol) or (tax is not None and _close(net + tax, total, tol))
            if not ok:
                issues.append(issue(f"line_items[{p}].line_total", "LINE_TOTAL_MISMATCH", ERROR,
                                    "Line total does not equal quantity × unit price", expected=net, actual=total))
    return issues


def amount_issues(v: dict, items: list[dict], tol: Decimal) -> list[dict]:
    """v: invoice amounts (subtotal, discount, tax_rate, tax_amount, other_charges, total_amount) as Decimal/None."""
    issues = []
    subtotal, discount, rate = v.get("subtotal"), v.get("discount"), v.get("tax_rate")
    tax, other, total = v.get("tax_amount"), v.get("other_charges"), v.get("total_amount")
    totals = [it["line_total"] for it in items]
    if subtotal is not None and items and all(t is not None for t in totals):
        line_sum = sum(totals, Decimal(0))
        item_taxes = [it["tax_amount"] for it in items]
        net_sum = line_sum - sum(item_taxes, Decimal(0)) if all(t is not None for t in item_taxes) else None
        if not (_close(subtotal, line_sum, tol) or (net_sum is not None and _close(subtotal, net_sum, tol))):
            issues.append(issue("subtotal", "SUBTOTAL_MISMATCH", ERROR, "Subtotal does not equal the sum of line totals",
                                expected=line_sum, actual=subtotal))
    if subtotal is not None and rate is not None and tax is not None:
        bases = [subtotal] + ([subtotal - discount] if discount is not None else [])
        expected = [b * rate / Decimal(100) for b in bases]
        if not any(_close(e, tax, tol) for e in expected):
            issues.append(issue("tax_amount", "TAX_MISMATCH", ERROR, "Tax amount does not equal subtotal × tax rate",
                                expected=expected[-1], actual=tax))
    if subtotal is not None and total is not None:
        zero = Decimal(0)
        without_tax = subtotal - (discount or zero) + (other or zero)
        expected = without_tax + (tax or zero)
        # Tax-inclusive prices are also accepted: the subtotal may already contain the tax.
        if not (_close(expected, total, tol) or (tax is not None and _close(without_tax, total, tol))):
            issues.append(issue("total_amount", "TOTAL_MISMATCH", ERROR,
                                "Total does not equal subtotal − discount + tax + other charges",
                                expected=expected, actual=total))
    return issues


def overall_status(issues: list[dict]) -> str:
    if any(i["severity"] == ERROR for i in issues):
        return "INVALID"
    if any(i["rule_code"] in REVIEW_RULES for i in issues):
        return "NEEDS_REVIEW"
    if issues:
        return "WARNING"
    return "VALID"
