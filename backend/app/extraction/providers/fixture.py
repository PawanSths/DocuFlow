"""Offline, deterministic extractor: regex + dateutil + table heuristics. No model, no network.
It returns the same JSON shape a real model would, so the rest of the pipeline is identical."""
import json
import re

from app.config import get_settings
from app.extraction.layout import group_rows
from app.extraction.normalize import normalize_amount, normalize_currency, normalize_date
from app.extraction.providers.base import ProviderResult
from app.extraction.schemas.invoice import FIELD_ORDER
from app.processing.ir import DocumentIR, Line

I = re.IGNORECASE
LABELS = {
    "invoice_number": r"invoice\s*(?:no\.?|number|num\.?|#|id)|inv\s*(?:no\.?|#)",
    "invoice_date": r"invoice\s*date|date\s*of\s*issue|issue\s*date|date\s*issued|^date",
    "due_date": r"due\s*date|payment\s*due|due\s*by|^due",
    "purchase_order_number": r"p\.?\s?o\.?\s*(?:number|no\.?|#)|purchase\s*order(?:\s*(?:no\.?|number|#))?|^po\b",
    "payment_terms": r"payment\s*terms|^terms",
    "currency": r"^currency",
}
ID_TOKEN = re.compile(r"[A-Z0-9][A-Z0-9\-/_.]*[A-Z0-9]|[A-Z0-9]", I)
DATE_IN_TEXT = re.compile(
    r"\d{4}-\d{1,2}-\d{1,2}|\d{1,2}[/.\-]\d{1,2}[/.\-]\d{2,4}|\d{1,2}[\s\-][A-Za-z]{3,9}\.?[\s\-,]+\d{4}"
    r"|[A-Za-z]{3,9}\.?\s+\d{1,2}(?:st|nd|rd|th)?,?\s+\d{4}")
MONEY = re.compile(r"(?<![\w.,])\(?-?[$€£₹]?\s?(?:\d{1,3}(?: \d{3})+,\d{2}|(?:\d{1,3}(?:[,.']\d{3})+|\d+)(?:[.,]\d{1,2})?)"
                   r"\)?(?![\w%]|[.,]\d)")
TAX_ID = re.compile(r"\b(?:vat|gst|tax|gstin|tin)\b\s*(?:id|no\.?|number|reg(?:istration)?\.?(?:\s*no\.?)?|in)?"
                    r"\s*[:#]\s*([A-Z0-9][A-Z0-9\-]{4,})", I)
TAX_ID_ROW = re.compile(r"\b(?:vat|gst|tax)\s*(?:id|no|number|reg|registration|in)\b|gstin|\btin\b", I)
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
PHONE = re.compile(r"\b(?:phone|tel|telephone|ph|mobile)\.?\s*[:.]?\s*(\+?\d[\d\s\-().]{6,}\d)", I)
BANK = re.compile(r"\b(?:iban|account\s*(?:no\.?|number)|bank|swift|bic|sort\s*code)\b", I)
BUYER_LABEL = re.compile(r"^(?:bill(?:ed)?\s*to|invoice\s*to|sold\s*to|customer|buyer|client)\b\s*:?\s*(.*)$", I)
STOP_BLOCK = re.compile(r":|@|\b(?:invoice|phone|tel|vat|gst|tax|bill|ship|date|iban|bank)\b", I)
SUMMARY = [
    ("amount_due", re.compile(r"amount\s*due|balance\s*due|total\s*due", I)),
    ("subtotal", re.compile(r"sub\s*-?\s*total", I)),
    ("discount", re.compile(r"discount", I)),
    ("tax_amount", re.compile(r"\b(?:tax|vat|gst|igst|cgst|sgst)\b", I)),
    ("other_charges", re.compile(r"shipping|freight|delivery|handling|other\s*charges", I)),
    ("total_amount", re.compile(r"\btotal\b", I)),
]
ITEM_HEADER = {
    "description": re.compile(r"description|item|product|service|details|particulars", I),
    "quantity": re.compile(r"\bqty\b|quantity|units|hours|hrs", I),
    "unit_price": re.compile(r"unit\s*price|price|rate|unit\s*cost", I),
    "tax_amount": re.compile(r"\b(?:tax|vat|gst)\b", I),
    "line_total": re.compile(r"amount|total", I),
}


def _row_text(row: list[Line]) -> str:
    """Plain row text, used as evidence (matches how the locator joins lines)."""
    return " ".join(ln.text for ln in row)


def _parse_text(row: list[Line]) -> str:
    """Row text with column breaks kept, so "8" and "100.00" in separate cells never merge."""
    return " | ".join(ln.text for ln in row)


def _money_values(text: str) -> list[str]:
    return [m.group(0).strip() for m in MONEY.finditer(text)]


def _num(raw: str | None) -> float | None:
    value = normalize_amount(raw)
    return float(value) if value is not None else None


class FixtureProvider:
    name = "fixture"
    model_name = "rules-v1"

    def complete(self, messages: list[dict], schema: dict, ir: DocumentIR) -> ProviderResult:
        out = {key: None for f in FIELD_ORDER for key in (f"{f}_evidence", f)}
        rows = [(page, row) for page in ir.pages for row in group_rows(page.lines)]
        self._labels(rows, out)
        self._parties(rows, out)
        self._summary(rows, out)
        out["line_items"] = self._line_items(ir, rows)
        return ProviderResult(text=json.dumps(out, ensure_ascii=False))

    # --- simple "Label: value" fields -------------------------------------------------------
    def _labels(self, rows, out: dict) -> None:
        dayfirst = get_settings().date_dayfirst
        for _, row in rows:
            for i, seg in enumerate(row):
                for field, label in LABELS.items():
                    if out[field] is not None:
                        continue
                    m = re.search(rf"(?:{label})\s*[:#.\-]?\s*(.*)$", seg.text, I)
                    if not m:
                        continue
                    value, evidence = m.group(1).strip(), seg.text
                    if not value and i + 1 < len(row):
                        value, evidence = row[i + 1].text.strip(), f"{seg.text} {row[i + 1].text}"
                    parsed = self._parse_label(field, value, dayfirst)
                    if parsed is not None:
                        out[field], out[f"{field}_evidence"] = parsed, evidence
                    break  # one label per segment

    @staticmethod
    def _parse_label(field: str, value: str, dayfirst: bool):
        if not value:
            return None
        if field in ("invoice_date", "due_date"):
            m = DATE_IN_TEXT.search(value)
            parsed = normalize_date(m.group(0) if m else value, dayfirst)
            return parsed.isoformat() if parsed else None
        if field in ("invoice_number", "purchase_order_number"):
            m = ID_TOKEN.search(value)
            return m.group(0) if m and re.search(r"\d", m.group(0)) else None
        if field == "currency":
            return normalize_currency(value)
        return value

    # --- supplier / buyer blocks ------------------------------------------------------------
    def _block_below(self, rows, start_index: int, anchor: Line, limit: int) -> list[Line]:
        page = rows[start_index][0]
        found, prev = [], anchor
        for p, row in rows[start_index + 1:]:
            if p is not page or len(found) >= limit:
                break
            seg = next((s for s in row if abs(s.bbox[0] - anchor.bbox[0]) <= 15), None)
            if seg is None:
                continue
            gap, height = seg.bbox[1] - prev.bbox[3], max(prev.bbox[3] - prev.bbox[1], 1)
            if gap > 1.5 * height or STOP_BLOCK.search(seg.text) or ITEM_HEADER["description"].search(seg.text):
                break
            found.append(seg)
            prev = seg
        return found

    def _parties(self, rows, out: dict) -> None:
        buyer_area: tuple[float, float, float] | None = None  # x0, top, bottom of the "Bill To" block
        for idx, (page, row) in enumerate(rows):
            for seg in row:
                m = BUYER_LABEL.match(seg.text)
                if m and out["buyer_name"] is None:
                    block = self._block_below(rows, idx, seg, 4)
                    bottom = (block[-1].bbox[3] if block else seg.bbox[3]) + 2 * (seg.bbox[3] - seg.bbox[1])
                    buyer_area = (seg.bbox[0], seg.bbox[1], bottom)
                    if m.group(1):
                        out["buyer_name"], out["buyer_name_evidence"] = m.group(1).strip(), seg.text
                    elif block:
                        name = block.pop(0)
                        out["buyer_name"], out["buyer_name_evidence"] = name.text, name.text
                    if block:
                        out["buyer_address"] = ", ".join(s.text for s in block)
                        out["buyer_address_evidence"] = " ".join(s.text for s in block)
        first_page = [(i, r) for i, (p, r) in enumerate(rows) if p is rows[0][0]] if rows else []
        for idx, row in first_page:
            seg = row[0]
            if re.match(r"^(?:tax\s+)?invoice\b", seg.text, I) or ":" in seg.text or not re.search(r"[A-Za-z]", seg.text):
                continue
            out["supplier_name"], out["supplier_name_evidence"] = seg.text, seg.text
            block = self._block_below(rows, idx, seg, 3)
            if block:
                out["supplier_address"] = ", ".join(s.text for s in block)
                out["supplier_address_evidence"] = " ".join(s.text for s in block)
            break

        def in_buyer_area(seg: Line) -> bool:
            return (buyer_area is not None and abs(seg.bbox[0] - buyer_area[0]) <= 15
                    and buyer_area[1] < seg.bbox[1] <= buyer_area[2])

        for _, row in rows:
            for seg in row:
                buyer = in_buyer_area(seg)
                if m := TAX_ID.search(seg.text):
                    key = "buyer_tax_id" if buyer else "supplier_tax_id"
                    if out[key] is None:
                        out[key], out[f"{key}_evidence"] = m.group(1), seg.text
                if not buyer and out["supplier_email"] is None and (m := EMAIL.search(seg.text)):
                    out["supplier_email"], out["supplier_email_evidence"] = m.group(0), seg.text
                if not buyer and out["supplier_phone"] is None and (m := PHONE.search(seg.text)):
                    out["supplier_phone"], out["supplier_phone_evidence"] = m.group(1).strip(), seg.text
                if out["bank_details"] is None and BANK.search(seg.text) and not buyer:
                    out["bank_details"], out["bank_details_evidence"] = seg.text, seg.text

    # --- totals block -------------------------------------------------------------------------
    def _summary(self, rows, out: dict) -> None:
        for _, row in rows:
            text, evidence = _parse_text(row), _row_text(row)
            if TAX_ID_ROW.search(text) or ITEM_HEADER["quantity"].search(text):
                continue
            for field, pattern in SUMMARY:
                if not pattern.search(text):
                    continue
                values = _money_values(pattern.split(text, maxsplit=1)[-1])
                if values and out[field] is None:
                    out[field], out[f"{field}_evidence"] = _num(values[-1]), evidence
                    if field == "tax_amount" and (rate := re.search(r"(\d+(?:[.,]\d+)?)\s*%", text)):
                        out["tax_rate"], out["tax_rate_evidence"] = _num(rate.group(1)), text
                    if field in ("total_amount", "amount_due") and out["currency"] is None:
                        if currency := normalize_currency(text):
                            out["currency"], out["currency_evidence"] = currency, evidence
                break
        if out["total_amount"] is None and out["amount_due"] is not None and re.search(r"total", out["amount_due_evidence"], I):
            out["total_amount"], out["total_amount_evidence"] = out["amount_due"], out["amount_due_evidence"]

    # --- line items -----------------------------------------------------------------------------
    def _line_items(self, ir: DocumentIR, rows) -> list[dict]:
        for page in ir.pages:
            for table in page.tables:
                items = self._items_from_table(table)
                if items:
                    return items
        return self._items_from_rows(rows)

    @staticmethod
    def _columns(cells: list[str]) -> dict[str, int]:
        cols: dict[str, int] = {}
        for field in ("unit_price", "quantity", "tax_amount", "description", "line_total"):
            for i, cell in enumerate(cells):
                if i not in cols.values() and ITEM_HEADER[field].search(cell or ""):
                    cols[field] = i
                    break
        return cols

    def _items_from_table(self, table) -> list[dict]:
        header = [" ".join((c or "").split()) for c in table[0]]
        cols = self._columns(header)
        if "description" not in cols or "line_total" not in cols:
            return []
        items = []
        for raw in table[1:]:
            cells = [" ".join((c or "").split()) for c in raw]
            desc = cells[cols["description"]] if cols["description"] < len(cells) else ""
            if not desc or re.search(r"total|subtotal|tax|discount", desc, I):
                if items:
                    break
                continue
            item = {"evidence": " ".join(c for c in cells if c), "description": desc}
            for f in ("quantity", "unit_price", "tax_amount", "line_total"):
                item[f] = _num(cells[cols[f]]) if f in cols and cols[f] < len(cells) else None
            items.append(item)
        return items

    def _items_from_rows(self, rows) -> list[dict]:
        items, header, in_table = [], None, False
        for _, row in rows:
            text, evidence = _parse_text(row), _row_text(row)
            if not in_table:
                if ITEM_HEADER["description"].search(text) and (ITEM_HEADER["quantity"].search(text)
                                                                 or ITEM_HEADER["line_total"].search(text)):
                    header, in_table = text, True
                continue
            if any(p.search(text) for f, p in SUMMARY if f != "tax_amount") or re.match(r"^(?:tax|vat|gst)\b", text, I):
                break
            matches = list(MONEY.finditer(text))
            trailing = []
            for m in reversed(matches):  # numbers at the end of the row, right to left
                if text[m.end():].strip(" \t|") and not trailing:
                    break
                if trailing and text[m.end():trailing[0].start()].strip(" \t|"):
                    break
                trailing.insert(0, m)
            if len(trailing) < 2:
                if items and evidence.strip() and not matches:
                    items[-1]["description"] += " " + evidence.strip()
                    items[-1]["evidence"] += " " + evidence
                continue
            desc = text[: trailing[0].start()].strip(" \t|").replace(" | ", " ")
            nums = [m.group(0) for m in trailing]
            has_tax = bool(ITEM_HEADER["tax_amount"].search(header or ""))
            item = {"evidence": evidence, "description": desc or None, "quantity": None, "unit_price": None,
                    "tax_amount": None, "line_total": _num(nums[-1])}
            if len(nums) >= 4 and has_tax:
                item.update(quantity=_num(nums[-4]), unit_price=_num(nums[-3]), tax_amount=_num(nums[-2]))
            elif len(nums) >= 3:
                item.update(quantity=_num(nums[-3]), unit_price=_num(nums[-2]))
            else:
                item["unit_price"] = _num(nums[-2])
            items.append(item)
        return items
