from __future__ import annotations

import re

from fastapi import APIRouter, Response
from sqlalchemy import select
from sqlalchemy.orm import joinedload

from app.api.deps import Actor, AnyUser, Staff
from app.api.routes.documents import pdf_response
from app.core.errors import not_found
from app.models import Assessment, AssessmentReport
from app.schemas import ReportDetail, ReportOut
from app.services import reports as svc

router = APIRouter(prefix="/reports", tags=["Reports"])


def _out(r: AssessmentReport) -> dict:
    a, c = r.assessment, r.content
    return {"id": r.id, "assessment_id": a.id, "assessment_title": a.title, "vendor_id": r.vendor_id, "vendor_name": c["vendor"]["company_name"],
            "version": r.version, "risk_score": c["score"]["risk_score"], "risk_level": c["score"]["risk_level"],
            "results_released": a.results_released, "generated_by": c["generated_by"], "created_at": r.created_at}


def _get(actor: Actor, report_id: str) -> AssessmentReport:
    r = actor.db.get(AssessmentReport, report_id)
    if r is None:
        raise not_found("Report")
    actor.assert_vendor_scope(r.vendor_id, "Report", report_id)
    if actor.is_vendor and not r.assessment.results_released:
        raise actor.deny("Tried to open a report that is not released", "results_not_released", "This report has not been shared with you yet",
                         entity_type="report", entity_id=r.id, vendor_id=r.vendor_id)
    return r


@router.get("", response_model=list[ReportOut])
def list_reports(actor: AnyUser):
    q = select(AssessmentReport).join(AssessmentReport.assessment).options(joinedload(AssessmentReport.assessment)).order_by(AssessmentReport.created_at.desc())
    if actor.is_vendor:
        q = q.where(AssessmentReport.vendor_id == actor.user.vendor_id, Assessment.results_released)
    return [_out(r) for r in actor.db.scalars(q)]


@router.post("/assessments/{assessment_id}", response_model=ReportOut, status_code=201)
def generate_report(assessment_id: str, actor: Staff):
    """Creates a new version. Earlier versions are kept."""
    a = actor.assessment(assessment_id)
    r = svc.generate(actor.db, a, actor.user)
    actor.audit("report.generated", entity_type="report", entity_id=r.id, vendor_id=a.vendor_id, summary=f"{a.vendor.company_name}, report version {r.version}")
    actor.db.commit()
    return _out(r)


@router.get("/{report_id}", response_model=ReportDetail)
def get_report(report_id: str, actor: AnyUser):
    r = _get(actor, report_id)
    return _out(r) | {"content": r.content}


@router.get("/{report_id}/pdf", response_class=Response, responses={200: {"content": {"application/pdf": {}}}})
def download_report(report_id: str, actor: AnyUser):
    r = _get(actor, report_id)
    name = re.sub(r"[^\w -]", "", r.content["vendor"]["company_name"]).strip().replace(" ", "-") or "vendor"
    response = pdf_response(r.storage_key, f"{name}-risk-report-v{r.version}.pdf", "attachment")
    actor.audit("report.downloaded", entity_type="report", entity_id=r.id, vendor_id=r.vendor_id, summary=f"Downloaded report version {r.version}")
    actor.db.commit()
    return response
