"""Turn a stored PDF or image into a DocumentIR, rendering page PNGs along the way."""
import time
from collections import defaultdict
from pathlib import Path

import pdfplumber
import pymupdf
from PIL import Image, UnidentifiedImageError

from app.processing.ir import DocumentIR, Line, Page, build_full_text, sort_lines
from app.processing.ocr import OcrEngine

RENDER_DPI = 200
MIN_CHARS_PER_PAGE = 100  # below this, a PDF page is treated as scanned and OCR'd


class ParseError(Exception):
    """A document could not be parsed; the message is shown to the user."""


def page_image_path(pages_dir: Path, document_id: str, number: int) -> Path:
    return pages_dir / document_id / f"{number}.png"


def _check_deadline(deadline: float) -> None:
    if time.monotonic() > deadline:
        raise ParseError("Parsing timed out")


def _pdf_lines(page: pymupdf.Page) -> list[Line]:
    """Group PyMuPDF words into lines using their (block, line) numbers."""
    groups: dict[tuple[int, int], list[tuple]] = defaultdict(list)
    for w in page.get_text("words", sort=True):
        groups[(w[5], w[6])].append(w)
    lines = []
    for words in groups.values():
        words.sort(key=lambda w: w[0])
        lines.append(Line(
            text=" ".join(w[4] for w in words),
            bbox=(min(w[0] for w in words), min(w[1] for w in words),
                  max(w[2] for w in words), max(w[3] for w in words)),
        ))
    return sort_lines(lines)


def _pdf_tables(plumber_pdf, index: int, errors: list[str]) -> list[list[list[str | None]]]:
    try:
        return [t for t in plumber_pdf.pages[index].extract_tables() if t]
    except Exception as exc:  # table detection is best-effort; text is still usable
        errors.append(f"Page {index + 1}: table detection failed ({exc})")
        return []


def _ocr_page(engine: OcrEngine, image_path: Path, scale: float) -> list[Line]:
    """OCR an image; scale converts pixel coordinates to page units."""
    lines = engine.recognize(image_path)
    if scale != 1:
        lines = [ln.model_copy(update={"bbox": tuple(round(v * scale, 2) for v in ln.bbox)}) for ln in lines]
    return sort_lines(lines)


def parse_pdf(path: Path, document_id: str, pages_dir: Path, get_engine, max_pages: int,
              timeout_seconds: float) -> DocumentIR:
    deadline = time.monotonic() + timeout_seconds
    try:
        doc = pymupdf.open(path)
    except Exception as exc:  # PyMuPDF's message includes the server path, so keep ours generic
        raise ParseError("Cannot open PDF: the file is damaged or not a valid PDF") from exc
    with doc:
        if doc.needs_pass:
            raise ParseError("PDF is password protected")
        if doc.page_count == 0:
            raise ParseError("PDF has no pages")
        if doc.page_count > max_pages:
            raise ParseError(f"PDF has {doc.page_count} pages; the limit is {max_pages}")
        (pages_dir / document_id).mkdir(parents=True, exist_ok=True)
        errors: list[str] = []
        pages: list[Page] = []
        with pdfplumber.open(path) as plumber_pdf:
            for i, page in enumerate(doc):
                _check_deadline(deadline)
                img_path = page_image_path(pages_dir, document_id, i + 1)
                page.get_pixmap(dpi=RENDER_DPI).save(img_path)
                lines = _pdf_lines(page)
                ir_page = Page(number=i + 1, width=page.rect.width, height=page.rect.height,
                               lines=lines, tables=_pdf_tables(plumber_pdf, i, errors))
                if sum(len(ln.text) for ln in lines) < MIN_CHARS_PER_PAGE:
                    ocr_lines = _ocr_page(get_engine(), img_path, scale=72 / RENDER_DPI)
                    if ocr_lines:
                        ir_page.lines, ir_page.method = ocr_lines, "ocr"
                pages.append(ir_page)
    methods = {p.method for p in pages}
    return DocumentIR(pages=pages, full_text=build_full_text(pages),
                      method=methods.pop() if len(methods) == 1 else "mixed", errors=errors)


def parse_image(path: Path, document_id: str, pages_dir: Path, get_engine) -> DocumentIR:
    try:
        with Image.open(path) as img:
            img.load()
            rgb = img.convert("RGB")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise ParseError("Cannot read image: the file is damaged or too large") from exc
    (pages_dir / document_id).mkdir(parents=True, exist_ok=True)
    img_path = page_image_path(pages_dir, document_id, 1)
    rgb.save(img_path, format="PNG")
    page = Page(number=1, width=rgb.width, height=rgb.height, method="ocr",
                lines=_ocr_page(get_engine(), img_path, scale=1))
    return DocumentIR(pages=[page], full_text=build_full_text([page]), method="ocr")


def parse_document(path: Path, mime_type: str, document_id: str, pages_dir: Path, get_engine,
                   max_pages: int, timeout_seconds: float) -> DocumentIR:
    """get_engine is a function returning an OcrEngine, so OCR only loads when actually needed."""
    if not path.is_file():
        raise ParseError("Stored file is missing on disk")
    if mime_type == "application/pdf":
        ir = parse_pdf(path, document_id, pages_dir, get_engine, max_pages, timeout_seconds)
    else:
        ir = parse_image(path, document_id, pages_dir, get_engine)
    if not ir.full_text.strip():
        raise ParseError("No text found in the document (blank page or unreadable scan)")
    return ir
