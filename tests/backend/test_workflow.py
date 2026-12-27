"""Vendors, questionnaires, review, reports, dashboard, settings and API behaviour."""
import io

import pytest
from conftest import API, completed_assessment, make_pdf, question_ids, submitted_assessment, upload
from pypdf import PdfReader
from sqlalchemy import select

from app.models import AuditLog

V = {"company_name": "Fresh Co", "contact_person": "Fay Fresh", "email": "fay@fresh.example", "industry": "Retail", "website": "https://fresh.example",
     "criticality": "high", "data_access_level": "confidential"}


def test_vendor_create_edit_search_and_delete(world, db):
    v = world.admin.post(f"{API}/vendors", json=V)
    assert v.status_code == 201 and v.json()["assessment_status"] == "not_assessed"
    vid = v.json()["id"]
    assert world.admin.post(f"{API}/vendors", json=V | {"company_name": "FRESH CO"}).status_code == 409
    assert world.admin.patch(f"{API}/vendors/{vid}", json={"criticality": "low"}).json()["criticality"] == "low"
    assert world.analyst.get(f"{API}/vendors?search=fresh").json()["total"] == 1
    assert world.analyst.get(f"{API}/vendors", params={"search": "%"}).json()["total"] == 0
    assert world.analyst.get(f"{API}/vendors", params={"search": "' OR 1=1 --"}).json()["total"] == 0
    assert world.admin.delete(f"{API}/vendors/{vid}").status_code == 204
    assert world.admin.delete(f"{API}/vendors/{world.vendor_a}").json()["error"]["code"] == "vendor_has_records"
    assert {"vendor.created", "vendor.updated", "vendor.deleted"} <= set(db.scalars(select(AuditLog.action)))


@pytest.mark.parametrize("change", [{"website": "javascript:alert(1)"}, {"email": "x"}, {"criticality": "extreme"}, {"company_name": " "}, {"unknown": 1}, {"company_name": "x" * 500}])
def test_vendor_validation(world, change):
    r = world.admin.post(f"{API}/vendors", json=V | change)
    assert r.status_code == 422 and r.json()["error"]["code"] == "validation_error" and r.json()["error"]["details"]


def test_questionnaire_save_progress_and_submit(world, db):
    aid = world.admin.post(f"{API}/assessments", json={"vendor_id": world.vendor_a}).json()["id"]
    assert world.admin.post(f"{API}/assessments", json={"vendor_id": world.vendor_a}).json()["error"]["code"] == "assessment_open"
    ids, url = question_ids(db), f"{API}/assessments/{aid}"
    r = world.a.put(f"{url}/answers", json={"answers": [{"question_id": i, "answer": "yes", "comment": "note"} for i in ids[:11]]}).json()
    assert r["progress"] == {"answered": 11, "total": 22, "percent": 50} and r["status"] == "in_progress"
    assert world.a.get(url).json()["answers"][0]["comment"] == "note"
    r = world.a.post(f"{url}/submit")
    assert r.status_code == 422 and len(r.json()["error"]["details"]) == 11
    assert world.a.put(f"{url}/answers", json={"answers": [{"question_id": ids[0], "answer": "maybe"}]}).status_code == 422
    assert world.a.put(f"{url}/answers", json={"answers": [{"question_id": "nope", "answer": "yes"}]}).status_code == 400
    assert world.a.put(f"{url}/answers", json={"answers": [{"question_id": ids[0], "answer": None}]}).json()["progress"]["answered"] == 10
    world.a.put(f"{url}/answers", json={"answers": [{"question_id": i, "answer": "no"} for i in ids]})
    assert world.a.post(f"{url}/submit").json()["status"] == "submitted"
    assert world.a.post(f"{url}/submit").status_code == 409
    assert world.a.put(f"{url}/answers", json={"answers": [{"question_id": ids[0], "answer": "yes"}]}).json()["error"]["code"] == "not_editable"
    assert db.scalar(select(AuditLog).where(AuditLog.action == "questionnaire.submitted"))


def test_return_to_vendor_reopens_the_questionnaire(world, db):
    aid = submitted_assessment(world, db)
    world.analyst.post(f"{API}/assessments/{aid}/analyze")
    r = world.analyst.post(f"{API}/assessments/{aid}/return", json={"note": "Please attach the backup policy"}).json()
    assert r["status"] == "in_progress" and r["rating"] is None
    assert world.a.get(f"{API}/assessments/{aid}").json()["return_note"] == "Please attach the backup policy"
    assert world.a.post(f"{API}/assessments/{aid}/submit").status_code == 200


def test_analyst_review_drives_the_final_score(world, db):
    aid = submitted_assessment(world, db)  # all yes, no documents: nothing verified
    url = f"{API}/assessments/{aid}"
    assert world.analyst.get(f"{url}/score").status_code == 409
    r = world.analyst.post(f"{url}/analyze").json()
    assert r["score"]["risk_score"] == 100 and r["score"]["unverified_risk"] == 100 and r["score"]["confirmed_risk"] == 0
    assert world.analyst.post(f"{url}/complete", json={}).json()["error"]["code"] == "review_incomplete"
    mfa = next(c for c in r["controls"] if c["key"] == "mfa")
    assert world.analyst.patch(f"{url}/controls/{mfa['id']}", json={"status": "implemented"}).json()["error"]["code"] == "note_required"
    r = world.analyst.patch(f"{url}/controls/{mfa['id']}", json={"status": "implemented", "note": "Seen in a live demo"}).json()
    assert r["score"]["risk_score"] == 75
    world.analyst.post(f"{url}/controls/confirm-remaining")
    for f in r["findings"]:
        world.analyst.patch(f"{url}/findings/{f['id']}", json={"review_status": "approved"})
    r = world.analyst.post(f"{url}/complete", json={"summary": "Done"}).json()
    assert r["assessment"]["status"] == "completed" and r["score"]["risk_score"] == 75 and r["reviewer"] == "Analyst User"
    assert world.analyst.patch(f"{url}/controls/{mfa['id']}", json={"status": "not_implemented", "note": "x"}).status_code == 409


def test_review_items_from_another_assessment_are_refused(world, db):
    a = submitted_assessment(world, db)
    b = submitted_assessment(world, db, client=world.b, vendor_id=world.vendor_b)
    ra = world.analyst.post(f"{API}/assessments/{a}/analyze").json()
    world.analyst.post(f"{API}/assessments/{b}/analyze")
    assert world.analyst.patch(f"{API}/assessments/{b}/controls/{ra['controls'][0]['id']}", json={"status": "implemented", "note": "x"}).status_code == 404


def test_report_pdf_has_every_required_section(world, db):
    upload(world.a, make_pdf("Multi-factor authentication is not yet enforced for contractors."), kind="access_control_policy")
    aid = completed_assessment(world, db)
    rep = world.admin.get(f"{API}/reports").json()[0]
    r = world.admin.get(f"{API}/reports/{rep['id']}/pdf")
    assert r.headers["content-type"] == "application/pdf" and "Vendor-A-risk-report-v1.pdf" in r.headers["content-disposition"]
    text = " ".join(" ".join(p.extract_text() for p in PdfReader(io.BytesIO(r.content)).pages).split())
    for part in ("Vendor A", "Simulated analysis", "Risk score", "Classification", "Compliance score", "How the score was calculated", "Vendor information",
                 "Security control summary", "Identified security gaps", "Missing or insufficient evidence", "Questionnaire and document inconsistencies",
                 "Risk explanations by control", "Recommended action", "Questions answered", "Review status", "not yet enforced for contractors"):
        assert part in text, part
    assert world.analyst.post(f"{API}/reports/assessments/{aid}").json()["version"] == 2
    assert {"report.generated", "report.downloaded"} <= set(db.scalars(select(AuditLog.action)))


def test_report_needs_a_completed_assessment(world, db):
    assert world.analyst.post(f"{API}/reports/assessments/{submitted_assessment(world, db)}").status_code == 409


def test_report_escapes_markup_and_supports_arabic(world, db):
    name = "شركة <b>الأمان</b> & Co"
    world.admin.patch(f"{API}/vendors/{world.vendor_a}", json={"company_name": name, "description": "<font size=99>x</font> <para>"})
    completed_assessment(world, db)
    rep = world.admin.get(f"{API}/reports").json()[0]
    assert rep["vendor_name"] == name
    assert world.admin.get(f"{API}/reports/{rep['id']}/pdf").content.startswith(b"%PDF-")


def test_dashboard_and_comparison_match_the_data(world, db):
    completed_assessment(world, db, answer="no")
    submitted_assessment(world, db, client=world.b, vendor_id=world.vendor_b)
    d = world.admin.get(f"{API}/dashboard").json()
    assert d["totals"] == {"vendors": 2, "assessed": 1, "pending_assessments": 1, "high": 1, "medium": 0, "low": 0, "not_rated": 1, "average_risk": 100}
    assert d["completion_rate"] == 50 and d["trend"][-1]["completed"] == 1 and d["attention"][0]["company_name"] == "Vendor A"
    c = world.analyst.get(f"{API}/comparison").json()
    a = next(v for v in c["vendors"] if v["company_name"] == "Vendor A")
    assert a["rating"]["risk_score"] == 100 and len(a["missing_controls"]) == 11
    assert world.a.get(f"{API}/dashboard/vendor").json()["company_name"] == "Vendor A"


def settings_body(s, **weights):
    return {k: s[k] for k in ("low_max", "medium_max", "partial_credit", "insufficient_credit")} | {
        "weights": [{"key": c["key"], "weight": weights.get(c["key"], c["weight"])} for c in s["controls"]]}


def test_scoring_settings_change_open_reviews_but_not_completed_ones(world, db):
    done = completed_assessment(world, db)
    live = submitted_assessment(world, db, client=world.b, vendor_id=world.vendor_b, answer="no")
    world.analyst.post(f"{API}/assessments/{live}/analyze")
    s = world.admin.get(f"{API}/settings/scoring").json()
    assert world.admin.put(f"{API}/settings/scoring", json=settings_body(s, mfa=50)).status_code == 422
    assert world.admin.put(f"{API}/settings/scoring", json=settings_body(s) | {"low_max": 70}).status_code == 422
    r = world.admin.put(f"{API}/settings/scoring", json=settings_body(s, mfa=5, network_security=20) | {"low_max": 20})
    assert r.status_code == 200, r.text
    old, new = (world.analyst.get(f"{API}/assessments/{x}/score").json() for x in (done, live))
    assert old["config"]["low_max"] == 30 and new["config"]["low_max"] == 20
    assert next(c for c in new["controls"] if c["key"] == "mfa")["weight"] == 5


def test_scoring_preview(world):
    r = world.analyst.post(f"{API}/scoring/preview", json={"mfa": "not_implemented", "encryption": "implemented"}).json()
    assert r["risk_score"] == 50
    assert world.analyst.post(f"{API}/scoring/preview", json={"nope": "implemented"}).status_code == 400


def test_question_with_answers_cannot_be_reworded(world, db):
    qn = world.admin.get(f"{API}/questionnaires").json()[0]
    q = world.admin.get(f"{API}/questionnaires/{qn['id']}").json()["questions"][0]
    url = f"{API}/questionnaires/{qn['id']}/questions"
    submitted_assessment(world, db)
    assert world.admin.patch(f"{url}/{q['id']}", json={"text": "Something completely different?"}).status_code == 409
    assert world.admin.patch(f"{url}/{q['id']}", json={"is_active": False}).status_code == 200
    assert world.admin.post(url, json={"control_id": q["control_id"], "category": q["category"], "text": "Do you use hardware keys?"}).status_code == 201


def test_audit_log_filters_and_is_read_only(world):
    world.anon.login("ghost@x.example", "bad")
    r = world.admin.get(f"{API}/audit-logs?action=auth.&outcome=failure").json()
    assert r["total"] == 1 and r["items"][0]["user_email"] == "ghost@x.example"
    assert world.admin.delete(f"{API}/audit-logs").status_code == 405


def test_errors_headers_and_cors(world):
    r = world.admin.get(f"{API}/nothing-here")
    assert r.status_code == 404 and set(r.json()["error"]) == {"code", "message"}
    assert r.headers["x-frame-options"] == "DENY" and r.headers["cache-control"] == "no-store"
    ok = world.anon.get(f"{API}/health", headers={"Origin": "http://localhost:5173"})
    bad = world.anon.get(f"{API}/health", headers={"Origin": "https://evil.example"})
    assert ok.headers["access-control-allow-origin"] == "http://localhost:5173" and "access-control-allow-origin" not in bad.headers


def test_unexpected_errors_do_not_leak_details(world, monkeypatch):
    from app.services import portfolio

    def boom(_):
        raise RuntimeError("password=hunter2 in /srv/app")
    monkeypatch.setattr(portfolio, "dashboard", boom)
    r = world.admin.get(f"{API}/dashboard")
    assert r.status_code == 500 and "hunter2" not in r.text and r.json()["error"]["code"] == "internal_error"


def test_migration_matches_models(tmp_path, monkeypatch):
    """The Alembic migration builds the same schema that the models describe."""
    import subprocess
    import sys

    from app.core.config import BACKEND_DIR
    import os
    env = os.environ | {"DATABASE_URL": f"sqlite:///{tmp_path}/m.db"}
    for cmd in (["upgrade", "head"], ["check"], ["downgrade", "base"]):
        p = subprocess.run([sys.executable, "-m", "alembic", *cmd], cwd=BACKEND_DIR, env=env, capture_output=True, text=True)
        assert p.returncode == 0, p.stderr
