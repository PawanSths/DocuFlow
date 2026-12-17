"""Generate synthetic benchmark invoices with known answers (seeded, so every run is identical).

    backend\\.venv\\Scripts\\python benchmark\\generate_invoices.py

Writes PDFs/PNGs to benchmark/invoices/ and the correct answers to benchmark/ground_truth/<id>.json.
Missing optional fields are simply not printed, and their ground truth is null.
"""
import io
import json
import random
import shutil
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import numpy as np
import pymupdf
from faker import Faker
from PIL import Image, ImageFilter
from reportlab.lib.colors import HexColor, black, white
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

ROOT = Path(__file__).resolve().parent
OUT, TRUTH = ROOT / "invoices", ROOT / "ground_truth"
SEED, DIGITAL_COUNT = 20261115, 24
LAYOUTS = ["classic", "modern", "compact", "european"]
CURRENCIES = {"USD": "$", "EUR": "€", "GBP": "£", "INR": None}
PRODUCTS = [
    "Consulting hours", "Website hosting (monthly)", "A4 copier paper, box", "Laptop stand", "Software licence",
    "On-site support visit", "USB-C docking station", "Office chair", "Cloud storage 1 TB", "Design workshop",
    "Printer toner cartridge", "Network switch 24-port", "Training session", "Domain renewal", "Data migration",
    "Wireless keyboard", "Security audit", "Monitor 27 inch", "Translation services", "Maintenance contract",
]
D2 = Decimal("0.01")


def money(v) -> Decimal:
    return Decimal(v).quantize(D2, rounding=ROUND_HALF_UP)


def fmt_number(v: Decimal, style: str) -> str:
    us = f"{v:,.2f}"
    return us.replace(",", "X").replace(".", ",").replace("X", ".") if style == "eu" else us


def fmt_money(v: Decimal, inv: dict) -> str:
    n = fmt_number(v, inv["money_style"])
    symbol = CURRENCIES[inv["currency"]]
    if inv["currency_display"] == "symbol" and symbol:
        return f"{n} {symbol}" if inv["money_style"] == "eu" else f"{symbol}{n}"
    return n


def fmt_qty(q: Decimal, style: str) -> str:
    text = f"{q.normalize():f}"
    return text.replace(".", ",") if style == "eu" else text


def fmt_date(d: date, style: str) -> str:
    return {"iso": d.isoformat(), "dmy": d.strftime("%d/%m/%Y"), "long": f"{d.day} {d.strftime('%B %Y')}",
            "us_long": f"{d.strftime('%B')} {d.day}, {d.year}", "dot": d.strftime("%d.%m.%Y")}[style]


def make_invoice(n: int, rng: random.Random, fake: Faker) -> dict:
    layout = LAYOUTS[n % 4]
    european = layout == "european"
    currency = "EUR" if european else rng.choice(["USD", "GBP", "INR", "USD", "EUR"])
    inv_date = date(2026, 1, 1) + timedelta(days=rng.randint(0, 300))
    rate = Decimal(rng.choice([0, 5, 18, 20, 20, 18]))
    items = []
    for _ in range(rng.randint(1, 12)):
        qty = Decimal(rng.choice([1, 1, 2, 3, 4, 5, 10, 12, 20])) if rng.random() < 0.85 else Decimal(rng.choice(["1.5", "2.5", "7.5"]))
        price = money(Decimal(rng.randint(500, 50000)) / 100)
        items.append({"description": rng.choice(PRODUCTS), "quantity": qty, "unit_price": price,
                      "line_total": money(qty * price), "tax_amount": None})
    subtotal = sum((i["line_total"] for i in items), Decimal(0))
    discount = money(subtotal * Decimal(rng.choice([5, 10])) / 100) if rng.random() < 0.3 else None
    shipping = money(Decimal(rng.choice([10, 15, 25, 40]))) if rng.random() < 0.25 else None
    print_tax = rate > 0 or rng.random() < 0.5
    tax = money((subtotal - (discount or 0)) * rate / 100) if print_tax else None
    line_tax = layout == "modern" and print_tax and rate > 0 and rng.random() < 0.5
    if line_tax:  # per-line tax column; invoice tax is then the sum of line taxes
        for i in items:
            i["tax_amount"] = money(i["line_total"] * rate / 100)
        discount = None
        tax = sum((i["tax_amount"] for i in items), Decimal(0))
    total = subtotal - (discount or 0) + (tax or 0) + (shipping or 0)
    s_country = {"EUR": "de_DE", "GBP": "en_GB", "INR": "en_IN"}.get(currency, "en_US")
    sf = Faker(s_country)
    sf.seed_instance(SEED + n)
    number_style = rng.choice(["INV-{y}-{n:04d}", "{n:06d}", "A/{y}/{n}", "GX-{n:05d}", "{y}{n:05d}"])
    tax_prefix = {"EUR": "DE", "GBP": "GB", "INR": "27AAPF", "USD": "US"}[currency]
    return {
        "id": f"inv_{n + 1:03d}", "layout": layout,
        "date_style": "dot" if european else rng.choice(["iso", "dmy", "long", "us_long"]),
        "money_style": "eu" if european else "us",
        "currency_display": rng.choice(["symbol", "code"]) if currency != "INR" else "code",
        "currency": currency,
        "invoice_number": number_style.format(y=inv_date.year, n=rng.randint(1, 99999)),
        "invoice_date": inv_date,
        "due_date": inv_date + timedelta(days=rng.choice([14, 30, 45])) if rng.random() < 0.75 else None,
        "purchase_order_number": f"PO-{rng.randint(1000, 99999)}" if rng.random() < 0.5 else None,
        "supplier_name": sf.company(),
        "supplier_address": [sf.street_address(), f"{sf.city()} {sf.postcode()}"],
        "supplier_tax_id": f"{tax_prefix}{rng.randint(100000000, 999999999)}" if rng.random() < 0.7 else None,
        "supplier_email": f"billing@{sf.domain_name()}" if rng.random() < 0.7 else None,
        "supplier_phone": f"+{rng.randint(1, 99)} {rng.randint(100, 999)} {rng.randint(1000000, 9999999)}" if rng.random() < 0.6 else None,
        "buyer_name": fake.company(),
        "buyer_address": [fake.street_address(), f"{fake.city()} {fake.postcode()}"],
        "buyer_tax_id": f"{tax_prefix}{rng.randint(100000000, 999999999)}" if rng.random() < 0.3 else None,
        "items": items, "line_tax": line_tax, "subtotal": subtotal, "discount": discount, "tax_rate": rate if print_tax else None,
        "tax_amount": tax, "other_charges": shipping, "total_amount": total,
        "amount_due": total if rng.random() < 0.3 else None,
        "payment_terms": rng.choice(["Net 30", "Net 14", "Due on receipt", "Net 45"]) if rng.random() < 0.6 else None,
        "bank_details": rng.choice([f"IBAN: {tax_prefix[:2]}{rng.randint(10, 99)} {rng.randint(1000, 9999)} {rng.randint(1000, 9999)} {rng.randint(1000, 9999)} {rng.randint(10, 99)}",
                                    f"Account No: {rng.randint(10000000, 99999999)}"]) if rng.random() < 0.5 else None,
        "notes": [fake.sentence(nb_words=rng.randint(6, 12)) for _ in range(rng.randint(0, 3))],
    }


def truth(inv: dict, file: str, scanned: bool, source: str | None = None) -> dict:
    s = lambda v: None if v is None else (f"{v:.2f}" if isinstance(v, Decimal) else str(v))  # noqa: E731
    d = lambda v: v.isoformat() if v else None  # noqa: E731
    return {
        "id": inv["id"] if not scanned else Path(file).stem, "file": file, "layout": inv["layout"], "scanned": scanned,
        "source": source, "formats": {"date": inv["date_style"], "money": inv["money_style"]},
        "fields": {
            "invoice_number": inv["invoice_number"], "invoice_date": d(inv["invoice_date"]), "due_date": d(inv["due_date"]),
            "currency": inv["currency"], "purchase_order_number": inv["purchase_order_number"],
            "supplier_name": inv["supplier_name"], "supplier_address": ", ".join(inv["supplier_address"]),
            "supplier_tax_id": inv["supplier_tax_id"], "supplier_email": inv["supplier_email"],
            "supplier_phone": inv["supplier_phone"], "buyer_name": inv["buyer_name"],
            "buyer_address": ", ".join(inv["buyer_address"]), "buyer_tax_id": inv["buyer_tax_id"],
            "subtotal": s(inv["subtotal"]), "discount": s(inv["discount"]),
            "tax_rate": None if inv["tax_rate"] is None else f"{inv['tax_rate']:.2f}",
            "tax_amount": s(inv["tax_amount"]), "other_charges": s(inv["other_charges"]),
            "total_amount": s(inv["total_amount"]), "amount_due": s(inv["amount_due"]),
            "payment_terms": inv["payment_terms"], "bank_details": inv["bank_details"],
        },
        "line_items": [{"description": i["description"], "quantity": f"{i['quantity']:.2f}",
                        "unit_price": s(i["unit_price"]), "tax_amount": s(i["tax_amount"]),
                        "line_total": s(i["line_total"])} for i in inv["items"]],
    }


# --- rendering ----------------------------------------------------------------------------------
W, H = A4


class Pdf:
    def __init__(self, inv: dict):
        self.buf, self.inv = io.BytesIO(), inv
        self.c = canvas.Canvas(self.buf, pagesize=A4)
        self.c.setTitle(f"Invoice {inv['invoice_number']}")

    def text(self, x, y, s, size=9, bold=False, right=False, color=black):
        self.c.setFillColor(color)
        self.c.setFont("Helvetica-Bold" if bold else "Helvetica", size)
        (self.c.drawRightString if right else self.c.drawString)(x, H - y, s)
        self.c.setFillColor(black)

    def done(self) -> bytes:
        self.c.showPage()
        self.c.save()
        return self.buf.getvalue()


def labels(inv: dict) -> dict:
    eu = inv["layout"] == "european"
    compact = inv["layout"] == "compact"
    return {
        "number": "Invoice no." if eu else "Inv #" if compact else "Invoice Number",
        "date": "Invoice date" if eu else "Issued" if compact else "Invoice Date",
        "due": "Due date" if eu else "Due by" if compact else "Due Date",
        "po": "PO Number" if not compact else "P.O. #",
        "bill": "Customer:" if compact else "Bill To:",
        "tax": "VAT" if inv["currency"] in ("EUR", "GBP") else "GST" if inv["currency"] == "INR" else "Sales Tax",
        "taxid": "VAT No" if inv["currency"] in ("EUR", "GBP") else "GSTIN" if inv["currency"] == "INR" else "Tax ID",
    }


def header_details(inv: dict) -> list[str]:
    lb = labels(inv)
    rows = [f"{lb['number']}: {inv['invoice_number']}", f"{lb['date']}: {fmt_date(inv['invoice_date'], inv['date_style'])}"]
    if inv["due_date"]:
        rows.append(f"{lb['due']}: {fmt_date(inv['due_date'], inv['date_style'])}")
    if inv["purchase_order_number"]:
        rows.append(f"{lb['po']}: {inv['purchase_order_number']}")
    return rows


def supplier_lines(inv: dict) -> list[str]:
    lb = labels(inv)
    rows = list(inv["supplier_address"])
    if inv["supplier_tax_id"]:
        rows.append(f"{lb['taxid']}: {inv['supplier_tax_id']}")
    if inv["supplier_email"]:
        rows.append(f"Email: {inv['supplier_email']}")
    if inv["supplier_phone"]:
        rows.append(f"Phone: {inv['supplier_phone']}")
    return rows


def buyer_lines(inv: dict) -> list[str]:
    rows = [inv["buyer_name"], *inv["buyer_address"]]
    if inv["buyer_tax_id"]:
        rows.append(f"{labels(inv)['taxid']}: {inv['buyer_tax_id']}")
    return rows


def totals_lines(inv: dict) -> list[tuple[str, str, bool]]:
    lb, m = labels(inv), lambda v: fmt_money(v, inv)
    code = f" {inv['currency']}" if inv["currency_display"] == "code" else ""
    rows = [("Subtotal", m(inv["subtotal"]), False)]
    if inv["discount"] is not None:
        rows.append(("Discount", f"-{m(inv['discount'])}", False))
    if inv["tax_amount"] is not None:
        rate = fmt_qty(inv["tax_rate"], inv["money_style"])
        rows.append((f"{lb['tax']} {rate}%", m(inv["tax_amount"]), False))
    if inv["other_charges"] is not None:
        rows.append(("Shipping", m(inv["other_charges"]), False))
    rows.append((f"Total{code}", m(inv["total_amount"]), True))
    if inv["amount_due"] is not None:
        rows.append(("Amount Due", m(inv["amount_due"]), True))
    return rows


def footer(p: Pdf, inv: dict, y: float) -> None:
    if inv["payment_terms"]:
        p.text(50, y, f"Payment Terms: {inv['payment_terms']}")
        y += 14
    if inv["bank_details"]:
        p.text(50, y, inv["bank_details"])
        y += 14
    for note in inv["notes"]:
        p.text(50, y + 6, note, size=8, color=HexColor("#555555"))
        y += 12
    p.text(W - 50, H - 30, "Page 1 of 1", size=7, right=True, color=HexColor("#777777"))


def item_table(p: Pdf, inv: dict, y: float, grid: bool, headers: list[str]) -> float:
    cols = [50, 300, 370, 460, W - 50]  # description, qty, price, [tax], amount (right edges for numbers)
    has_tax = inv["line_tax"]
    if has_tax:
        cols = [50, 270, 335, 410, 480, W - 50]
    heads = headers[:2] + (["Unit Price"] if "Rate" not in headers else ["Rate"]) + (["Tax"] if has_tax else []) + [headers[-1]]
    if grid:
        p.c.setStrokeColor(black)
        p.c.setLineWidth(0.6)
    rows = [heads] + [[i["description"], fmt_qty(i["quantity"], inv["money_style"]),
                       fmt_money(i["unit_price"], inv)] + ([fmt_money(i["tax_amount"], inv)] if has_tax else [])
                      + [fmt_money(i["line_total"], inv)] for i in inv["items"]]
    for r, row in enumerate(rows):
        top = y + r * 18
        if grid:  # cell spans from 5 pt below the baseline to 13 pt above it
            for k in range(len(cols) - 1):
                p.c.rect(cols[k] - 4, H - top - 5, cols[k + 1] - cols[k], 18, stroke=1, fill=0)
        elif r == 0:
            p.c.setFillColor(HexColor("#1f2937"))
            p.c.rect(46, H - top - 5, W - 92, 17, stroke=0, fill=1)
        for k, cell in enumerate(row):
            color = white if (r == 0 and not grid) else black
            if k == 0:
                p.text(cols[0], top, cell, bold=r == 0, color=color)
            else:
                p.text(cols[k + 1] - 8, top, cell, bold=r == 0, right=True, color=color)
    return y + len(rows) * 18 + 16


def render(inv: dict) -> bytes:
    p, lb = Pdf(inv), labels(inv)
    layout = inv["layout"]
    if layout == "classic":
        p.text(50, 60, inv["supplier_name"], size=14, bold=True)
        p.text(W - 50, 60, "INVOICE", size=18, bold=True, right=True)
        for k, row in enumerate(supplier_lines(inv)):
            p.text(50, 80 + k * 13, row)
        for k, row in enumerate(header_details(inv)):
            p.text(370, 84 + k * 14, row)
        p.text(50, 175, lb["bill"], bold=True)
        for k, row in enumerate(buyer_lines(inv)):
            p.text(50, 189 + k * 13, row)
        y = item_table(p, inv, 260, grid=True, headers=["Description", "Qty", "Unit Price", "Amount"])
    elif layout == "modern":
        p.c.setFillColor(HexColor("#0f766e"))
        p.c.rect(0, H - 70, W, 70, stroke=0, fill=1)
        p.text(50, 45, "TAX INVOICE", size=20, bold=True, color=white)
        p.text(W - 50, 45, inv["supplier_name"], size=12, bold=True, right=True, color=white)
        for k, row in enumerate(supplier_lines(inv)):
            p.text(W - 50, 95 + k * 13, row, right=True)
        p.text(50, 95, lb["bill"], bold=True)
        for k, row in enumerate(buyer_lines(inv)):
            p.text(50, 109 + k * 13, row)
        for k, row in enumerate(header_details(inv)):
            p.text(50, 190 + k * 14, row)
        y = item_table(p, inv, 270, grid=False, headers=["Item", "Quantity", "Unit Price", "Total"])
    elif layout == "compact":
        p.text(50, 50, f"{inv['supplier_name']} - Invoice", size=13, bold=True)
        for k, row in enumerate(supplier_lines(inv)):
            p.text(50, 68 + k * 12, row, size=8)
        y0 = 68 + len(supplier_lines(inv)) * 12 + 14
        for k, row in enumerate(header_details(inv)):
            p.text(50, y0 + k * 13, row)
        y1 = y0 + 4 * 13 + 10
        p.text(50, y1, lb["bill"], bold=True)
        for k, row in enumerate(buyer_lines(inv)):
            p.text(50, y1 + 14 + k * 12, row)
        y = item_table(p, inv, y1 + 90, grid=False, headers=["Description", "Qty", "Rate", "Amount"])
    else:  # european
        p.text(50, 55, inv["supplier_name"], size=13, bold=True)
        p.text(50, 70, " · ".join(inv["supplier_address"]), size=8)
        p.text(W - 50, 55, "Rechnung / Invoice", size=14, bold=True, right=True)
        p.text(50, 120, lb["bill"], bold=True)
        for k, row in enumerate(buyer_lines(inv)):
            p.text(50, 134 + k * 13, row)
        for k, row in enumerate(header_details(inv)):
            p.text(360, 120 + k * 14, row)
        extra = supplier_lines(inv)[2:]
        for k, row in enumerate(extra):
            p.text(360, 190 + k * 13, row, size=8)
        y = item_table(p, inv, 260, grid=False, headers=["Description", "Qty", "Unit Price", "Amount"])
    for k, (label, value, bold) in enumerate(totals_lines(inv)):
        p.text(360, y + k * 15, label, bold=bold)
        p.text(W - 58, y + k * 15, value, bold=bold, right=True)
    footer(p, inv, y + len(totals_lines(inv)) * 15 + 25)
    return p.done()


def scan(pdf_bytes: bytes, rng: random.Random) -> Image.Image:
    """Rasterise at 150 DPI, rotate slightly, add noise and blur: a cheap 'scanned' look."""
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    pix = doc[0].get_pixmap(dpi=150, colorspace=pymupdf.csGRAY)
    img = Image.frombytes("L", (pix.width, pix.height), pix.samples)
    doc.close()
    img = img.rotate(rng.uniform(-1.2, 1.2), resample=Image.BICUBIC, expand=False, fillcolor=255)
    arr = np.asarray(img, dtype=np.int16)
    noise = np.random.default_rng(rng.randint(0, 10**6)).normal(0, 12, arr.shape)
    img = Image.fromarray(np.clip(arr + noise, 0, 255).astype(np.uint8))
    return img.filter(ImageFilter.GaussianBlur(0.6))


def main() -> None:
    rng, fake = random.Random(SEED), Faker("en_US")
    Faker.seed(SEED)
    for d in (OUT, TRUTH):
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir(parents=True)
    invoices = [make_invoice(n, rng, fake) for n in range(DIGITAL_COUNT)]
    pdfs = {}
    for inv in invoices:
        name = f"{inv['id']}.pdf"
        pdfs[inv["id"]] = render(inv)
        (OUT / name).write_bytes(pdfs[inv["id"]])
        (TRUTH / f"{inv['id']}.json").write_text(json.dumps(truth(inv, name, False), indent=2), encoding="utf-8")
    # Six scanned-style copies (one or more per layout): three PNGs and three image-only PDFs.
    for k, inv in enumerate(invoices[:6]):
        img = scan(pdfs[inv["id"]], rng)
        if k % 2 == 0:
            name = f"scan_{k + 1:02d}.png"
            img.save(OUT / name)
        else:
            name = f"scan_{k + 1:02d}.pdf"
            png = io.BytesIO()
            img.save(png, format="PNG")
            doc = pymupdf.open()
            page = doc.new_page(width=W, height=H)
            page.insert_image(page.rect, stream=png.getvalue())
            doc.save(OUT / name)
            doc.close()
        (TRUTH / f"scan_{k + 1:02d}.json").write_text(
            json.dumps(truth(inv, name, True, source=inv["id"]), indent=2), encoding="utf-8")
    print(f"Wrote {len(list(OUT.iterdir()))} documents to {OUT} and ground truth to {TRUTH}")


if __name__ == "__main__":
    main()
