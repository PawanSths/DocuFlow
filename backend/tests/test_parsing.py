import io

import pymupdf
import pytest
from PIL import Image

from app.processing.parser import ParseError, parse_document
from tests.conftest import FakeOcrEngine, make_pdf

LONG_TEXT = "\n".join([
    "ACME Supplies Ltd", "12 Market Street, Springfield", "INVOICE", "Invoice Number: INV-2026-001",
    "Invoice Date: 2026-03-12", "Description Qty Unit Price Total", "Widget A 2 10.00 20.00",
    "Subtotal 20.00", "Tax 18% 3.60", "Total 23.60",
])


def write(tmp_path, name, data):
    p = tmp_path / name
    p.write_bytes(data)
    return p


def parse(path, mime, tmp_path, engine=None, max_pages=30, timeout=60):
    engine = engine or FakeOcrEngine()
    return parse_document(path, mime, "doc1", tmp_path / "pages", lambda: engine, max_pages, timeout)


def table_pdf() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 60), LONG_TEXT.replace("\n", "  "), fontsize=8)
    rows = [["Item", "Qty", "Price"], ["Widget", "2", "10.00"], ["Gadget", "1", "5.50"]]
    x0, y0, w, h = 72, 100, 120, 24
    for r, row in enumerate(rows):
        for c, cell in enumerate(row):
            rect = pymupdf.Rect(x0 + c * w, y0 + r * h, x0 + (c + 1) * w, y0 + (r + 1) * h)
            page.draw_rect(rect, color=(0, 0, 0), width=0.8)
            page.insert_text((rect.x0 + 4, rect.y1 - 8), cell, fontsize=10)
    data = doc.tobytes()
    doc.close()
    return data


def test_digital_pdf_uses_text_layer_with_boxes(tmp_path):
    engine = FakeOcrEngine()
    ir = parse(write(tmp_path, "a.pdf", make_pdf(LONG_TEXT)), "application/pdf", tmp_path, engine)
    assert ir.method == "pdf_text" and engine.calls == 0
    page = ir.pages[0]
    assert page.number == 1 and page.width > 0 and page.height > 0
    texts = [ln.text for ln in page.lines]
    assert "Invoice Number: INV-2026-001" in texts
    assert texts.index("ACME Supplies Ltd") < texts.index("Total 23.60")  # reading order
    first = page.lines[0]
    assert first.confidence is None and first.bbox[0] < first.bbox[2] and first.bbox[1] < first.bbox[3]
    assert "INV-2026-001" in ir.full_text
    assert (tmp_path / "pages" / "doc1" / "1.png").is_file()


def test_pdf_tables_detected(tmp_path):
    ir = parse(write(tmp_path, "t.pdf", table_pdf()), "application/pdf", tmp_path)
    assert ir.pages[0].tables, "expected pdfplumber to find the ruled table"
    table = ir.pages[0].tables[0]
    assert table[0] == ["Item", "Qty", "Price"] and table[2][2] == "5.50"


def test_low_text_pdf_falls_back_to_ocr_and_scales_boxes(tmp_path):
    engine = FakeOcrEngine()
    ir = parse(write(tmp_path, "s.pdf", make_pdf("x")), "application/pdf", tmp_path, engine)
    assert engine.calls == 1 and ir.method == "ocr"
    line = ir.pages[0].lines[0]
    assert line.text == "SCANNED INVOICE" and line.confidence == 0.97
    assert line.bbox[0] == pytest.approx(100 * 72 / 200)  # pixels at 200 DPI -> PDF points


def test_image_is_ocrd_in_pixel_units(tmp_path):
    buf = io.BytesIO()
    Image.new("RGB", (800, 600), "white").save(buf, format="JPEG")
    ir = parse(write(tmp_path, "i.jpg", buf.getvalue()), "image/jpeg", tmp_path)
    assert ir.method == "ocr" and ir.pages[0].width == 800 and ir.pages[0].height == 600
    assert ir.pages[0].lines[1].bbox == (100, 200, 700, 250)
    assert (tmp_path / "pages" / "doc1" / "1.png").is_file()


def test_malformed_pdf_raises(tmp_path):
    with pytest.raises(ParseError, match="Cannot open PDF"):
        parse(write(tmp_path, "bad.pdf", b"%PDF-1.4\nthis is not really a pdf"), "application/pdf", tmp_path)


def test_blank_document_raises_no_text(tmp_path):
    blank = FakeOcrEngine(lines=[])
    with pytest.raises(ParseError, match="No text found"):
        parse(write(tmp_path, "blank.pdf", make_pdf("")), "application/pdf", tmp_path, blank)


def test_page_limit(tmp_path):
    with pytest.raises(ParseError, match="limit is 2"):
        parse(write(tmp_path, "many.pdf", make_pdf(LONG_TEXT, pages=3)), "application/pdf", tmp_path, max_pages=2)


def test_timeout(tmp_path):
    with pytest.raises(ParseError, match="timed out"):
        parse(write(tmp_path, "a.pdf", make_pdf(LONG_TEXT)), "application/pdf", tmp_path, timeout=-1)


def test_missing_file(tmp_path):
    with pytest.raises(ParseError, match="missing"):
        parse(tmp_path / "nope.pdf", "application/pdf", tmp_path)
