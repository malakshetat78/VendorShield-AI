"""Upload validation, text extraction and document storage."""
from __future__ import annotations

import hashlib
import io
import logging
import re
import uuid

from pypdf import PdfReader
from pypdf.errors import PyPdfError
from pypdf.generic import DictionaryObject, IndirectObject
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError
from app.models import Document
from app.models.enums import DocumentType, ExtractionStatus
from app.storage.factory import get_storage

log = logging.getLogger("vendorshield.documents")
logging.getLogger("pypdf").setLevel(logging.ERROR)
MAX_TEXT_PER_PAGE = 20_000
_ACTIVE = {"/JavaScript", "/Launch", "/ImportData", "/SubmitForm"}


def clean_filename(name: str | None) -> str:
    """Display name only. It is never used to build a path."""
    base = re.split(r"[\\/]", name or "")[-1]
    base = re.sub(r"[\x00-\x1f\x7f\u202a-\u202e\u2066-\u2069\"<>|:*?;]", "", base).strip(" .")
    if len(base) > 150:
        base = base[:140] + ".pdf"
    return base


def reject(code: str, message: str, status: int = 400) -> AppError:
    return AppError(status, code, message)


def _resolve(obj):
    return obj.get_object() if isinstance(obj, IndirectObject) else obj


def _has_active_content(reader: PdfReader) -> bool:
    root = _resolve(reader.trailer["/Root"])
    names = _resolve(root.get("/Names"))
    if isinstance(names, DictionaryObject) and "/JavaScript" in names:
        return True

    def active(action) -> bool:
        action = _resolve(action)
        return isinstance(action, DictionaryObject) and action.get("/S") in _ACTIVE

    def any_active(aa) -> bool:
        aa = _resolve(aa)
        return isinstance(aa, DictionaryObject) and any(active(v) for v in aa.values())

    if active(root.get("/OpenAction")) or any_active(root.get("/AA")):
        return True
    for page in reader.pages:
        if any_active(page.get("/AA")):
            return True
        for annot in _resolve(page.get("/Annots")) or []:
            a = _resolve(annot)
            if isinstance(a, DictionaryObject) and (active(a.get("/A")) or any_active(a.get("/AA"))):
                return True
    return False


def inspect_pdf(data: bytes) -> tuple[list[str], ExtractionStatus]:
    try:
        reader = PdfReader(io.BytesIO(data), strict=False)
        if reader.is_encrypted:
            raise reject("pdf_encrypted", "This PDF is password protected. Upload an unprotected copy.")
        count = len(reader.pages)
        if count == 0:
            raise reject("pdf_invalid", "This PDF has no pages.")
        if count > get_settings().max_pdf_pages:
            raise reject("pdf_too_long", f"This PDF has more than {get_settings().max_pdf_pages} pages.")
        if _has_active_content(reader):
            raise reject("pdf_active_content", "This PDF contains scripts or automatic actions. Export a plain copy and upload that.")
    except AppError:
        raise
    except (PyPdfError, ValueError, KeyError, TypeError, AttributeError, RecursionError, OSError, IndexError) as exc:
        raise reject("pdf_invalid", "This file is not a readable PDF.") from exc
    pages, failed = [], False
    for page in reader.pages:
        try:
            text = page.extract_text() or ""
        except Exception as exc:  # malformed content streams raise many different types
            log.warning("text extraction failed: %s", type(exc).__name__)
            text, failed = "", True
        pages.append(text.replace("\x00", "").encode("utf-8", "ignore").decode()[:MAX_TEXT_PER_PAGE])
    if any(p.strip() for p in pages):
        return pages, ExtractionStatus.extracted
    return pages, ExtractionStatus.failed if failed else ExtractionStatus.no_text


def store_document(db: Session, *, vendor_id: str, user_id: str | None, filename: str | None, content_type: str | None,
                   data: bytes, document_type: DocumentType) -> Document:
    s = get_settings()
    name = clean_filename(filename)
    if not name.lower().endswith(".pdf") or len(name) < 5:
        raise reject("file_type_not_allowed", "Only PDF files can be uploaded.", 415)
    if (content_type or "").split(";")[0].strip().lower() != "application/pdf":
        raise reject("file_type_not_allowed", "The file was not sent as a PDF.", 415)
    if not data:
        raise reject("file_empty", "The file is empty.")
    if len(data) > s.max_upload_bytes:
        raise reject("file_too_large", f"The file is larger than the {s.max_upload_mb} MB limit.", 413)
    if not data.startswith(b"%PDF-"):
        raise reject("file_type_not_allowed", "The file content is not a PDF.", 415)
    pages, status = inspect_pdf(data)
    key = f"vendors/{vendor_id}/documents/{uuid.uuid4().hex}.pdf"
    get_storage().save(key, data, "application/pdf")
    doc = Document(vendor_id=vendor_id, uploaded_by_id=user_id, document_type=document_type, original_filename=name,
                   storage_key=key, content_type="application/pdf", size_bytes=len(data),
                   sha256=hashlib.sha256(data).hexdigest(), page_count=len(pages), extraction_status=status,
                   extracted_pages=pages)
    db.add(doc)
    db.flush()
    return doc
