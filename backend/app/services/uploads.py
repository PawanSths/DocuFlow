"""Safe upload handling: type allow-list, size cap, magic-byte check, SHA-256 duplicate check."""
import hashlib
import os
import uuid
from pathlib import Path

import puremagic
from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.errors import ApiError
from app.config import get_settings
from app.db.models import Document

ALLOWED_TYPES = {"pdf": "application/pdf", "png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg"}
CHUNK = 1024 * 1024


def _extension(filename: str | None) -> str:
    ext = Path(filename or "").suffix.lower().lstrip(".")
    if ext not in ALLOWED_TYPES:
        raise ApiError(415, "UNSUPPORTED_FILE_TYPE", "Only PDF, PNG and JPG files are allowed", {"extension": ext})
    return ext


def _sniff(head: bytes) -> str | None:
    try:
        return puremagic.from_string(head, mime=True) or None
    except puremagic.PureError:
        return None


def _stream_to_temp(file: UploadFile, temp_path: Path, max_bytes: int) -> tuple[str, int, bytes]:
    digest, size, head = hashlib.sha256(), 0, b""
    with temp_path.open("wb") as out:
        while chunk := file.file.read(CHUNK):
            size += len(chunk)
            if size > max_bytes:
                raise ApiError(413, "FILE_TOO_LARGE", f"File exceeds {max_bytes // (1024 * 1024)} MB limit")
            if len(head) < 2048:
                head += chunk[: 2048 - len(head)]
            digest.update(chunk)
            out.write(chunk)
    return digest.hexdigest(), size, head


def save_upload(db: Session, file: UploadFile) -> Document:
    settings = get_settings()
    ext = _extension(file.filename)
    settings.documents_dir.mkdir(parents=True, exist_ok=True)
    temp_path = settings.documents_dir / f".upload-{uuid.uuid4()}.tmp"
    try:
        sha256, size, head = _stream_to_temp(file, temp_path, settings.max_upload_mb * 1024 * 1024)
        if size == 0:
            raise ApiError(400, "EMPTY_FILE", "The uploaded file is empty")
        detected = _sniff(head)
        if detected != ALLOWED_TYPES[ext]:
            raise ApiError(415, "FILE_TYPE_MISMATCH", "File contents do not match its extension",
                           {"extension": ext, "detected": detected})
        existing = db.scalar(select(Document).where(Document.sha256 == sha256))
        if existing:
            raise ApiError(409, "DUPLICATE_DOCUMENT", "This file was already uploaded", {"existing_id": existing.id})

        doc = Document(
            original_filename=Path(file.filename or "upload").name[:255],
            stored_path="", mime_type=ALLOWED_TYPES[ext], size_bytes=size, sha256=sha256,
        )
        doc.id = str(uuid.uuid4())
        doc.stored_path = f"documents/{doc.id}.{ext}"
        os.replace(temp_path, settings.storage_dir / doc.stored_path)
        db.add(doc)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            (settings.storage_dir / doc.stored_path).unlink(missing_ok=True)
            existing = db.scalar(select(Document).where(Document.sha256 == sha256))
            raise ApiError(409, "DUPLICATE_DOCUMENT", "This file was already uploaded",
                           {"existing_id": existing.id if existing else None})
        db.refresh(doc)
        return doc
    finally:
        temp_path.unlink(missing_ok=True)
