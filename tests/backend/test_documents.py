import io

import pytest
from conftest import API, make_pdf, submitted_assessment, upload
from pypdf import PdfReader, PdfWriter
from pypdf.generic import DictionaryObject, NameObject, TextStringObject
from sqlalchemy import select

from app.core.config import get_settings
from app.models import AuditLog, Document
from app.storage.base import ObjectNotFound, StorageError
from app.storage.local import LocalStorage


def pdf_with(change) -> bytes:
    w = PdfWriter(clone_from=PdfReader(io.BytesIO(make_pdf("Hello there"))))
    change(w)
    out = io.BytesIO()
    w.write(out)
    return out.getvalue()


def add_script(w: PdfWriter) -> None:
    w.root_object[NameObject("/OpenAction")] = DictionaryObject(
        {NameObject("/S"): NameObject("/JavaScript"), NameObject("/JS"): TextStringObject("app.alert(1)")})


@pytest.mark.parametrize("name,mime,data,status,code", [
    ("policy.exe", "application/pdf", None, 415, "file_type_not_allowed"),
    ("policy.pdf.html", "application/pdf", None, 415, "file_type_not_allowed"),
    ("policy.pdf", "text/html", None, 415, "file_type_not_allowed"),
    ("policy.pdf", "application/pdf", b"<script>alert(1)</script>", 415, "file_type_not_allowed"),
    ("policy.pdf", "application/pdf", b"MZ\x90\x00%PDF-1.4", 415, "file_type_not_allowed"),
    ("policy.pdf", "application/pdf", b"%PDF-1.7 but nothing else", 400, "pdf_invalid"),
    ("policy.pdf", "application/pdf", b"", 400, "file_empty"),
    ("policy.pdf", "application/pdf", b"%PDF-" + b"0" * (1024 * 1024 + 1), 413, "file_too_large"),
    ("policy.pdf", "application/pdf", b"%PDF-" + b"0" * (3 * 1024 * 1024), 413, "file_too_large"),
])
def test_invalid_uploads_are_refused(world, db, name, mime, data, status, code):
    r = upload(world.a, data, name, mime)
    assert (r.status_code, r.json()["error"]["code"]) == (status, code)
    assert db.scalar(select(Document)) is None


def test_encrypted_and_scripted_pdfs_are_refused(world):
    assert upload(world.a, pdf_with(lambda w: w.encrypt("secret"))).json()["error"]["code"] == "pdf_encrypted"
    assert upload(world.a, pdf_with(add_script)).json()["error"]["code"] == "pdf_active_content"


def test_upload_download_and_preview(world, db):
    data = make_pdf("Multi-factor authentication is enforced for every account.")
    d = upload(world.a, data, "../../etc/My <Policy>.pdf").json()
    assert d["original_filename"] == "My Policy.pdf" and d["page_count"] == 1 and d["extraction_status"] == "extracted"
    row = db.get(Document, d["id"])
    assert "Policy" not in row.storage_key and row.storage_key.startswith(f"vendors/{world.vendor_a}/")
    for who in (world.a, world.admin, world.analyst):
        r = who.get(f"{API}/documents/{d['id']}/content")
        assert r.content == data and r.headers["content-disposition"].startswith("attachment") and r.headers["x-content-type-options"] == "nosniff"
    assert world.a.get(f"{API}/documents/{d['id']}/content?disposition=inline").headers["content-disposition"].startswith("inline")
    actions = set(db.scalars(select(AuditLog.action)))
    assert {"document.uploaded", "document.downloaded", "document.previewed"} <= actions


def test_unicode_filename_survives(world):
    d = upload(world.a, name="سياسة الأمن.pdf").json()
    assert d["original_filename"] == "سياسة الأمن.pdf"
    assert "filename*=UTF-8''%D8" in world.a.get(f"{API}/documents/{d['id']}/content").headers["content-disposition"]


def test_documents_are_locked_during_review(world, db):
    d = upload(world.a).json()["id"]
    submitted_assessment(world, db)
    assert world.a.delete(f"{API}/documents/{d}").status_code == 409


def test_delete_removes_record_and_file(world, db):
    d = upload(world.a).json()["id"]
    key = db.get(Document, d).storage_key
    assert world.a.delete(f"{API}/documents/{d}").status_code == 204
    assert world.a.get(f"{API}/documents/{d}").status_code == 404
    with pytest.raises(ObjectNotFound):
        LocalStorage(get_settings().local_storage_dir).read(key)


@pytest.mark.parametrize("key", ["../secret.pdf", "/etc/passwd", "a/../../b.pdf", "a\\..\\b.pdf", "a/b.txt", "", "a//b.pdf", "a/.pdf"])
def test_local_storage_refuses_unsafe_keys(tmp_path, key):
    s = LocalStorage(str(tmp_path / "root"))
    for op in (lambda: s.read(key), lambda: s.save(key, b"x", ""), lambda: s.delete(key)):
        with pytest.raises(StorageError):
            op()
