import io
import os
import shutil
import tempfile
from pathlib import Path

# Point the app at a throwaway database and storage folder BEFORE importing it.
_TMP = Path(tempfile.mkdtemp(prefix="docuflow-tests-"))
os.environ["DATABASE_URL"] = f"sqlite:///{(_TMP / 'test.db').as_posix()}"
os.environ["STORAGE_DIR"] = str(_TMP / "storage")
os.environ["LLM_PROVIDER"] = "fixture"
os.environ["PROCESS_IN_BACKGROUND"] = "false"
os.environ["SETTINGS_FILE"] = str(_TMP / "settings.json")
os.environ["BENCHMARK_REPORTS_DIR"] = str(_TMP / "reports")

import pymupdf  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from PIL import Image  # noqa: E402

from app.db.base import Base  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.processing import ocr  # noqa: E402
from app.processing.ir import Line  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c
    shutil.rmtree(_TMP, ignore_errors=True)


class FakeOcrEngine:
    """Stands in for RapidOCR in fast tests; returns fixed lines in pixel coordinates."""

    name = "fake-ocr"

    def __init__(self, lines=None):
        self.lines = lines if lines is not None else [
            Line(text="SCANNED INVOICE", bbox=(100, 100, 600, 150), confidence=0.97),
            Line(text="Invoice Number: OCR-123", bbox=(100, 200, 700, 250), confidence=0.91),
        ]
        self.calls = 0

    def recognize(self, image_path):
        self.calls += 1
        return list(self.lines)


@pytest.fixture(autouse=True)
def fake_ocr(monkeypatch):
    engine = FakeOcrEngine()
    monkeypatch.setattr(ocr, "_engine", engine)
    return engine


@pytest.fixture(autouse=True)
def clean_db(client):
    yield
    with SessionLocal() as db:
        for table in reversed(Base.metadata.sorted_tables):
            db.execute(table.delete())
        db.commit()
    for sub in ("documents", "pages"):
        d = _TMP / "storage" / sub
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir(parents=True, exist_ok=True)


def make_pdf(text: str = "INVOICE\nInvoice Number: INV-001", pages: int = 1) -> bytes:
    doc = pymupdf.open()
    for _ in range(pages):
        page = doc.new_page()
        page.insert_text((72, 72), text, fontsize=11)
    data = doc.tobytes()
    doc.close()
    return data


def make_invoice_pdf(total: str = "1,180.00", extra_lines: tuple[str, ...] = ()) -> bytes:
    """A realistic two-column digital invoice: supplier block left, invoice details right, item table."""
    doc = pymupdf.open()
    page = doc.new_page()
    put = lambda x, y, text, size=10: page.insert_text((x, y), text, fontsize=size)  # noqa: E731
    put(50, 60, "Globex Corporation", 14)
    put(380, 60, "INVOICE", 16)
    put(50, 80, "221B Baker Street")
    put(50, 94, "London NW1 6XE")
    put(380, 84, "Invoice No: GX-2026-0042")
    put(380, 98, "Invoice Date: 12 March 2026")
    put(380, 112, "Due Date: 11/04/2026")
    put(380, 126, "PO Number: PO-7781")
    put(50, 112, "VAT No: GB987654321")
    put(50, 126, "Email: billing@globex.example")
    put(50, 160, "Bill To:")
    put(50, 174, "Initech LLC")
    put(50, 188, "4120 Freidrich Lane, Austin TX")
    put(50, 230, "Description")
    put(300, 230, "Qty")
    put(370, 230, "Unit Price")
    put(470, 230, "Amount")
    for i, (desc, qty, price, amount) in enumerate([("Consulting hours", "8", "100.00", "800.00"),
                                                   ("Software licence", "2", "100.00", "200.00")]):
        y = 250 + i * 18
        put(50, y, desc)
        put(300, y, qty)
        put(370, y, price)
        put(470, y, amount)
    put(370, 300, "Subtotal")
    put(470, 300, "1,000.00")
    put(370, 316, "VAT 18%")
    put(470, 316, "180.00")
    put(370, 332, "Total GBP")
    put(470, 332, total)
    put(50, 370, "Payment Terms: Net 30")
    put(50, 384, "IBAN: GB29 NWBK 6016 1331 9268 19")
    for i, text in enumerate(extra_lines):
        put(50, 410 + i * 14, text)
    data = doc.tobytes()
    doc.close()
    return data


def make_png(text_color=(0, 0, 0)) -> bytes:
    img = Image.new("RGB", (200, 100), "white")
    img.putpixel((10, 10), text_color)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture
def pdf_bytes() -> bytes:
    return make_pdf()


@pytest.fixture
def png_bytes() -> bytes:
    return make_png()

