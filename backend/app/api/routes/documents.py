from __future__ import annotations

from typing import Annotated, Literal
from urllib.parse import quote

from fastapi import APIRouter, File, Form, Response, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import joinedload

from app.api.deps import Actor, AnyUser, VendorUser
from app.core.config import get_settings
from app.core.errors import AppError, conflict, not_found
from app.models import Assessment, Document
from app.models.enums import AssessmentStatus as St, DocumentType
from app.schemas import DocumentOut
from app.services.documents import store_document
from app.storage.base import ObjectNotFound, StorageError
from app.storage.factory import get_storage

router = APIRouter(prefix="/documents", tags=["Documents"])


def _out(d: Document) -> DocumentOut:
    out = DocumentOut.model_validate(d)
    out.vendor_name = d.vendor.company_name
    return out


def _get(actor: Actor, document_id: str) -> Document:
    d = actor.db.get(Document, document_id)
    if d is None:
        raise not_found("Document")
    actor.assert_vendor_scope(d.vendor_id, "Document", document_id)
    return d


def pdf_response(key: str, filename: str, disposition: str) -> Response:
    try:
        data = get_storage().read(key)
    except ObjectNotFound as exc:
        raise not_found("File") from exc
    except StorageError as exc:
        raise AppError(502, "storage_unavailable", "The file store is not available right now") from exc
    ascii_name = filename.encode("ascii", "ignore").decode().replace('"', "").replace("\\", "") or "document.pdf"
    return Response(data, media_type="application/pdf", headers={
        "Content-Disposition": f"{disposition}; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(filename)}"})


@router.get("", response_model=list[DocumentOut])
def list_documents(actor: AnyUser, vendor_id: str | None = None):
    q = select(Document).options(joinedload(Document.vendor)).order_by(Document.created_at.desc())
    if actor.is_vendor:
        if vendor_id:
            actor.assert_vendor_scope(vendor_id, "Vendor", vendor_id)
        vendor_id = actor.user.vendor_id
    return [_out(d) for d in actor.db.scalars(q.where(Document.vendor_id == vendor_id) if vendor_id else q)]


@router.post("", response_model=DocumentOut, status_code=201)
def upload(actor: VendorUser, document_type: Annotated[DocumentType, Form()], file: Annotated[UploadFile, File()]):
    """PDF only. The document is always filed under the signed-in user's own company."""
    data = file.file.read(get_settings().max_upload_bytes + 1)
    try:
        d = store_document(actor.db, vendor_id=actor.user.vendor_id, user_id=actor.user.id, filename=file.filename,
                           content_type=file.content_type, data=data, document_type=document_type)
    except AppError as exc:
        actor.db.rollback()
        actor.audit("document.upload_rejected", outcome="failure", entity_type="document", vendor_id=actor.user.vendor_id, summary=exc.message)
        actor.db.commit()
        raise
    except StorageError as exc:
        raise AppError(502, "storage_unavailable", "The file store is not available right now") from exc
    actor.audit("document.uploaded", entity_type="document", entity_id=d.id, vendor_id=d.vendor_id, summary=f"Uploaded {d.original_filename}")
    actor.db.commit()
    return _out(d)


@router.get("/{document_id}", response_model=DocumentOut)
def get_document(document_id: str, actor: AnyUser):
    return _out(_get(actor, document_id))


@router.get("/{document_id}/content", response_class=Response, responses={200: {"content": {"application/pdf": {}}}})
def download(document_id: str, actor: AnyUser, disposition: Literal["attachment", "inline"] = "attachment"):
    """Downloads the file, or previews it with disposition=inline."""
    d = _get(actor, document_id)
    response = pdf_response(d.storage_key, d.original_filename, disposition)
    verb, action = ("Previewed", "document.previewed") if disposition == "inline" else ("Downloaded", "document.downloaded")
    actor.audit(action, entity_type="document", entity_id=d.id, vendor_id=d.vendor_id, summary=f"{verb} {d.original_filename}")
    actor.db.commit()
    return response


@router.delete("/{document_id}", status_code=204)
def delete_document(document_id: str, actor: VendorUser):
    d = _get(actor, document_id)
    if actor.db.scalar(select(Assessment.id).where(Assessment.vendor_id == d.vendor_id, Assessment.status.in_((St.submitted, St.under_review)))):
        raise conflict("Documents cannot be removed while an assessment is being reviewed", "document_locked")
    key = d.storage_key
    actor.audit("document.deleted", entity_type="document", entity_id=d.id, vendor_id=d.vendor_id, summary=f"Deleted {d.original_filename}")
    actor.db.delete(d)
    actor.db.commit()
    try:
        get_storage().delete(key)
    except StorageError:
        pass  # the record is gone, so the orphaned file can no longer be reached
    return Response(status_code=204)
