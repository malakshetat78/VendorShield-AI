"""Assessment lifecycle: assigned → in_progress → submitted → under_review → completed."""
from __future__ import annotations

import logging
import time

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, joinedload, selectinload, undefer

from app.ai.base import AIProvider, AIProviderError, AnalysisRequest, ControlInput, DocumentInput, QuestionInput
from app.ai.guardrails import apply_guardrails
from app.ai.untrusted import scan_documents
from app.core.errors import AppError, bad_request, conflict, plural
from app.models import (
    AIAnalysisResult, Assessment, ControlResult, Document, Question, QuestionnaireAnswer, RiskFinding, RiskRecommendation,
    ScoringSettings, SecurityControl, User,
)
from app.models.base import utcnow
from app.models.enums import (
    AnalysisStatus, AssessmentStatus as St, ControlStatus, FindingType, ReviewStatus, RiskLevel, Severity,
)
from app.services import scoring

log = logging.getLogger("vendorshield.assessments")
OPEN = (St.assigned, St.in_progress, St.submitted, St.under_review)

AI_MESSAGES = {
    "ai_access_denied": "The AI service refused access. Check the AWS role and model access.",
    "ai_model_not_found": "The configured AI model was not found in this AWS Region.",
    "ai_request_rejected": "The AI service rejected the request. Check that the model supports tool use.",
    "ai_throttled": "The AI service is busy. Try again in a minute.",
    "ai_timeout": "The AI service took too long to answer. Try again.",
    "ai_unavailable": "The AI service is not available right now. Try again later.",
    "ai_output_truncated": "The AI answer was cut off. Raise BEDROCK_MAX_TOKENS and try again.",
    "ai_blocked": "The AI service blocked this request.",
    "ai_invalid_response": "The AI service returned an unusable answer. Try again.",
}


def questions_for(db: Session, a: Assessment) -> list[Question]:
    """Active questions, plus retired ones this assessment already answered."""
    answered = {x.question_id for x in a.answers}
    rows = db.scalars(select(Question).where(Question.questionnaire_id == a.questionnaire_id)
                      .options(joinedload(Question.control)).order_by(Question.position))
    return [q for q in rows if q.is_active or q.id in answered]


def progress(questions: list[Question], a: Assessment) -> dict:
    ids = {x.question_id for x in a.answers}
    answered = sum(q.id in ids for q in questions)
    return {"answered": answered, "total": len(questions),
            "percent": round(100 * answered / len(questions)) if questions else 0,
            "missing_required": [q.id for q in questions if q.is_required and q.id not in ids]}


def save_answers(db: Session, a: Assessment, items, user: User) -> None:
    if a.status not in (St.assigned, St.in_progress):
        raise conflict("This questionnaire was already submitted and can no longer be edited", "not_editable")
    questions = {q.id: q for q in questions_for(db, a)}
    current = {x.question_id: x for x in a.answers}
    if unknown := [i.question_id for i in items if i.question_id not in questions]:
        raise bad_request("Some questions do not belong to this questionnaire", "unknown_question", unknown)
    for i in items:
        row = current.get(i.question_id)
        if i.answer is None:
            if row:
                a.answers.remove(row)
                current.pop(i.question_id)
            continue
        if row is None:
            row = QuestionnaireAnswer(question_id=i.question_id)
            a.answers.append(row)
            current[i.question_id] = row
        row.answer, row.comment, row.answered_by_id = i.answer, i.comment, user.id
    if a.status == St.assigned:
        a.status = St.in_progress


def submit(db: Session, a: Assessment) -> None:
    if a.status not in (St.assigned, St.in_progress):
        raise conflict("This questionnaire was already submitted", "already_submitted")
    if missing := progress(questions_for(db, a), a)["missing_required"]:
        raise AppError(422, "incomplete_questionnaire", f"Required questions without an answer: {len(missing)}", missing)
    a.status, a.submitted_at, a.return_note = St.submitted, utcnow(), None


def scoring_config(db: Session) -> scoring.ScoringConfig:
    s = db.get(ScoringSettings, 1)
    return scoring.ScoringConfig(s.low_max, s.medium_max, s.partial_credit, s.insufficient_credit) if s else scoring.ScoringConfig()


def recalculate(db: Session, a: Assessment) -> None:
    """Validated statuses win. Until an analyst validates a control, its suggested status is used."""
    if not a.control_results:
        a.risk_score = a.compliance_score = a.risk_level = a.score_detail = None
        return
    p = progress(questions_for(db, a), a)
    rows = sorted(a.control_results, key=lambda r: r.control.position)
    detail = scoring.calculate(
        [scoring.ScoredControl(r.control.key, r.control.name, r.control.weight, r.validated_status or r.ai_status, r.evidence_basis)
         for r in rows], scoring_config(db), p["answered"], p["total"])
    detail["validated_controls"] = sum(r.validated_status is not None for r in rows)
    detail["total_controls"] = len(rows)
    a.risk_score, a.compliance_score = detail["risk_score"], detail["compliance_score"]
    a.risk_level = RiskLevel(detail["risk_level"]) if detail["risk_level"] else None
    a.score_detail = detail


def build_request(db: Session, a: Assessment) -> AnalysisRequest:
    answers = {x.question_id: x for x in a.answers}
    grouped: dict[str, list[QuestionInput]] = {}
    for q in questions_for(db, a):
        x = answers.get(q.id)
        grouped.setdefault(q.control_id, []).append(
            QuestionInput(q.id, q.text, x.answer.value if x else "unanswered", x.comment if x else ""))
    controls = db.scalars(select(SecurityControl).where(SecurityControl.id.in_(grouped)).order_by(SecurityControl.position))
    docs = db.scalars(select(Document).where(Document.vendor_id == a.vendor_id).options(undefer(Document.extracted_pages))
                      .order_by(Document.created_at))
    return AnalysisRequest(
        vendor_name=a.vendor.company_name, industry=a.vendor.industry, data_access_level=a.vendor.data_access_level.value,
        controls=tuple(ControlInput(c.key, c.name, c.description, c.risk_text, c.recommendation_text, tuple(grouped[c.id]))
                       for c in controls),
        documents=tuple(DocumentInput(d.id, d.original_filename, d.document_type.value, tuple(d.extracted_pages or [])) for d in docs))


def severity_for(kind: FindingType, weight: float, vendor_criticality: str) -> Severity:
    if kind == FindingType.confirmed_gap:
        base = 2 if weight >= 20 else 1 if weight > 0 else 0
        base += vendor_criticality == "critical" and weight >= 20
    elif kind == FindingType.inconsistency:
        base = 2 if weight >= 20 else 1
    else:
        base = 1 if weight > 0 else 0
    return [Severity.low, Severity.medium, Severity.high, Severity.critical][min(base, 3)]


def analyze(db: Session, a: Assessment, provider: AIProvider, user: User | None) -> AIAnalysisResult:
    if a.status not in (St.submitted, St.under_review):
        raise conflict("Analysis can run only after the vendor submits and before the assessment is completed", "wrong_status")
    request = build_request(db, a)
    record = AIAnalysisResult(assessment_id=a.id, requested_by_id=user.id if user else None, provider=provider.name,
                              model_id=provider.model_id, is_simulated=provider.is_simulated, status=AnalysisStatus.failed)
    started = time.monotonic()
    try:
        result = provider.analyze(request)
    except AIProviderError as exc:
        code = exc.code
    except Exception:
        log.exception("AI provider crashed")
        code = "ai_unavailable"
    else:
        code = None
    record.duration_ms = int((time.monotonic() - started) * 1000)
    if code:  # keep earlier results, record the failure
        record.error_code = code
        db.add(record)
        db.commit()
        raise AppError(504 if code == "ai_timeout" else 502, code, AI_MESSAGES.get(code, AI_MESSAGES["ai_unavailable"]))

    checked = apply_guardrails(request, result.output)
    record.status = AnalysisStatus.succeeded
    record.raw_result = result.output.model_dump(mode="json")
    record.warnings = scan_documents(request.documents) + result.warnings + checked.warnings
    db.add(record)
    for model in (RiskRecommendation, RiskFinding, ControlResult):
        db.execute(delete(model).where(model.assessment_id == a.id))
    db.flush()
    controls = {c.key: c for c in db.scalars(select(SecurityControl))}
    for item in checked.controls:
        c = controls[item.key]
        db.add(ControlResult(assessment_id=a.id, analysis_id=record.id, control_id=c.id, ai_status=item.status,
                             evidence_basis=item.basis, rationale=item.rationale, risk_explanation=item.risk_explanation,
                             evidence=item.evidence))
        for f in item.findings:
            sev = severity_for(f.finding_type, c.weight, a.vendor.criticality.value)
            row = RiskFinding(assessment_id=a.id, control_id=c.id, finding_type=f.finding_type, severity=sev, title=f.title,
                              description=f.description, evidence=[e for e in item.evidence if e["source"] == "document"])
            db.add(row)
            db.flush()
            db.add(RiskRecommendation(assessment_id=a.id, finding_id=row.id, control_id=c.id, priority=sev, action=f.recommendation))
    db.flush()
    db.expire(a, ["control_results", "findings", "recommendations", "analyses"])
    a.status, a.analyzed_at = St.under_review, utcnow()
    recalculate(db, a)
    return record


def require_review(a: Assessment) -> None:
    if a.status != St.under_review:
        raise conflict("Results can be changed only while the assessment is under review", "wrong_status")


def validate_control(db: Session, a: Assessment, r: ControlResult, status: ControlStatus, note: str, user: User) -> None:
    require_review(a)
    if status != r.ai_status and not note.strip():
        raise AppError(422, "note_required", "Add a note explaining why you changed the suggested status")
    r.validated_status, r.analyst_note, r.validated_by_id, r.validated_at = status, note.strip(), user.id, utcnow()
    recalculate(db, a)


def complete(db: Session, a: Assessment, summary: str, user: User) -> None:
    require_review(a)
    open_controls = sum(r.validated_status is None for r in a.control_results)
    open_findings = sum(f.review_status == ReviewStatus.pending for f in a.findings)
    if open_controls or open_findings:
        raise AppError(422, "review_incomplete",
                       f"Review is not finished. Still to decide: {plural(open_controls, 'control')} and {plural(open_findings, 'finding')}")
    recalculate(db, a)
    a.status, a.completed_at, a.reviewed_by_id, a.analyst_summary = St.completed, utcnow(), user.id, summary.strip()


def return_to_vendor(db: Session, a: Assessment, note: str) -> None:
    if a.status not in (St.submitted, St.under_review):
        raise conflict("Only submitted assessments can be returned", "wrong_status")
    for model in (RiskRecommendation, RiskFinding, ControlResult):
        db.execute(delete(model).where(model.assessment_id == a.id))
    db.expire(a, ["control_results", "findings", "recommendations"])
    recalculate(db, a)
    a.status, a.return_note, a.submitted_at, a.analyzed_at = St.in_progress, note.strip(), None, None


def load_options():
    return (joinedload(Assessment.vendor), joinedload(Assessment.questionnaire), joinedload(Assessment.reviewed_by),
            selectinload(Assessment.answers))
