from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

from app.ai.base import AIProvider
from app.ai.factory import get_ai_provider
from app.api.deps import Admin, Analyst, AnyUser, Staff, VendorUser
from app.core.errors import bad_request, conflict, not_found
from app.models import Assessment, ControlResult, Questionnaire, RiskFinding
from app.models.base import utcnow
from app.models.enums import AnalysisStatus, AssessmentStatus as St, ReviewStatus, VendorStatus
from app.schemas import (
    AnalysisRunOut, AnswersIn, AssessmentCreate, AssessmentDetail, AssessmentOut, CompleteIn, ControlResultOut, ControlValidateIn,
    FindingOut, FindingReviewIn, ReleaseIn, ResultsOut, ReturnIn,
)
from app.services import assessments as svc, reports
from app.services.portfolio import score_summary

router = APIRouter(prefix="/assessments", tags=["Assessments"])
SEV = {"critical": 0, "high": 1, "medium": 2, "low": 3}


def _out(db, a: Assessment, vendor_view: bool, questions=None) -> dict:
    p = svc.progress(questions if questions is not None else svc.questions_for(db, a), a)
    visible = not vendor_view or (a.results_released and a.status == St.completed)
    return {"id": a.id, "title": a.title, "vendor_id": a.vendor_id, "vendor_name": a.vendor.company_name,
            "questionnaire_title": a.questionnaire.title, "status": a.status, "due_date": a.due_date, "created_at": a.created_at,
            "submitted_at": a.submitted_at, "completed_at": a.completed_at, "return_note": a.return_note,
            "results_released": a.results_released, "progress": p, "rating": score_summary(a) if visible else None}


def _detail(db, a: Assessment, vendor_view: bool) -> dict:
    questions, answers = svc.questions_for(db, a), {x.question_id: x for x in a.answers}
    return _out(db, a, vendor_view, questions) | {"answers": [
        {"question_id": q.id, "category": q.category, "text": q.text, "help_text": q.help_text, "is_required": q.is_required,
         "answer": answers[q.id].answer if q.id in answers else None, "comment": answers[q.id].comment if q.id in answers else ""}
        for q in questions]}


def _results(db, a: Assessment, vendor_view: bool) -> dict:
    recs = {r.finding_id: r.action for r in a.recommendations}
    controls = [{"id": r.id, "key": r.control.key, "name": r.control.name, "category": r.control.category, "weight": r.control.weight,
                 "ai_status": r.ai_status, "validated_status": r.validated_status, "status": r.validated_status or r.ai_status,
                 "evidence_basis": r.evidence_basis, "rationale": r.rationale, "risk_explanation": r.risk_explanation,
                 "evidence": r.evidence, "analyst_note": r.analyst_note}
                for r in sorted(a.control_results, key=lambda r: r.control.position)]
    findings = [{"id": f.id, "finding_type": f.finding_type, "severity": f.severity, "control_key": f.control.key,
                 "control_name": f.control.name, "title": f.title, "description": f.description, "evidence": f.evidence,
                 "recommendation": recs.get(f.id, ""), "review_status": f.review_status, "review_note": "" if vendor_view else f.review_note}
                for f in sorted(a.findings, key=lambda f: (SEV[f.severity.value], f.control.position))
                if not vendor_view or f.review_status == ReviewStatus.approved]
    latest = next((x for x in a.analyses if x.status == AnalysisStatus.succeeded), None)
    return {"assessment": _out(db, a, vendor_view), "is_simulated": bool(latest and latest.is_simulated), "provisional": a.status != St.completed,
            "reviewer": a.reviewed_by.full_name if a.reviewed_by else None, "analyst_summary": a.analyst_summary, "score": a.score_detail,
            "controls": controls, "findings": findings,
            "runs": [] if vendor_view else [AnalysisRunOut.model_validate(x) for x in a.analyses]}


@router.get("", response_model=list[AssessmentOut])
def list_assessments(actor: AnyUser, vendor_id: str | None = None, status: St | None = None, limit: int = Query(200, ge=1, le=500)):
    """Vendors always get only their own assessments, whatever vendor_id they send."""
    q = select(Assessment).options(*svc.load_options()).order_by(Assessment.created_at.desc()).limit(limit)
    if actor.is_vendor:
        if vendor_id:
            actor.assert_vendor_scope(vendor_id, "Vendor", vendor_id)
        q = q.where(Assessment.vendor_id == actor.user.vendor_id)
    elif vendor_id:
        q = q.where(Assessment.vendor_id == vendor_id)
    if status:
        q = q.where(Assessment.status == status)
    return [_out(actor.db, a, actor.is_vendor) for a in actor.db.scalars(q).unique()]


@router.post("", response_model=AssessmentOut, status_code=201)
def assign_assessment(data: AssessmentCreate, actor: Admin):
    db, v = actor.db, actor.vendor(data.vendor_id)
    if v.status != VendorStatus.active:
        raise conflict("Only active vendors can be assessed. Approve or activate this vendor first", "vendor_not_active")
    if db.scalar(select(Assessment.id).where(Assessment.vendor_id == v.id, Assessment.status.in_(svc.OPEN))):
        raise conflict("This vendor already has an open assessment", "assessment_open")
    q = (db.get(Questionnaire, data.questionnaire_id) if data.questionnaire_id
         else db.scalar(select(Questionnaire).where(Questionnaire.is_active).order_by(Questionnaire.created_at)))
    if q is None or not q.is_active:
        raise bad_request("That questionnaire is not available", "unknown_questionnaire")
    a = Assessment(vendor_id=v.id, questionnaire_id=q.id, assigned_by_id=actor.user.id, due_date=data.due_date,
                   title=data.title or f"Security assessment {utcnow():%B %Y}", status=St.assigned)
    db.add(a)
    db.flush()
    actor.audit("assessment.assigned", entity_type="assessment", entity_id=a.id, vendor_id=v.id, summary=f"Assigned {a.title} to {v.company_name}")
    db.commit()
    return _out(db, a, False)


@router.get("/{assessment_id}", response_model=AssessmentDetail)
def get_assessment(assessment_id: str, actor: AnyUser):
    return _detail(actor.db, actor.assessment(assessment_id), actor.is_vendor)


@router.put("/{assessment_id}/answers", response_model=AssessmentDetail, tags=["Questionnaire submission"])
def save_answers(assessment_id: str, data: AnswersIn, actor: VendorUser):
    """Saves progress. Send only the answers that changed; a null answer clears it."""
    a = actor.assessment(assessment_id)
    svc.save_answers(actor.db, a, data.answers, actor.user)
    actor.db.commit()
    return _detail(actor.db, a, True)


@router.post("/{assessment_id}/submit", response_model=AssessmentOut, tags=["Questionnaire submission"])
def submit(assessment_id: str, actor: VendorUser):
    a = actor.assessment(assessment_id)
    svc.submit(actor.db, a)
    actor.audit("questionnaire.submitted", entity_type="assessment", entity_id=a.id, vendor_id=a.vendor_id, summary=f"{a.vendor.company_name} submitted {a.title}")
    actor.db.commit()
    return _out(actor.db, a, True)


@router.post("/{assessment_id}/return", response_model=AssessmentOut, tags=["Analyst review"])
def return_to_vendor(assessment_id: str, data: ReturnIn, actor: Analyst):
    """Reopens the questionnaire for the vendor and clears analysis results."""
    a = actor.assessment(assessment_id)
    svc.return_to_vendor(actor.db, a, data.note)
    actor.audit("assessment.returned", entity_type="assessment", entity_id=a.id, vendor_id=a.vendor_id, summary=f"Returned {a.title} to the vendor")
    actor.db.commit()
    return _out(actor.db, a, False)


@router.post("/{assessment_id}/analyze", response_model=ResultsOut, tags=["AI assessment"],
             responses={502: {"description": "The AI service failed"}, 504: {"description": "The AI service timed out"}})
def analyze(assessment_id: str, actor: Analyst, provider: Annotated[AIProvider, Depends(get_ai_provider)]):
    """Runs the configured provider. Running it again replaces earlier results, including analyst decisions."""
    a = actor.assessment(assessment_id)
    run = svc.analyze(actor.db, a, provider, actor.user)
    label = "Simulated analysis" if run.is_simulated else "AI analysis"
    actor.audit("assessment.analyzed", entity_type="assessment", entity_id=a.id, vendor_id=a.vendor_id, summary=f"{label} of {a.vendor.company_name} with {run.model_id}")
    actor.db.commit()
    return _results(actor.db, a, False)


@router.get("/{assessment_id}/results", response_model=ResultsOut, tags=["AI assessment"])
def results(assessment_id: str, actor: AnyUser):
    a = actor.assessment(assessment_id)
    if actor.is_vendor and not (a.status == St.completed and a.results_released):
        raise actor.deny("Tried to open results that are not released", "results_not_released", "These results have not been shared with you yet",
                         entity_type="assessment", entity_id=a.id, vendor_id=a.vendor_id)
    return _results(actor.db, a, actor.is_vendor)


@router.get("/{assessment_id}/score", tags=["Risk scoring"])
def score(assessment_id: str, actor: Staff) -> dict:
    """The full calculation: weights, credits, points per control and a plain explanation."""
    a = actor.assessment(assessment_id)
    if a.score_detail is None:
        raise conflict("This assessment has not been analysed yet", "not_scored")
    return a.score_detail | {"provisional": a.status != St.completed}


def _child(actor, model, a: Assessment, item_id: str, name: str):
    row = actor.db.get(model, item_id)
    if row is None or row.assessment_id != a.id:
        raise not_found(name)
    return row


@router.patch("/{assessment_id}/controls/{result_id}", response_model=ResultsOut, tags=["Analyst review"])
def validate_control(assessment_id: str, result_id: str, data: ControlValidateIn, actor: Analyst):
    a = actor.assessment(assessment_id)
    r = _child(actor, ControlResult, a, result_id, "Control result")
    svc.validate_control(actor.db, a, r, data.status, data.note, actor.user)
    verb = "Confirmed" if data.status == r.ai_status else "Changed"
    actor.audit("control.validated", entity_type="control_result", entity_id=r.id, vendor_id=a.vendor_id, summary=f"{verb} {r.control.name}: {data.status.value}")
    actor.db.commit()
    return _results(actor.db, a, False)


@router.post("/{assessment_id}/controls/confirm-remaining", response_model=ResultsOut, tags=["Analyst review"])
def confirm_remaining(assessment_id: str, actor: Analyst):
    """Accepts the suggested status of every control that has no decision yet."""
    a = actor.assessment(assessment_id)
    svc.require_review(a)
    pending = [r for r in a.control_results if r.validated_status is None]
    for r in pending:
        r.validated_status, r.validated_by_id, r.validated_at = r.ai_status, actor.user.id, utcnow()
    svc.recalculate(actor.db, a)
    actor.audit("control.validated", entity_type="assessment", entity_id=a.id, vendor_id=a.vendor_id, summary=f"Confirmed {len(pending)} suggested statuses together")
    actor.db.commit()
    return _results(actor.db, a, False)


@router.patch("/{assessment_id}/findings/{finding_id}", response_model=ResultsOut, tags=["Analyst review"])
def review_finding(assessment_id: str, finding_id: str, data: FindingReviewIn, actor: Analyst):
    a = actor.assessment(assessment_id)
    svc.require_review(a)
    f = _child(actor, RiskFinding, a, finding_id, "Finding")
    f.review_status, f.review_note = ReviewStatus(data.review_status), data.note
    f.reviewed_by_id, f.reviewed_at = (None, None) if data.review_status == "pending" else (actor.user.id, utcnow())
    actor.audit("finding.reviewed", entity_type="finding", entity_id=f.id, vendor_id=a.vendor_id, summary=f"{data.review_status.title()}: {f.title}")
    actor.db.commit()
    return _results(actor.db, a, False)


@router.post("/{assessment_id}/complete", response_model=ResultsOut, tags=["Analyst review"])
def complete(assessment_id: str, data: CompleteIn, actor: Analyst):
    """Locks the score and generates the first report. Every control and finding needs a decision first."""
    a = actor.assessment(assessment_id)
    svc.complete(actor.db, a, data.summary, actor.user)
    actor.db.flush()
    actor.db.expire(a, ["reviewed_by"])
    r = reports.generate(actor.db, a, actor.user)
    actor.audit("assessment.completed", entity_type="assessment", entity_id=a.id, vendor_id=a.vendor_id, summary=f"Completed {a.title}, risk score {a.risk_score}")
    actor.audit("report.generated", entity_type="report", entity_id=r.id, vendor_id=a.vendor_id, summary=f"Report version {r.version}")
    actor.db.commit()
    return _results(actor.db, a, False)


@router.post("/{assessment_id}/release", response_model=AssessmentOut, tags=["Analyst review"])
def release(assessment_id: str, data: ReleaseIn, actor: Staff):
    """Controls whether the vendor can see the results and report."""
    a = actor.assessment(assessment_id)
    if a.status != St.completed:
        raise conflict("Only completed assessments can be shared", "wrong_status")
    a.results_released = data.released
    actor.audit("assessment.released" if data.released else "assessment.unreleased", entity_type="assessment", entity_id=a.id,
                vendor_id=a.vendor_id, summary=f"{'Shared' if data.released else 'Stopped sharing'} results with {a.vendor.company_name}")
    actor.db.commit()
    return _out(actor.db, a, False)
