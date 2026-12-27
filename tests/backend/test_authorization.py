"""Role checks and vendor isolation."""
import pytest
from conftest import API, completed_assessment, question_ids, submitted_assessment, upload
from sqlalchemy import select

from app.main import app
from app.models import AuditLog

X = "00000000-0000-0000-0000-000000000000"
ADMIN_ONLY = [("get", "/users"), ("post", "/users"), ("patch", f"/users/{X}"), ("post", "/vendors"), ("patch", f"/vendors/{X}"), ("delete", f"/vendors/{X}"),
              ("post", "/assessments"), ("get", "/audit-logs"), ("put", "/settings/scoring"), ("post", f"/questionnaires/{X}/questions"),
              ("patch", f"/questionnaires/{X}/questions/{X}")]
STAFF_ONLY = [("get", "/vendors"), ("get", f"/vendors/{X}"), ("get", "/dashboard"), ("get", "/comparison"), ("get", "/settings/scoring"), ("post", "/scoring/preview"),
              ("get", "/questionnaires"), ("get", f"/questionnaires/{X}"), ("post", f"/reports/assessments/{X}"), ("get", f"/assessments/{X}/score"),
              ("post", f"/assessments/{X}/release")]
ANALYST_ONLY = [("post", f"/assessments/{X}/analyze"), ("post", f"/assessments/{X}/complete"), ("post", f"/assessments/{X}/return"),
                ("patch", f"/assessments/{X}/controls/{X}"), ("post", f"/assessments/{X}/controls/confirm-remaining"), ("patch", f"/assessments/{X}/findings/{X}")]
VENDOR_ONLY = [("get", "/vendors/me"), ("patch", "/vendors/me"), ("put", f"/assessments/{X}/answers"), ("post", f"/assessments/{X}/submit"), ("post", "/documents"),
               ("delete", f"/documents/{X}"), ("get", "/dashboard/vendor")]
SHARED = [("get", "/assessments"), ("get", f"/assessments/{X}"), ("get", f"/assessments/{X}/results"), ("get", "/documents"), ("get", f"/documents/{X}"),
          ("get", f"/documents/{X}/content"), ("get", "/reports"), ("get", f"/reports/{X}"), ("get", f"/reports/{X}/pdf")]
OPEN = {("post", "/auth/login"), ("post", "/auth/token"), ("post", "/auth/register"), ("get", "/health")}


def call(client, method, path):
    return client.request(method.upper(), API + path)


@pytest.mark.parametrize("method,path", ADMIN_ONLY + STAFF_ONLY + ANALYST_ONLY)
def test_vendor_is_refused(world, method, path):
    assert call(world.a, method, path).status_code == 403


@pytest.mark.parametrize("method,path", ADMIN_ONLY + VENDOR_ONLY)
def test_analyst_is_refused(world, method, path):
    assert call(world.analyst, method, path).status_code == 403


@pytest.mark.parametrize("method,path", ANALYST_ONLY + VENDOR_ONLY)
def test_admin_is_refused(world, method, path):
    assert call(world.admin, method, path).status_code == 403


def test_every_route_needs_a_session_and_is_covered_here(world):
    """Fails when somebody adds an endpoint without listing it in one of the tables above."""
    listed = {(m, p.replace(X, "{}")) for m, p in ADMIN_ONLY + STAFF_ONLY + ANALYST_ONLY + VENDOR_ONLY + SHARED}
    import re
    for path, ops in app.openapi()["paths"].items():
        for method in ops:
            short = path.removeprefix(API)
            if (method, short) in OPEN:
                continue
            assert call(world.anon, method, re.sub(r"\{\w+\}", X, short)).status_code == 401, (method, path)
            if not short.startswith("/auth"):
                assert (method, re.sub(r"\{\w+\}", "{}", short)) in listed, f"{method} {path} is not in the role tables"


def test_role_denials_are_audited(world, db):
    world.a.get(f"{API}/users")
    row = db.scalar(select(AuditLog).where(AuditLog.action == "access.denied"))
    assert row.user_email == "a@a.example" and row.outcome == "denied"


@pytest.fixture
def b_records(world, db):
    """Vendor B has a document, and a completed assessment whose results are shared with B."""
    doc = upload(world.b).json()["id"]
    aid = completed_assessment(world, db, client=world.b, vendor_id=world.vendor_b)
    world.admin.post(f"{API}/assessments/{aid}/release", json={"released": True})
    rid = world.b.get(f"{API}/reports").json()[0]["id"]
    return {"doc": doc, "aid": aid, "rid": rid}


def test_vendor_cannot_reach_another_vendors_records_by_id(world, db, b_records):
    d, a, r = b_records["doc"], b_records["aid"], b_records["rid"]
    paths = [f"/documents/{d}", f"/documents/{d}/content", f"/documents/{d}/content?disposition=inline", f"/assessments/{a}", f"/assessments/{a}/results",
             f"/reports/{r}", f"/reports/{r}/pdf"]
    for p in paths:
        assert world.b.get(API + p).status_code == 200, p  # the owner can
        other, missing = world.a.get(API + p), world.a.get(API + p.replace(d, X).replace(a, X).replace(r, X))
        assert other.status_code == 404 and other.json() == missing.json(), p  # and A cannot even tell that it exists
    denied = db.scalars(select(AuditLog).where(AuditLog.action == "access.denied", AuditLog.user_email == "a@a.example")).all()
    assert len(denied) == len(paths)


def test_vendor_cannot_change_another_vendors_records(world, db, b_records):
    aid = world.admin.post(f"{API}/assessments", json={"vendor_id": world.vendor_b}).json()["id"]
    q = question_ids(db)[0]
    assert world.a.put(f"{API}/assessments/{aid}/answers", json={"answers": [{"question_id": q, "answer": "no"}]}).status_code == 404
    assert world.a.post(f"{API}/assessments/{aid}/submit").status_code == 404
    assert world.a.delete(f"{API}/documents/{b_records['doc']}").status_code == 404
    assert world.b.get(f"{API}/documents/{b_records['doc']}").status_code == 200
    assert world.b.get(f"{API}/assessments/{aid}").json()["progress"]["answered"] == 0


def test_lists_never_mix_vendors(world, b_records):
    for path in ("/documents", "/assessments", "/reports"):
        assert world.b.get(API + path).json() and world.a.get(API + path).json() == []
    for path in ("/documents", "/assessments"):
        assert world.a.get(f"{API}{path}?vendor_id={world.vendor_b}").status_code == 404


def test_upload_ignores_a_vendor_id_sent_by_the_client(world):
    from conftest import make_pdf
    r = world.a.post(f"{API}/documents", files={"file": ("x.pdf", make_pdf(), "application/pdf")}, data={"document_type": "other", "vendor_id": world.vendor_b})
    assert r.json()["vendor_id"] == world.vendor_a


def test_vendor_cannot_edit_its_own_risk_fields(world):
    assert world.a.patch(f"{API}/vendors/me", json={"criticality": "low"}).status_code == 422
    assert "criticality" not in world.a.get(f"{API}/vendors/me").json()


def test_vendor_sees_results_only_after_release(world, db):
    aid = submitted_assessment(world, db)
    assert world.a.get(f"{API}/assessments/{aid}/results").status_code == 403
    world.analyst.post(f"{API}/assessments/{aid}/analyze")
    assert world.a.get(f"{API}/assessments/{aid}").json()["rating"] is None
    world.analyst.post(f"{API}/assessments/{aid}/controls/confirm-remaining")
    findings = world.analyst.get(f"{API}/assessments/{aid}/results").json()["findings"]
    for i, f in enumerate(findings):
        world.analyst.patch(f"{API}/assessments/{aid}/findings/{f['id']}", json={"review_status": "rejected" if i == 0 else "approved", "note": "internal remark"})
    world.analyst.post(f"{API}/assessments/{aid}/complete", json={})
    rid = world.analyst.get(f"{API}/reports").json()[0]["id"]
    assert world.a.get(f"{API}/reports/{rid}/pdf").status_code == 403
    assert world.a.get(f"{API}/reports").json() == []
    world.analyst.post(f"{API}/assessments/{aid}/release", json={"released": True})
    r = world.a.get(f"{API}/assessments/{aid}/results")
    assert r.status_code == 200 and len(r.json()["findings"]) == len(findings) - 1
    assert "internal remark" not in r.text and r.json()["runs"] == []
    assert world.a.get(f"{API}/reports/{rid}/pdf").status_code == 200
