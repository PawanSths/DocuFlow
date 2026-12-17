from datetime import date
from decimal import Decimal as D

from app.validation.rules import (FieldState, amount_issues, date_issues, field_issues, line_item_issues,
                                  overall_status)

TOL = D("0.01")


def item(pos, qty=None, price=None, tax=None, total=None):
    return dict(position=pos, quantity=qty, unit_price=price, tax_amount=tax, line_total=total)


def codes(issues):
    return {(i["field_path"], i["rule_code"]) for i in issues}


def test_line_totals_and_negative_values():
    issues = line_item_issues([item(0, D(2), D("10.00"), None, D("20.00")),
                               item(1, D(3), D("5.00"), None, D("16.00")),
                               item(2, D(-1), D("-4"), None, None)], TOL)
    assert codes(issues) == {("line_items[1].line_total", "LINE_TOTAL_MISMATCH"),
                             ("line_items[2].quantity", "NEGATIVE_QUANTITY"),
                             ("line_items[2].unit_price", "NEGATIVE_UNIT_PRICE")}
    mismatch = next(i for i in issues if i["rule_code"] == "LINE_TOTAL_MISMATCH")
    assert mismatch["expected_value"] == "15.00" and mismatch["actual_value"] == "16.00"


def test_line_total_may_include_line_tax():
    assert line_item_issues([item(0, D(1), D(100), D(18), D(118))], TOL) == []


def test_tolerance_allows_rounding():
    assert line_item_issues([item(0, D(3), D("3.333"), None, D("10.00"))], TOL) == []
    assert line_item_issues([item(0, D(3), D("3.333"), None, D("10.00"))], D("0")) != []


def test_subtotal_tax_and_total_rules():
    items = [item(0, D(1), D(800), None, D(800)), item(1, D(2), D(100), None, D(200))]
    good = dict(subtotal=D(1000), discount=None, tax_rate=D(18), tax_amount=D(180), other_charges=None,
                total_amount=D(1180))
    assert amount_issues(good, items, TOL) == []
    bad = {**good, "subtotal": D(999), "total_amount": D(1200)}
    assert codes(amount_issues(bad, items, TOL)) == {("subtotal", "SUBTOTAL_MISMATCH"), ("tax_amount", "TAX_MISMATCH"),
                                                     ("total_amount", "TOTAL_MISMATCH")}


def test_discount_and_other_charges_in_total():
    v = dict(subtotal=D(100), discount=D(10), tax_rate=D(20), tax_amount=D(18), other_charges=D(5),
             total_amount=D(113))
    assert amount_issues(v, [], TOL) == []  # tax on (subtotal - discount), total = 100 - 10 + 18 + 5


def test_tax_inclusive_prices_are_accepted():
    v = dict(subtotal=D(118), discount=None, tax_rate=None, tax_amount=D(18), other_charges=None, total_amount=D(118))
    assert amount_issues(v, [], TOL) == []


def test_rules_are_skipped_when_inputs_are_null():
    v = dict(subtotal=None, discount=None, tax_rate=D(18), tax_amount=D(5), other_charges=None, total_amount=D(99))
    assert amount_issues(v, [item(0, None, None, None, D(3))], TOL) == []
    assert line_item_issues([item(0, D(2), None, None, D(7))], TOL) == []


def test_due_date_before_invoice_date():
    assert codes(date_issues(date(2026, 3, 12), date(2026, 3, 1))) == {("due_date", "DUE_BEFORE_INVOICE_DATE")}
    assert date_issues(date(2026, 3, 12), date(2026, 3, 12)) == [] and date_issues(None, date(2026, 1, 1)) == []


def test_field_issues_unsupported_low_confidence_invalid_and_human_overrides():
    states = [
        FieldState("supplier_name", "Made Up", "Made Up", "string", "model_extraction", match_type="not_found"),
        FieldState("total_amount", "1O0", None, "decimal", "model_extraction", match_type="exact"),
        FieldState("invoice_number", "A1", "A1", "string", "model_extraction", match_type="exact", confidence=0.5),
        FieldState("buyer_name", "X", "X", "string", "model_extraction", verified=True, match_type="not_found"),
        FieldState("subtotal", "5", "5", "decimal", "human", verified=True),
        FieldState("line_items[0].description", "Ghost", "Ghost", "string", "model_extraction", match_type="not_found"),
        FieldState("line_items[0].quantity", "1", "1", "decimal", "model_extraction", match_type="not_found"),
        FieldState("line_items[1].description", "Gone", "Gone", "string", "model_extraction", match_type="not_found"),
    ]
    issues = field_issues(states, live_positions={0}, verified_items=set(), low_confidence=0.8)
    assert codes(issues) == {("supplier_name", "UNSUPPORTED_VALUE"), ("total_amount", "INVALID_NUMBER"),
                             ("invoice_number", "LOW_OCR_CONFIDENCE"), ("line_items[0]", "UNSUPPORTED_VALUE")}
    assert field_issues(states, {0}, {0}, 0.8) != issues  # verifying the line item clears its warning


def test_overall_status_order():
    err = dict(severity="ERROR", rule_code="TOTAL_MISMATCH")
    unsup = dict(severity="WARNING", rule_code="UNSUPPORTED_VALUE")
    other = dict(severity="WARNING", rule_code="SOMETHING")
    assert overall_status([err, unsup]) == "INVALID"
    assert overall_status([unsup, other]) == "NEEDS_REVIEW"
    assert overall_status([other]) == "WARNING"
    assert overall_status([]) == "VALID"
