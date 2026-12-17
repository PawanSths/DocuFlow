"""Benchmark metrics: pure functions comparing predictions with ground truth.

Conventions (also printed in every report):
- Field exact match is computed over fields that exist in the ground truth. Text is compared after
  lower-casing and removing everything except letters and digits; dates must be the same day;
  amounts must match within 0.01.
- A failed extraction counts every ground-truth field as wrong.
- Missing-field detection: of the fields absent from the invoice, how many the extractor left null
  (successful extractions only).
- Line items: greedy one-to-one matching; a pair matches when the description similarity is >= 0.8
  and quantity, unit price and line total agree within 0.01 (where the ground truth has them).
"""
import math
import re
from decimal import Decimal, InvalidOperation

from rapidfuzz import fuzz

TEXT_FIELDS = ["invoice_number", "currency", "purchase_order_number", "supplier_name", "supplier_address",
               "supplier_tax_id", "supplier_email", "supplier_phone", "buyer_name", "buyer_address", "buyer_tax_id",
               "payment_terms", "bank_details"]
DATE_FIELDS = ["invoice_date", "due_date"]
DECIMAL_FIELDS = ["subtotal", "discount", "tax_rate", "tax_amount", "other_charges", "total_amount", "amount_due"]
ALL_FIELDS = TEXT_FIELDS + DATE_FIELDS + DECIMAL_FIELDS
TOL = Decimal("0.01")
BANK_LABEL = re.compile(r"^\s*(iban|account\s*(no\.?|number)|bank)\s*:?\s*", re.I)


def _dec(v) -> Decimal | None:
    try:
        return None if v is None else Decimal(str(v))
    except InvalidOperation:
        return None


def norm_text(field: str, v) -> str:
    text = str(v)
    if field == "bank_details":
        text = BANK_LABEL.sub("", text)
    return re.sub(r"[^0-9a-z]", "", text.lower())


def field_correct(field: str, pred, gt) -> bool:
    if gt is None:
        return pred is None
    if pred is None:
        return False
    if field in DECIMAL_FIELDS:
        p, g = _dec(pred), _dec(gt)
        return p is not None and g is not None and abs(p - g) <= TOL
    if field in DATE_FIELDS:
        return str(pred)[:10] == str(gt)[:10]
    return norm_text(field, pred) == norm_text(field, gt)


def _items_match(p: dict, g: dict) -> bool:
    if fuzz.ratio(norm_text("description", p.get("description") or ""), norm_text("description", g["description"])) < 80:
        return False
    for key in ("quantity", "unit_price", "line_total"):
        gv = _dec(g.get(key))
        if gv is None:
            continue
        pv = _dec(p.get(key))
        if pv is None or abs(pv - gv) > TOL:
            return False
    return True


def match_line_items(pred: list[dict], gt: list[dict]) -> int:
    """Greedy one-to-one matching in document order; returns the number of true positives."""
    used, tp = set(), 0
    for g in gt:
        for i, p in enumerate(pred):
            if i not in used and _items_match(p, g):
                used.add(i)
                tp += 1
                break
    return tp


def _rate(num: int, den: int) -> float | None:
    return round(num / den, 4) if den else None


def _p95(values: list[float]) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    return round(ordered[min(len(ordered) - 1, math.ceil(0.95 * len(ordered)) - 1)], 3)


def _avg(values: list[float]) -> float | None:
    return round(sum(values) / len(values), 3) if values else None


def evaluate(docs: list[dict]) -> dict:
    """docs: one dict per document with keys truth, ok, fields, evidence, items, attempts, timings, tokens."""
    per_field = {f: {"correct": 0, "total": 0} for f in ALL_FIELDS}
    missing = {"correct": 0, "total": 0}
    unsupported = {"count": 0, "total": 0}
    items = {"tp": 0, "pred": 0, "gt": 0}
    groups: dict[str, dict] = {}
    schema = {"first_try": 0, "after_retry": 0, "failed": 0}
    per_doc = []
    for d in docs:
        gt_fields, ok = d["truth"]["fields"], d["ok"]
        pred = d["fields"] if ok else {}
        doc_correct = doc_total = 0
        for f in ALL_FIELDS:
            gt = gt_fields.get(f)
            if gt is not None:
                good = ok and field_correct(f, pred.get(f), gt)
                per_field[f]["total"] += 1
                per_field[f]["correct"] += good
                doc_total += 1
                doc_correct += good
            elif ok:
                missing["total"] += 1
                missing["correct"] += pred.get(f) is None
            if ok and pred.get(f) is not None:
                unsupported["total"] += 1
                unsupported["count"] += d["evidence"].get(f) == "not_found"
        gt_items = d["truth"]["line_items"]
        tp = match_line_items(d["items"], gt_items) if ok else 0
        items["tp"] += tp
        items["pred"] += len(d["items"]) if ok else 0
        items["gt"] += len(gt_items)
        if not ok:
            schema["failed"] += 1
        elif d["attempts"] <= 1:
            schema["first_try"] += 1
        else:
            schema["after_retry"] += 1
        for key in ("scanned" if d["truth"]["scanned"] else "digital", f"layout:{d['truth']['layout']}"):
            g = groups.setdefault(key, {"correct": 0, "total": 0, "documents": 0})
            g["correct"] += doc_correct
            g["total"] += doc_total
            g["documents"] += 1
        per_doc.append({"id": d["truth"]["id"], "layout": d["truth"]["layout"], "scanned": d["truth"]["scanned"],
                        "status": d["status"], "error": d.get("error"), "field_accuracy": _rate(doc_correct, doc_total),
                        "line_items_matched": f"{tp}/{len(gt_items)}", "seconds": d["timings"].get("total")})

    def sum_group(fields):
        c = sum(per_field[f]["correct"] for f in fields)
        t = sum(per_field[f]["total"] for f in fields)
        return {"correct": c, "total": t, "accuracy": _rate(c, t)}

    precision, recall = _rate(items["tp"], items["pred"]), _rate(items["tp"], items["gt"])
    f1 = round(2 * precision * recall / (precision + recall), 4) if precision and recall else 0.0
    n = len(docs)
    ok_docs = [d for d in docs if d["ok"]]
    timing = lambda key: [d["timings"][key] for d in docs if d["timings"].get(key) is not None]  # noqa: E731
    tokens = lambda key: [d["tokens"][key] for d in ok_docs if d["tokens"].get(key) is not None]  # noqa: E731
    return {
        "documents": n, "succeeded": len(ok_docs), "failed": n - len(ok_docs),
        "field_exact_match": sum_group(ALL_FIELDS),
        "date_accuracy": sum_group(DATE_FIELDS),
        "numeric_accuracy": sum_group(DECIMAL_FIELDS),
        "text_accuracy": sum_group(TEXT_FIELDS),
        "per_field": {f: {**v, "accuracy": _rate(v["correct"], v["total"])} for f, v in per_field.items()},
        "line_items": {**items, "precision": precision, "recall": recall, "f1": f1},
        "schema_validity": {**schema, "first_try_rate": _rate(schema["first_try"], n),
                            "valid_rate": _rate(schema["first_try"] + schema["after_retry"], n)},
        "missing_field_detection": {**missing, "accuracy": _rate(missing["correct"], missing["total"])},
        "unsupported_value_rate": {**unsupported, "rate": _rate(unsupported["count"], unsupported["total"])},
        "timing_seconds": {k: {"avg": _avg(timing(k)), "p95": _p95(timing(k))} for k in ("parse", "extract", "total")},
        "tokens_per_document": {"prompt_avg": _avg(tokens("prompt")), "completion_avg": _avg(tokens("completion"))},
        "groups": {k: {**v, "accuracy": _rate(v["correct"], v["total"])} for k, v in sorted(groups.items())},
        "per_document": per_doc,
    }
