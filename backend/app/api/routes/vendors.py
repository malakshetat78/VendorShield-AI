from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Query, Response
from sqlalchemy import func, or_, select

from app.api.deps import Admin, Staff, VendorUser
from app.core.errors import conflict, not_found
from app.models import Assessment, AssessmentReport, Document, User, Vendor
from app.models.enums import Criticality, RiskLevel, VendorStatus
from app.schemas import Page, VendorCreate, VendorOut, VendorProfile, VendorSelfUpdate, VendorUpdate
from app.services.portfolio import vendor_row, vendors_with_assessments

router = APIRouter(prefix="/vendors", tags=["Vendor management"])
_CRIT = {"low": 0, "medium": 1, "high": 2, "critical": 3}


def _row(db, vendor_id: str) -> dict:
    db.expire_all()
    rows = vendors_with_assessments(db, Vendor.id == vendor_id)
    if not rows:
        raise not_found("Vendor")
    return vendor_row(rows[0])


@router.get("", response_model=Page[VendorOut])
def list_vendors(
    actor: Staff, search: str = Query("", max_length=100), status: VendorStatus | None = None, criticality: Criticality | None = None,
    risk_level: RiskLevel | Literal["not_rated"] | None = None, assessment_status: str | None = Query(None, max_length=30),
    sort: Literal["company_name", "risk", "criticality", "registration_date"] = "company_name",
    order: Literal["asc", "desc"] = "asc", page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=100),
):
    where = []
    if search.strip():
        term = search.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        where.append(or_(*(c.ilike(f"%{term}%", escape="\\") for c in (Vendor.company_name, Vendor.contact_person, Vendor.industry, Vendor.email))))
    if status:
        where.append(Vendor.status == status)
    if criticality:
        where.append(Vendor.criticality == criticality)
    rows = [vendor_row(v) for v in vendors_with_assessments(actor.db, *where)]
    if assessment_status:
        rows = [r for r in rows if r["assessment_status"] == assessment_status]
    if risk_level:
        rows = [r for r in rows if ((r["rating"] or {}).get("risk_level") or "not_rated") == risk_level]
    rev = order == "desc"
    if sort == "risk":  # vendors without a score always go last
        have = sorted((r for r in rows if r["rating"] and r["rating"]["risk_score"] is not None), key=lambda r: r["rating"]["risk_score"], reverse=rev)
        rows = have + [r for r in rows if not r["rating"] or r["rating"]["risk_score"] is None]
    elif sort == "criticality":
        rows.sort(key=lambda r: _CRIT[r["criticality"]], reverse=rev)
    else:
        rows.sort(key=lambda r: r[sort].lower() if sort == "company_name" else r[sort], reverse=rev)
    start = (page - 1) * page_size
    return {"items": rows[start:start + page_size], "total": len(rows), "page": page, "page_size": page_size}


@router.post("", response_model=VendorOut, status_code=201)
def create_vendor(data: VendorCreate, actor: Admin):
    db = actor.db
    if db.scalar(select(Vendor.id).where(func.lower(Vendor.company_name) == data.company_name.lower())):
        raise conflict("A vendor with this name already exists", "vendor_exists")
    v = Vendor(**data.model_dump(), status=VendorStatus.active)
    db.add(v)
    db.flush()
    actor.audit("vendor.created", entity_type="vendor", entity_id=v.id, vendor_id=v.id, summary=f"Added {v.company_name}")
    db.commit()
    return _row(db, v.id)


@router.get("/me", response_model=VendorProfile)
def my_vendor(actor: VendorUser):
    return actor.vendor(actor.user.vendor_id)


@router.patch("/me", response_model=VendorProfile)
def update_my_vendor(data: VendorSelfUpdate, actor: VendorUser):
    v, changes = actor.vendor(actor.user.vendor_id), data.model_dump(exclude_unset=True)
    for k, val in changes.items():
        setattr(v, k, val)
    actor.audit("vendor.updated", entity_type="vendor", entity_id=v.id, vendor_id=v.id, summary=f"Vendor updated own profile: {', '.join(changes)}")
    actor.db.commit()
    return v


@router.get("/{vendor_id}", response_model=VendorOut)
def get_vendor(vendor_id: str, actor: Staff):
    return _row(actor.db, vendor_id)


@router.patch("/{vendor_id}", response_model=VendorOut)
def update_vendor(vendor_id: str, data: VendorUpdate, actor: Admin):
    db, v, changes = actor.db, actor.vendor(vendor_id), data.model_dump(exclude_unset=True)
    if (name := changes.get("company_name")) and db.scalar(
            select(Vendor.id).where(func.lower(Vendor.company_name) == name.lower(), Vendor.id != v.id)):
        raise conflict("A vendor with this name already exists", "vendor_exists")
    before = v.status
    for k, val in changes.items():
        setattr(v, k, val)
    action = "vendor.updated"
    if v.status != before:
        action = {VendorStatus.inactive: "vendor.deactivated", VendorStatus.active: "vendor.activated"}.get(v.status, action)
    actor.audit(action, entity_type="vendor", entity_id=v.id, vendor_id=v.id, summary=f"{v.company_name}: changed {', '.join(changes) or 'nothing'}")
    db.commit()
    return _row(db, v.id)


@router.delete("/{vendor_id}", status_code=204)
def delete_vendor(vendor_id: str, actor: Admin):
    """Only for vendors without history. Vendors with assessments, documents or users are deactivated instead."""
    db, v = actor.db, actor.vendor(vendor_id)
    for model in (Assessment, Document, User, AssessmentReport):
        if db.scalar(select(func.count()).select_from(model).where(model.vendor_id == v.id)):
            raise conflict("This vendor has records that must be kept. Deactivate it instead", "vendor_has_records")
    actor.audit("vendor.deleted", entity_type="vendor", entity_id=v.id, vendor_id=v.id, summary=f"Deleted {v.company_name}")
    db.delete(v)
    db.commit()
    return Response(status_code=204)
