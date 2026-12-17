import pymupdf
import pytest

from app.processing.ocr import RapidOcrEngine


@pytest.mark.slow
def test_rapidocr_reads_rendered_invoice_text(tmp_path):
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 100), "INVOICE No: INV-2026-0042", fontsize=16)
    page.insert_text((72, 140), "Total Due: 1,234.50 USD", fontsize=14)
    img = tmp_path / "scan.png"
    page.get_pixmap(dpi=200).save(img)

    lines = RapidOcrEngine().recognize(img)

    texts = " ".join(ln.text for ln in lines)
    assert "INV-2026-0042" in texts and "1,234.50" in texts
    assert all(0 < ln.confidence <= 1 for ln in lines)
    assert all(ln.bbox[0] < ln.bbox[2] and ln.bbox[1] < ln.bbox[3] for ln in lines)
