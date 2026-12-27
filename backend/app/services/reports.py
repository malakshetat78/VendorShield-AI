"""Report content and PDF rendering."""
from __future__ import annotations

import io
import re
import uuid
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from xml.sax.saxutils import escape

import arabic_reshaper
from bidi.algorithm import get_display
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import CondPageBreak, Flowable, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import conflict
from app.models import Assessment, AssessmentReport, User
from app.models.base import utcnow
from app.models.enums import AnalysisStatus, AssessmentStatus, ReviewStatus
from app.storage.factory import get_storage

NAVY, BLUE, INK, MUTED, LINE, PALE = (colors.HexColor(c) for c in ("#0B1F3A", "#1D5FD1", "#14243B", "#5A6B82", "#D9E0E9", "#F4F6F9"))
LEVEL = {"low": colors.HexColor("#1B7F4F"), "medium": colors.HexColor("#B26B00"), "high": colors.HexColor("#C2323A")}
STATUS = {"implemented": "Implemented", "partially_implemented": "Partially implemented", "not_implemented": "Not implemented",
          "insufficient_evidence": "Insufficient evidence", "not_applicable": "Not applicable"}
FINDING = {"confirmed_gap": "Confirmed security gap", "missing_evidence": "Missing evidence",
           "insufficient_documentation": "Insufficient documentation", "inconsistency": "Questionnaire and document inconsistency"}
SEV_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3}


def build_content(a: Assessment, version: int, user: User | None) -> dict:
    v = a.vendor
    analysis = next((x for x in a.analyses if x.status == AnalysisStatus.succeeded), None)
    recs = {r.finding_id: r for r in a.recommendations}
    approved = sorted((f for f in a.findings if f.review_status == ReviewStatus.approved),
                      key=lambda f: (SEV_ORDER[f.severity.value], -f.control.weight, f.control.position))
    return {
        "version": version, "generated_at": utcnow().isoformat(), "generated_by": user.full_name if user else "System",
        "vendor": {"company_name": v.company_name, "contact_person": v.contact_person, "email": v.email, "industry": v.industry,
                   "website": v.website, "description": v.description, "criticality": v.criticality.value,
                   "data_access_level": v.data_access_level.value, "registration_date": v.registration_date.isoformat()},
        "assessment": {"id": a.id, "title": a.title, "questionnaire": f"{a.questionnaire.title} v{a.questionnaire.version}",
                       "submitted_at": a.submitted_at.isoformat() if a.submitted_at else None,
                       "completed_at": a.completed_at.isoformat() if a.completed_at else None},
        "review": {"status": "Reviewed and completed", "reviewer": a.reviewed_by.full_name if a.reviewed_by else "",
                   "summary": a.analyst_summary or "",
                   "rejected_findings": sum(f.review_status == ReviewStatus.rejected for f in a.findings)},
        "analysis": {"provider": analysis.provider, "model_id": analysis.model_id, "is_simulated": analysis.is_simulated} if analysis else None,
        "score": a.score_detail,
        "controls": [{"name": r.control.name, "category": r.control.category, "weight": r.control.weight,
                      "status": (r.validated_status or r.ai_status).value, "suggested_status": r.ai_status.value,
                      "evidence_basis": r.evidence_basis.value, "rationale": r.rationale, "risk_explanation": r.risk_explanation,
                      "analyst_note": r.analyst_note}
                     for r in sorted(a.control_results, key=lambda r: r.control.position)],
        "findings": [{"type": f.finding_type.value, "severity": f.severity.value, "control": f.control.name, "title": f.title,
                      "description": f.description, "evidence": f.evidence,
                      "recommendation": recs[f.id].action if f.id in recs else ""} for f in approved],
    }


def generate(db: Session, a: Assessment, user: User | None) -> AssessmentReport:
    if a.status != AssessmentStatus.completed:
        raise conflict("A report can be generated only for a completed assessment", "wrong_status")
    version = (db.scalar(select(func.max(AssessmentReport.version)).where(AssessmentReport.assessment_id == a.id)) or 0) + 1
    content = build_content(a, version, user)
    key = f"vendors/{a.vendor_id}/reports/{uuid.uuid4().hex}.pdf"
    get_storage().save(key, render_pdf(content), "application/pdf")
    report = AssessmentReport(assessment_id=a.id, vendor_id=a.vendor_id, generated_by_id=user.id if user else None,
                              version=version, storage_key=key, content=content)
    db.add(report)
    db.flush()
    return report


# ---------------------------------------------------------------- PDF

@lru_cache
def _fonts() -> None:
    assets = Path(__file__).resolve().parents[1] / "assets"
    pdfmetrics.registerFont(TTFont("Fallback", assets / "DejaVuSansCondensed.ttf"))
    pdfmetrics.registerFont(TTFont("Fallback-Bold", assets / "DejaVuSansCondensed-Bold.ttf"))


def _t(text, bold: bool = False) -> str:
    """Escape user text for ReportLab markup, using a Unicode font when the standard one lacks the characters."""
    text = str(text if text is not None else "")
    try:
        text.encode("cp1252")
        return escape(text)
    except UnicodeEncodeError:
        if re.search(r"[\u0590-\u08ff]", text):
            text = get_display(arabic_reshaper.reshape(text))
        return f'<font name="{"Fallback-Bold" if bold else "Fallback"}">{escape(text)}</font>'


def _date(iso: str | None) -> str:
    return datetime.fromisoformat(iso).strftime("%d %B %Y") if iso else "Not recorded"


class RiskBar(Flowable):
    """100-point track: solid = confirmed risk, hatched = unverified risk, ticks = thresholds."""

    def __init__(self, score: dict, width: float):
        super().__init__()
        self.s, self.width, self.height = score, width, 15 * mm

    def draw(self):
        c, s, w, y, h = self.canv, self.s, self.width, 6 * mm, 5 * mm
        col = LEVEL[s["risk_level"]]
        c.setFillColor(colors.HexColor("#E3E8EF"))
        c.rect(0, y, w, h, stroke=0, fill=1)
        solid, hatch = w * s["confirmed_risk"] / 100, w * s["unverified_risk"] / 100
        c.setFillColor(col)
        c.rect(0, y, solid, h, stroke=0, fill=1)
        if hatch:
            c.saveState()
            p = c.beginPath()
            p.rect(solid, y, hatch, h)
            c.clipPath(p, stroke=0)
            c.setFillColor(colors.white)
            c.rect(solid, y, hatch, h, stroke=0, fill=1)
            c.setStrokeColor(col)
            c.setLineWidth(1.1)
            x = solid - h
            while x < solid + hatch:
                c.line(x, y, x + h, y + h)
                x += 3
            c.restoreState()
            c.setStrokeColor(col)
            c.setLineWidth(.7)
            c.rect(solid, y, hatch, h, stroke=1, fill=0)
        c.setFont("Helvetica", 7)
        for v, label in ((s["config"]["low_max"], "Low up to"), (s["config"]["medium_max"], "Medium up to")):
            x = w * v / 100
            c.setStrokeColor(NAVY)
            c.setLineWidth(.8)
            c.line(x, y - 1.5 * mm, x, y + h + 1.5 * mm)
            c.setFillColor(MUTED)
            c.drawCentredString(x, y - 4.5 * mm, f"{label} {v}")
        c.setFillColor(MUTED)
        c.drawString(0, y - 4.5 * mm, "0")
        c.drawRightString(w, y - 4.5 * mm, "100")


def render_pdf(d: dict) -> bytes:
    _fonts()
    base = ParagraphStyle("base", fontName="Helvetica", fontSize=9.5, leading=13.5, textColor=INK)
    small = ParagraphStyle("small", parent=base, fontSize=8.3, leading=11.5, textColor=MUTED)
    h1 = ParagraphStyle("h1", parent=base, fontName="Helvetica-Bold", fontSize=21, leading=26, textColor=NAVY)
    h2 = ParagraphStyle("h2", parent=base, fontName="Helvetica-Bold", fontSize=13, leading=17, textColor=NAVY, spaceBefore=13, spaceAfter=5)
    h3 = ParagraphStyle("h3", parent=base, fontName="Helvetica-Bold", fontSize=10, leading=13.5)
    th = ParagraphStyle("th", parent=base, fontName="Helvetica-Bold", fontSize=8.3, leading=11, textColor=colors.white)
    cell = ParagraphStyle("cell", parent=base, fontSize=8.6, leading=11.5)
    W = A4[0] - 36 * mm
    P, s, v = Paragraph, d["score"], d["vendor"]
    story: list = [P("Vendor risk assessment report", small), P(_t(v["company_name"], True), h1),
                   P(f'Assessed {_date(d["assessment"]["completed_at"])}. Reviewed by {_t(d["review"]["reviewer"])}. '
                     f'Report version {d["version"]}.', base), Spacer(1, 4 * mm)]

    if d["analysis"] and d["analysis"]["is_simulated"]:
        box = Table([[P("<b>Simulated analysis.</b> The control analysis in this report came from a rule-based simulator used for "
                        "local development, not from an AI model. An analyst reviewed each result.", cell)]], colWidths=[W])
        box.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#FFF6E0")),
                                 ("LINEBEFORE", (0, 0), (0, -1), 2.5, LEVEL["medium"]), ("LEFTPADDING", (0, 0), (-1, -1), 8)]))
        story += [box, Spacer(1, 4 * mm)]

    if s["risk_score"] is None:
        story.append(P("No risk score: none of the scored controls apply to this vendor.", h3))
    else:
        col = LEVEL[s["risk_level"]]
        big = ParagraphStyle("big", parent=h1, fontSize=30, leading=34, textColor=col)
        mid = ParagraphStyle("mid", parent=h1, fontSize=17, leading=34)
        nums = Table([[P(str(s["risk_score"]), big), P(f'{s["risk_level"].title()} risk', ParagraphStyle("lv", parent=mid, textColor=col)),
                       P(str(s["compliance_score"]), mid), P(f'{s["completeness"]}%', mid), P(f'{s["evidence_confidence"]}%', mid)],
                      [P(x, small) for x in ("Risk score out of 100", "Classification", "Compliance score", "Questions answered", "Evidence confidence")]],
                     colWidths=[W * .2, W * .24, W * .18, W * .19, W * .19])
        nums.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 1), (-1, 1), 0), ("VALIGN", (0, 0), (-1, 0), "BOTTOM")]))
        story += [nums, Spacer(1, 2 * mm), RiskBar(s, W),
                  P("Solid bar: confirmed risk. Hatched bar: risk from controls that could not be verified.", small)]

    story += [P("How the score was calculated", h2)] + [P(_t(x), base) for x in s["explanation"]]
    if d["review"]["summary"]:
        story += [P("Analyst summary", h2), P(_t(d["review"]["summary"]).replace("\n", "<br/>"), base)]

    story.append(P("Vendor information", h2))
    info = [("Contact", f'{v["contact_person"]}, {v["email"]}'), ("Industry", v["industry"]), ("Website", v["website"] or "Not provided"),
            ("Criticality", v["criticality"].title()), ("Data access", v["data_access_level"].title()),
            ("Registered", _date(v["registration_date"])), ("Questionnaire", d["assessment"]["questionnaire"]),
            ("Submitted", _date(d["assessment"]["submitted_at"])), ("Review status", d["review"]["status"]),
            ("About", v["description"] or "Not provided")]
    t = Table([[P(k, small), P(_t(val), cell)] for k, val in info], colWidths=[34 * mm, W - 34 * mm])
    t.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), .4, LINE), ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (0, -1), 0),
                           ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
    story.append(t)

    story += [CondPageBreak(60 * mm), P("Security control summary", h2)]
    pts = {c["name"]: c for c in s["controls"]}
    rows = [[P(x, th) for x in ("Control", "Status", "Evidence", "Weight", "Risk points")]]
    for c in d["controls"]:
        scored = c["weight"] > 0
        rows.append([P(_t(c["name"]), cell), P(STATUS[c["status"]], cell), P(c["evidence_basis"].replace("_", " ").capitalize(), cell),
                     P(f'{c["weight"]:g}%' if scored else "Not scored", cell),
                     P(f'{pts[c["name"]]["risk_points"]:g}' if scored and c["status"] != "not_applicable" else "", cell)])
    t = Table(rows, colWidths=[W * .31, W * .23, W * .2, W * .13, W * .13], repeatRows=1)
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), NAVY), ("LINEBELOW", (0, 1), (-1, -1), .4, LINE),
                           ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, PALE]), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    story += [t, Spacer(1, 2 * mm), P("Controls marked Not scored are assessed and reported but do not affect the risk score.", small)]

    groups = [("Identified security gaps", ("confirmed_gap",), "No confirmed security gaps."),
              ("Missing or insufficient evidence", ("missing_evidence", "insufficient_documentation"), "No missing evidence."),
              ("Questionnaire and document inconsistencies", ("inconsistency",), "No inconsistencies.")]
    for heading, kinds, empty in groups:
        story += [CondPageBreak(45 * mm), P(heading, h2)]
        items = [f for f in d["findings"] if f["type"] in kinds]
        if not items:
            story.append(P(empty, base))
        for f in items:
            block = [P(_t(f["title"], True), h3), P(f'{f["severity"].title()} severity. {FINDING[f["type"]]}. {_t(f["control"])}.', small),
                     P(_t(f["description"]), base)]
            for e in f["evidence"][:2]:
                block.append(P(f'"{_t(e["quote"])}" ({_t(e["filename"])}, page {e["page"]})',
                               ParagraphStyle("q", parent=small, leftIndent=8, spaceBefore=2)))
            if f["recommendation"]:
                block.append(P(f'<b>Recommended action:</b> {_t(f["recommendation"])}', ParagraphStyle("r", parent=base, spaceBefore=3)))
            story += [KeepTogether(block), Spacer(1, 4 * mm)]

    notes = [c for c in d["controls"] if c["risk_explanation"] and c["status"] not in ("implemented", "not_applicable")]
    if notes:
        story += [CondPageBreak(45 * mm), P("Risk explanations by control", h2)]
        for c in notes:
            extra = f' Analyst note: {_t(c["analyst_note"])}' if c["analyst_note"] else ""
            story += [KeepTogether([P(_t(c["name"], True), h3), P(f'{_t(c["rationale"])} {_t(c["risk_explanation"])}{extra}', base)]), Spacer(1, 2.5 * mm)]

    story += [P("Review status", h2), P(f'Completed by {_t(d["review"]["reviewer"])} on {_date(d["assessment"]["completed_at"])}. '
              f'Findings approved: {len(d["findings"])}. Findings rejected and left out of this report: {d["review"]["rejected_findings"]}. '
              "This report reflects the evidence supplied by the vendor at the time of review. It is not a certification.", base)]

    def frame(c, doc):
        c.saveState()
        c.setFillColor(NAVY)
        c.rect(0, A4[1] - 11 * mm, A4[0], 11 * mm, stroke=0, fill=1)
        c.setFillColor(colors.white)
        c.setFont("Helvetica-Bold", 9)
        c.drawString(18 * mm, A4[1] - 7.2 * mm, "VendorShield AI")
        c.setFont("Helvetica", 8)
        c.drawRightString(A4[0] - 18 * mm, A4[1] - 7.2 * mm, "Confidential")
        c.setFillColor(MUTED)
        c.drawString(18 * mm, 9 * mm, f'Assessment {d["assessment"]["id"][:8]}, report version {d["version"]}')
        c.drawRightString(A4[0] - 18 * mm, 9 * mm, f"Page {doc.page}")
        c.restoreState()

    buf = io.BytesIO()
    SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm - 6, rightMargin=18 * mm - 6, topMargin=20 * mm, bottomMargin=18 * mm,
                      title=f'Risk assessment: {v["company_name"]}', author="VendorShield AI").build(story, onFirstPage=frame, onLaterPages=frame)
    return buf.getvalue()
