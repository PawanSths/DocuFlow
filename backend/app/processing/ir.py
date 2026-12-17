"""DocumentIR: one common shape for a parsed document, whether it came from PDF text or OCR.

Coordinates (bbox = [x0, y0, x1, y1], origin top-left) use the same unit as the page's
width/height: PDF points for PDFs, pixels for uploaded images.
"""
from typing import Literal

from pydantic import BaseModel, Field

BBox = tuple[float, float, float, float]


class Line(BaseModel):
    text: str
    bbox: BBox
    confidence: float | None = None  # OCR score 0..1; None for digital PDF text


class Page(BaseModel):
    number: int  # 1-based
    width: float
    height: float
    lines: list[Line] = Field(default_factory=list)
    tables: list[list[list[str | None]]] = Field(default_factory=list)  # table -> rows -> cells
    method: Literal["pdf_text", "ocr"] = "pdf_text"


class DocumentIR(BaseModel):
    pages: list[Page]
    full_text: str
    method: Literal["pdf_text", "ocr", "mixed"]
    errors: list[str] = Field(default_factory=list)


def sort_lines(lines: list[Line]) -> list[Line]:
    """Reading order: top to bottom, then left to right (lines within ~3 units count as one row)."""
    return sorted(lines, key=lambda ln: (round(ln.bbox[1] / 3), ln.bbox[0]))


def build_full_text(pages: list[Page]) -> str:
    return "\n\n".join("\n".join(ln.text for ln in p.lines) for p in pages)
