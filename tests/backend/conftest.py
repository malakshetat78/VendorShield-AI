"""Each test gets an empty database and its own storage folder. No network, no AWS."""
from __future__ import annotations

import io
import os
import tempfile

_TMP = tempfile.mkdtemp(prefix="vendorshield-tests-")
# Set before the app is imported. TEST_DATABASE_URL lets the same suite run on PostgreSQL.
os.environ.update(ENVIRONMENT="test", SECRET_KEY="test-only-secret-key-that-is-long-enough", AI_PROVIDER="mock", STORAGE_BACKEND="local",
                  DATABASE_URL=os.environ.get("TEST_DATABASE_URL", f"sqlite:///{_TMP}/test.db"), LOCAL_STORAGE_DIR=f"{_TMP}/storage",
                  MAX_UPLOAD_MB="1", AUTH_RATE_LIMIT="5", ALLOW_REGISTRATION="true", COOKIE_SECURE="false", CORS_ORIGINS="http://localhost:5173")

import pytest
from argon2 import PasswordHasher
from fastapi.testclient import TestClient
from reportlab.pdfgen import canvas
from sqlalchemy import select

from app.core import security
from app.core.database import SessionLocal, engine
from app.core.ratelimit import limiter
from app.core.security import hash_password
from app.main import app
from app.models import Base, Question, User, Vendor
from app.models.enums import Role
from app.services.reference_data import ensure_reference_data

security._hasher = PasswordHasher(time_cost=1, memory_cost=1024)  # cheap hashing keeps the suite fast
PASSWORD = "Correct-Horse-42"
PASSWORD_HASH = hash_password(PASSWORD)
API = "/api/v1"


def make_pdf(*lines: str) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    y = 780
    for line in lines or ("Empty policy.",):
        c.drawString(40, y, line)
        y -= 30
    c.save()
    return buf.getvalue()


@pytest.fixture
def db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    limiter.reset()
    with SessionLocal() as session:
        ensure_reference_data(session)
        yield session
    app.dependency_overrides.clear()


class Client(TestClient):
    """Signs in like the browser does: cookie plus CSRF header."""

    def login(self, email: str, password: str = PASSWORD):
        r = self.post(f"{API}/auth/login", json={"email": email, "password": password})
        if r.status_code == 200:
            self.headers["X-CSRF-Token"] = r.json()["csrf_token"]
        return r


@pytest.fixture
def world(db):
    """One admin, one analyst and two separate vendors, A and B."""
    a = Vendor(company_name="Vendor A", contact_person="Ann", email="a@a.example", industry="Software")
    b = Vendor(company_name="Vendor B", contact_person="Bob", email="b@b.example", industry="Logistics")
    db.add_all([a, b])
    db.flush()
    for email, role, vid in (("admin@x.example", Role.admin, None), ("analyst@x.example", Role.analyst, None),
                             ("a@a.example", Role.vendor, a.id), ("b@b.example", Role.vendor, b.id)):
        db.add(User(email=email, full_name=email.split("@")[0].title() + " User", role=role, vendor_id=vid, password_hash=PASSWORD_HASH))
    db.commit()

    class W:
        vendor_a, vendor_b = a.id, b.id
        anon = Client(app, raise_server_exceptions=False)

        @staticmethod
        def client(email: str) -> Client:
            c = Client(app, raise_server_exceptions=False)
            assert c.login(email).status_code == 200
            return c

    w = W()
    w.admin, w.analyst, w.a, w.b = (w.client(e) for e in ("admin@x.example", "analyst@x.example", "a@a.example", "b@b.example"))
    return w


def question_ids(db) -> list[str]:
    return list(db.scalars(select(Question.id).order_by(Question.position)))


def upload(client, data: bytes | None = None, name="Policy.pdf", mime="application/pdf", kind="security_policy"):
    return client.post(f"{API}/documents", files={"file": (name, make_pdf() if data is None else data, mime)}, data={"document_type": kind})


def submitted_assessment(w, db, client=None, vendor_id=None, answer="yes") -> str:
    aid = w.admin.post(f"{API}/assessments", json={"vendor_id": vendor_id or w.vendor_a}).json()["id"]
    client = client or w.a
    r = client.put(f"{API}/assessments/{aid}/answers", json={"answers": [{"question_id": q, "answer": answer} for q in question_ids(db)]})
    assert r.status_code == 200, r.text
    assert client.post(f"{API}/assessments/{aid}/submit").status_code == 200
    return aid


def completed_assessment(w, db, **kw) -> str:
    aid = submitted_assessment(w, db, **kw)
    r = w.analyst.post(f"{API}/assessments/{aid}/analyze")
    assert r.status_code == 200, r.text
    w.analyst.post(f"{API}/assessments/{aid}/controls/confirm-remaining")
    for f in r.json()["findings"]:
        w.analyst.patch(f"{API}/assessments/{aid}/findings/{f['id']}", json={"review_status": "approved"})
    r = w.analyst.post(f"{API}/assessments/{aid}/complete", json={"summary": "Reviewed."})
    assert r.status_code == 200, r.text
    return aid
