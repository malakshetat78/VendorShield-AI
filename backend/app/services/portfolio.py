"""Read models that look across vendors: vendor rows, dashboard and comparison."""
from __future__ import annotations

from collections import Counter
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import Assessment, SecurityControl, Vendor
from app.models.base import utcnow
from app.models.enums import AssessmentStatus as St, VendorStatus
from app.services.assessments import OPEN


def vendors_with_assessments(db: Session, *where) -> list[Vendor]:
    return list(db.scalars(select(Vendor).where(*where).options(
        selectinload(Vendor.assessments).selectinload(Assessment.answers),
        selectinload(Vendor.assessments).joinedload(Assessment.questionnaire)).order_by(Vendor.company_name)))


def latest(v: Vendor) -> Assessment | None:
    return v.assessments[0] if v.assessments else None


def rated(v: Vendor) -> Assessment | None:
    """The newest completed assessment is the vendor's current rating."""
    done = [a for a in v.assessments if a.status == St.completed]
    return max(done, key=lambda a: a.completed_at, default=None)


def score_summary(a: Assessment | None) -> dict | None:
    if a is None or a.score_detail is None:
        return None
    d = a.score_detail
    return {"assessment_id": a.id, "risk_score": a.risk_score, "compliance_score": a.compliance_score,
            "risk_level": a.risk_level.value if a.risk_level else None, "confirmed_risk": d["confirmed_risk"],
            "unverified_risk": d["unverified_risk"], "evidence_confidence": d["evidence_confidence"],
            "completeness": d["completeness"], "low_max": d["config"]["low_max"], "medium_max": d["config"]["medium_max"],
            "completed_at": a.completed_at}


def vendor_row(v: Vendor) -> dict:
    now_a, r = latest(v), rated(v)
    return {c.name: getattr(v, c.name) for c in Vendor.__table__.columns} | {
        "assessment_status": now_a.status.value if now_a else "not_assessed",
        "latest_assessment_id": now_a.id if now_a else None,
        "has_open_assessment": any(a.status in OPEN for a in v.assessments),
        "due_date": now_a.due_date if now_a and now_a.status in OPEN else None,
        "rating": score_summary(r)}


def dashboard(db: Session) -> dict:
    vendors = [v for v in vendors_with_assessments(db) if v.status != VendorStatus.inactive]
    today, all_a = utcnow().date(), [a for v in vendors for a in v.assessments]
    ratings = {v.id: rated(v) for v in vendors}
    levels = Counter(r.risk_level.value for r in ratings.values() if r and r.risk_level)
    statuses = Counter(a.status.value for a in all_a)

    attention = []
    for v in vendors:
        r, reasons = ratings[v.id], []
        if v.status == VendorStatus.pending_approval:
            reasons.append("Registration is waiting for approval")
        if r and r.risk_level and r.risk_level.value == "high":
            d = r.score_detail
            reasons.append(f"{d['confirmed_risk']} risk points confirmed, {d['unverified_risk']} not verified")
        for a in v.assessments:
            if a.status in (St.assigned, St.in_progress) and a.due_date and a.due_date < today:
                days = (today - a.due_date).days
                reasons.append(f"Questionnaire is {days} day{'' if days == 1 else 's'} overdue")
            elif a.status == St.submitted:
                reasons.append("Submitted and waiting for analysis")
            elif a.status == St.under_review:
                reasons.append("Waiting for analyst review")
        if not v.assessments and v.status == VendorStatus.active and v.criticality.value in ("high", "critical"):
            reasons.append(f"{v.criticality.value.title()} vendor, never assessed")
        if reasons:
            attention.append({"vendor_id": v.id, "company_name": v.company_name, "criticality": v.criticality.value,
                              "reasons": reasons, "rating": score_summary(r)})
    crit = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    attention.sort(key=lambda x: (-(x["rating"]["risk_score"] or 0) if x["rating"] else 0, crit[x["criticality"]]))

    months, cursor = [], today.replace(day=1)
    for _ in range(6):
        months.insert(0, cursor)
        cursor = (cursor - timedelta(days=1)).replace(day=1)
    trend = [{"month": m.strftime("%b %Y"),
              "assigned": sum((a.created_at.year, a.created_at.month) == (m.year, m.month) for a in all_a),
              "completed": sum(bool(a.completed_at) and (a.completed_at.year, a.completed_at.month) == (m.year, m.month) for a in all_a)}
             for m in months]

    per_control: dict[str, dict] = {}
    for r in filter(None, ratings.values()):
        for c in (r.score_detail or {}).get("controls", []):
            row = per_control.setdefault(c["key"], {"key": c["key"], "name": c["name"], "implemented": 0, "partially_implemented": 0,
                                                    "not_implemented": 0, "insufficient_evidence": 0, "not_applicable": 0})
            row[c["status"]] += 1
    scores = [r.risk_score for r in ratings.values() if r and r.risk_score is not None]
    n_done = statuses.get("completed", 0)
    return {
        "totals": {"vendors": len(vendors), "assessed": sum(r is not None for r in ratings.values()),
                   "pending_assessments": sum(a.status in OPEN for a in all_a), "high": levels["high"], "medium": levels["medium"],
                   "low": levels["low"], "not_rated": len(vendors) - sum(levels.values()),
                   "average_risk": round(sum(scores) / len(scores)) if scores else None},
        "assessment_status": {s.value: statuses.get(s.value, 0) for s in St},
        "completion_rate": round(100 * n_done / len(all_a)) if all_a else 0,
        "trend": trend, "controls": list(per_control.values()), "attention": attention[:8]}


def comparison(db: Session) -> dict:
    controls = [{"key": c.key, "name": c.name, "weight": c.weight} for c in db.scalars(select(SecurityControl).order_by(SecurityControl.position))]
    rows = []
    for v in vendors_with_assessments(db, Vendor.status == VendorStatus.active):
        r, now_a = rated(v), latest(v)
        statuses = {c["key"]: c["status"] for c in (r.score_detail or {}).get("controls", [])} if r else {}
        names = {c["key"]: c["name"] for c in controls}
        rows.append({"vendor_id": v.id, "company_name": v.company_name, "industry": v.industry, "criticality": v.criticality.value,
                     "data_access_level": v.data_access_level.value, "assessment_status": now_a.status.value if now_a else "not_assessed",
                     "rating": score_summary(r), "controls": statuses,
                     "missing_controls": [names.get(k, k) for k, s in statuses.items() if s == "not_implemented"],
                     "unverified_controls": [names.get(k, k) for k, s in statuses.items() if s == "insufficient_evidence"]})
    return {"controls": controls, "vendors": rows}
