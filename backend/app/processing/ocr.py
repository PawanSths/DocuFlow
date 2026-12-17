"""OCR behind a small interface. Only the RapidOCR adapter is implemented."""
import threading
from pathlib import Path
from typing import Protocol

from app.processing.ir import Line


class OcrEngine(Protocol):
    name: str

    def recognize(self, image_path: Path) -> list[Line]:
        """Return text lines with pixel bboxes and per-line confidence."""
        ...


class RapidOcrEngine:
    name = "rapidocr"

    def __init__(self) -> None:
        from rapidocr import RapidOCR  # imported lazily: model loading takes a few seconds

        self._engine = RapidOCR()

    def recognize(self, image_path: Path) -> list[Line]:
        result = self._engine(str(image_path))
        if result.boxes is None or result.txts is None:
            return []
        lines = []
        for box, text, score in zip(result.boxes, result.txts, result.scores):
            xs, ys = [float(p[0]) for p in box], [float(p[1]) for p in box]
            if text.strip():
                lines.append(Line(text=text.strip(), bbox=(min(xs), min(ys), max(xs), max(ys)),
                                  confidence=round(float(score), 4)))
        return lines


_engine: OcrEngine | None = None
_lock = threading.Lock()


def get_ocr_engine() -> OcrEngine:
    global _engine
    with _lock:
        if _engine is None:
            _engine = RapidOcrEngine()
        return _engine
