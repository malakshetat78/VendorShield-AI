from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone

from fastapi import APIRouter, Query
from sqlalchemy import func, or_, select

from app.api.deps import Admin, Staff, VendorUser
from app.api.routes.assessments import _out as assessment_out
from app.core.config import get_settings
from app.core.errors import bad_request
from app.models import Assessment, AuditLog, Document, ScoringSettings, SecurityControl
from app.models.enums import AssessmentStatus, ControlStatus
from app.schemas import AuditOut, Page, ScoringIn, ScoringOut
from app.services import portfolio, scoring
from app.services.assessments import load_options, recalculate

router = APIRouter()

ACTIVITY = ("assessment.assigned", "questionnaire.submitted", "assessment.analyzed", "assessment.completed", "assessment.returned",
            "assessment.released", "vendor.created", "auth.registered", "document.uploaded")


@router.get("/dashboard", tags=["Dashboard"])
def dashboard(actor: Staff) -> dict:
    data = portfolio.dashboard(actor.db)
    rows = actor.db.scalars(select(AuditLog).where(AuditLog.action.in_(ACTIVITY)).order_by(AuditLog.created_at.desc()).limit(6))
    data["activity"] = [{"id": r.id, "action": r.action, "summary": r.summary, "by": r.user_email, "at": r.created_at, "vendor_id": r.vendor_id} for r in rows]
    s = get_settings()
    data["ai"] = {"provider": s.ai_provider, "is_simulated": s.ai_provider == "mock"}
    return data


@router.get("/dashboard/vendor", tags=["Dashboard"])
def vendor_dashboard(actor: VendorUser) -> dict:
    v = actor.vendor(actor.user.vendor_id)
    rows = actor.db.scalars(select(Assessment).where(Assessment.vendor_id == v.id).options(*load_options()).order_by(Assessment.created_at.desc())).unique()
    return {"company_name": v.company_name, "status": v.status.value,
            "documents": actor.db.scalar(select(func.count()).select_from(Document).where(Document.vendor_id == v.id)),
            "assessments": [assessment_out(actor.db, a, True) for a in rows]}


@router.get("/comparison", tags=["Vendor comparison"])
def comparison(actor: Staff) -> dict:
    return portfolio.comparison(actor.db)


@router.get("/audit-logs", response_model=Page[AuditOut], tags=["Audit logs"])
def audit_logs(actor: Admin, search: str = Query("", max_length=100), action: str = Query("", max_length=60),
               outcome: str = Query("", max_length=20), date_from: date | None = None, date_to: date | None = None,
               page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200)):
    """There is no endpoint that edits or deletes entries. End an action with a dot to match a group, for example 'auth.'."""
    q = select(AuditLog)
    esc = lambda t: t.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")  # noqa: E731
    if search.strip():
        t = f"%{esc(search.strip())}%"
        q = q.where(or_(AuditLog.user_email.ilike(t, escape="\\"), AuditLog.summary.ilike(t, escape="\\"), AuditLog.ip_address.ilike(t, escape="\\")))
    if action:
        q = q.where(AuditLog.action.like(f"{esc(action)}%", escape="\\") if action.endswith(".") else AuditLog.action == action)
    if outcome:
        q = q.where(AuditLog.outcome == outcome)
    if date_from:
        q = q.where(AuditLog.created_at >= datetime.combine(date_from, time.min, timezone.utc))
    if date_to:
        q = q.where(AuditLog.created_at < datetime.combine(date_to, time.min, timezone.utc) + timedelta(days=1))
    total = actor.db.scalar(select(func.count()).select_from(q.subquery()))
    rows = actor.db.scalars(q.order_by(AuditLog.created_at.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    return {"items": rows, "total": total, "page": page, "page_size": page_size}


def _scoring_out(db) -> dict:
    s = db.get(ScoringSettings, 1)
    return {"low_max": s.low_max, "medium_max": s.medium_max, "partial_credit": s.partial_credit, "insufficient_credit": s.insufficient_credit,
            "controls": list(db.scalars(select(SecurityControl).order_by(SecurityControl.position)))}


@router.get("/settings/scoring", response_model=ScoringOut, tags=["Risk scoring"])
def get_scoring(actor: Staff):
    return _scoring_out(actor.db)


@router.put("/settings/scoring", response_model=ScoringOut, tags=["Risk scoring"])
def update_scoring(data: ScoringIn, actor: Admin):
    """Applies to assessments still under review. Completed assessments keep the score they were signed off with."""
    db = actor.db
    controls = {c.key: c for c in db.scalars(select(SecurityControl))}
    if {w.key for w in data.weights} != set(controls):
        raise bad_request("Send a weight for every control", "weights_incomplete")
    for w in data.weights:
        controls[w.key].weight = w.weight
    s = db.get(ScoringSettings, 1)
    s.low_max, s.medium_max, s.partial_credit, s.insufficient_credit = data.low_max, data.medium_max, data.partial_credit, data.insufficient_credit
    db.flush()
    for a in db.scalars(select(Assessment).where(Assessment.status == AssessmentStatus.under_review)):
        recalculate(db, a)
    actor.audit("settings.scoring_updated", entity_type="settings", summary=f"Thresholds {s.low_max}/{s.medium_max}, weights " + ", ".join(
        f"{w.key} {w.weight:g}" for w in data.weights if w.weight))
    db.commit()
    return _scoring_out(db)


@router.post("/scoring/preview", tags=["Risk scoring"])
def preview_score(statuses: dict[str, ControlStatus], actor: Staff) -> dict:
    """What-if calculation with the current weights. Nothing is saved."""
    s = _scoring_out(actor.db)
    known = {c.key: c for c in s["controls"]}
    if not statuses or (unknown := set(statuses) - set(known)):
        raise bad_request("Send a status for known controls only", "unknown_control", sorted(unknown) if statuses else None)
    cfg = scoring.ScoringConfig(s["low_max"], s["medium_max"], s["partial_credit"], s["insufficient_credit"])
    return scoring.calculate([scoring.ScoredControl(k, known[k].name, known[k].weight, v) for k, v in statuses.items()], cfg, 0, 0)
