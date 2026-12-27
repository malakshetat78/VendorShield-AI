"""Demonstration data. Companies and people are fictional.

Nothing is typed in as a result: each vendor gets answers and generated PDF documents, and the scores come from
running the same analysis, review and report code that the application uses.
"""
from __future__ import annotations

import io
from datetime import timedelta

from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.ai.mock import MockProvider
from app.core.security import hash_password
from app.models import AssessmentReport, Assessment, AuditLog, Document, Question, Questionnaire, QuestionnaireAnswer, User, Vendor
from app.models.base import utcnow
from app.models.enums import AnswerValue as A, AssessmentStatus as St, ControlStatus, Criticality, DataAccess, DocumentType as D, ReviewStatus, Role, VendorStatus
from app.services import assessments as svc, audit, reports
from app.services.documents import store_document

DEMO_PASSWORD = "VendorShield-Demo-2026"
# email, name, role, vendor key
ACCOUNTS = [
    ("admin@vendorshield.example", "Nadia Farouk", "admin", None),
    ("analyst@vendorshield.example", "Omar Haddad", "analyst", None),
    ("vendor@cobaltridge.example", "Lena Whitlock", "vendor", "cobalt"),
    ("vendor@haldenpay.example", "Marcus Obi", "vendor", "halden"),
    ("vendor@fernhill.example", "Priya Raman", "vendor", "fernhill"),
]

DOC = {
    "mfa": "Multi-factor authentication is enforced for every workforce and administrator account, including VPN and cloud consoles.",
    "mfa_partial": "Multi-factor authentication is required only for administrator accounts. Rollout to other staff is in progress.",
    "mfa_not": "Multi-factor authentication is not yet enforced for support staff who use the customer database.",
    "access": "Access reviews are carried out every quarter, and system owners sign off each result.",
    "leavers": "Accounts of leavers are closed within one working day of the HR notice.",
    "enc": "Customer data is encrypted at rest with AES-256 and in transit with TLS 1.2 or later.",
    "keys": "Encryption keys are held in a managed key service and rotated every 12 months.",
    "enc_not": "Nightly export files are stored without encryption on the reporting server.",
    "backup": "Backups of all production databases run every night and are copied to a separate region.",
    "restore": "A full restoration test is performed twice a year and the results are recorded.",
    "restore_partial": "Restore tests cover only the billing database at this time.",
    "ir": "The incident response plan names an incident lead, an escalation path and out-of-hours contacts.",
    "ir2": "Customers are notified of a confirmed security incident within 48 hours.",
    "vuln": "Vulnerability scans run every week, and an independent penetration test takes place each year.",
    "patch": "Critical patches are applied within 14 days of release.",
    "mon": "Security events from servers and cloud services are sent to a SIEM and reviewed by an on-call team.",
    "logs": "Log retention is set to 13 months.",
    "aware": "All employees complete security awareness training when they join and once a year after that.",
    "phish": "Phishing simulations are sent every quarter.",
    "bcp": "The business continuity plan is based on an impact analysis and is tested every year.",
    "tprm": "Third parties that process customer data go through a security review before a contract is signed.",
    "net": "Production networks are segmented from office networks, and firewall rules are reviewed twice a year.",
    "generic": "This policy applies to all staff and contractors. Managers are responsible for making sure their teams follow it.",
    "generic2": "The policy owner reviews this document every year and records each change in the revision table.",
}
SEC, BK, AC, IRP, EN, VU = (D.security_policy, D.backup_policy, D.access_control_policy, D.incident_response_plan,
                            D.encryption_policy, D.vulnerability_report)
# order of answers: mfa, mfa, access, access, enc, enc, net, net, backup, backup, ir, ir, vuln, vuln, mon, mon, aware, aware, bcp, bcp, tprm, tprm
Y, N, P, X = A.yes, A.no, A.partially, A.not_applicable
FULL_DOCS = [(AC, "Access Control Policy.pdf", ["mfa", "access", "leavers"]), (EN, "Encryption Standard.pdf", ["enc", "keys"]),
             (BK, "Backup and Recovery Policy.pdf", ["backup", "restore"]), (IRP, "Incident Response Plan.pdf", ["ir", "ir2"]),
             (SEC, "Information Security Policy.pdf", ["net", "mon", "logs", "aware", "phish", "bcp", "tprm"]),
             (VU, "Penetration Test Summary.pdf", ["vuln", "patch"])]

# key, company, contact, industry, criticality, data access, description, stage, days since completion or assignment, answers, documents
VENDORS = [
    ("cobalt", "Cobalt Ridge Hosting", "Lena Whitlock", "Cloud Infrastructure", "critical", "restricted",
     "Runs the managed hosting platform for our customer portal.", "completed", 12, [Y] * 22, FULL_DOCS),
    ("halden", "Halden Payroll Services", "Marcus Obi", "Financial Services", "critical", "restricted",
     "Processes monthly payroll and holds employee bank details.", "completed", 26,
     [Y, Y, P, Y, Y, Y, Y, Y, Y, N, Y, P, Y, Y, P, Y, Y, N, Y, N, P, Y],
     [(AC, "Access Management Policy.pdf", ["mfa_not", "access"]), (EN, "Data Encryption Policy.pdf", ["enc", "keys"]),
      (BK, "Backup Policy.pdf", ["backup", "restore_partial"]), (SEC, "Security Handbook.pdf", ["net", "aware", "bcp"])]),
    ("merit", "Merit Lane Analytics", "Sofia Brandt", "Data Analytics", "high", "confidential",
     "Builds customer behaviour reports from exported order data.", "completed", 40,
     [N, N, N, P, P, N, Y, P, P, N, N, N, P, N, N, N, Y, N, N, N, N, N],
     [(SEC, "Security Overview.pdf", ["generic", "enc_not", "aware"])]),
    ("tess", "Tessellate Logistics", "Daniel Okoro", "Logistics", "high", "internal",
     "Handles warehousing and last-mile delivery.", "completed", 55,
     [P, Y, Y, Y, Y, Y, Y, Y, Y, Y, Y, Y, Y, P, Y, Y, Y, Y, Y, Y, P, Y],
     [(AC, "Access Policy.pdf", ["mfa_partial", "access"]), (EN, "Encryption Policy.pdf", ["enc"]),
      (BK, "Backup Policy.pdf", ["backup", "restore"]), (IRP, "Incident Plan.pdf", ["ir", "ir2"]), (SEC, "Security Policy.pdf", ["net", "mon", "aware"])]),
    ("bright", "Brightwater Health Records", "Amelia Stone", "Healthcare", "critical", "restricted",
     "Stores occupational health files for our staff.", "under_review", 9,
     [Y, Y, Y, Y, Y, Y, Y, Y, Y, Y, Y, Y, Y, Y, Y, P, Y, Y, Y, N, Y, Y],
     [(AC, "Access Control Standard.pdf", ["mfa_not", "access"]), (EN, "Encryption Policy.pdf", ["enc", "keys"]),
      (BK, "Backup Procedure.pdf", ["generic", "generic2"]), (IRP, "Incident Response Plan.pdf", ["ir", "ir2"])]),
    ("quillon", "Quillon Legal Documents", "Hugo Lindqvist", "Legal Services", "medium", "confidential",
     "Reviews and archives supplier contracts.", "completed", 71,
     [Y, Y, Y, Y, Y, Y, P, Y, Y, Y, Y, N, Y, Y, N, N, Y, P, Y, Y, X, X],
     [(EN, "Encryption Statement.pdf", ["enc"]), (IRP, "Incident Procedure.pdf", ["ir"])]),
    ("fernhill", "Fernhill Print and Mail", "Priya Raman", "Printing", "low", "internal",
     "Prints and posts customer letters.", "in_progress", 8, [Y, P, Y, Y, Y, None, Y, None, Y, N], [(BK, "Backup Policy.pdf", ["backup"])]),
    ("osprey", "Osprey Field Services", "Tom Achterberg", "Facilities", "low", "none",
     "Maintains office equipment. Has no access to our data.", "completed", 88,
     [Y, Y, P, Y, X, X, X, X, X, X, Y, Y, X, X, X, X, Y, N, Y, N, X, X],
     [(AC, "Account Policy.pdf", ["mfa", "access"]), (IRP, "Incident Contact Plan.pdf", ["ir", "ir2"])]),
    ("larkspur", "Larkspur CRM", "Ines Carvalho", "Software", "high", "confidential",
     "Provides the CRM used by the sales team.", "submitted", 6,
     [Y, Y, Y, Y, Y, Y, Y, Y, Y, Y, Y, Y, Y, Y, Y, Y, Y, Y, Y, Y, Y, Y], FULL_DOCS[:4]),
    ("palisade", "Palisade Backup Company", "Viktor Hahn", "Cloud Infrastructure", "critical", "restricted",
     "Keeps off-site copies of our file servers.", "completed", 102,
     [N, N, P, N, Y, P, P, N, Y, N, P, N, N, N, N, N, P, N, N, N, N, N],
     [(BK, "Backup Service Description.pdf", ["backup"]), (SEC, "Company Security Policy.pdf", ["generic", "generic2"])]),
    ("ion", "Ionbridge Telecom", "Grace Muthoni", "Telecommunications", "medium", "internal",
     "Supplies office internet and voice lines.", "assigned", 33, None, []),
    ("sable", "Sable and Finch Marketing", "Noah Petit", "Marketing", "medium", "public",
     "Runs our events and brand campaigns.", "none", 3, None, []),
]
SUMMARIES = {
    "cobalt": "All scored controls are in place and supported by documents. Reassess in 12 months.",
    "halden": "The access policy contradicts the questionnaire on multi-factor authentication for support staff. Because this vendor holds bank "
              "details, that must be settled before renewal. Restore testing also needs to cover the payroll database.",
    "merit": "Core controls are missing. Do not send further exports until encryption and multi-factor authentication are in place.",
    "tess": "Good overall. Multi-factor authentication should be extended from administrators to all staff.",
    "quillon": "Most answers are positive but few are supported by documents. The score would improve with an access policy and backup records.",
    "osprey": "No data access, so data controls do not apply. Permission reviews are informal and should be scheduled.",
    "palisade": "Not suitable for restricted data in its current state. A remediation plan with dates is required.",
}


def make_pdf(company: str, title: str, keys: list[str]) -> bytes:
    st, buf = getSampleStyleSheet(), io.BytesIO()
    story = [Paragraph(title.removesuffix(".pdf"), st["Title"]), Paragraph(f"Prepared by {company}. Demonstration document.", st["Italic"]), Spacer(1, 12)]
    for i, k in enumerate(keys, 1):
        story += [Paragraph(f"Section {i}", st["Heading2"]), Paragraph(DOC[k], st["BodyText"]), Spacer(1, 6)]
    SimpleDocTemplate(buf, title=title).build(story)
    return buf.getvalue()


def seed(db: Session) -> None:
    now, pw = utcnow(), hash_password(DEMO_PASSWORD)
    questionnaire = db.scalar(select(Questionnaire))
    questions = list(db.scalars(select(Question).where(Question.questionnaire_id == questionnaire.id).order_by(Question.position)))
    vendors: dict[str, Vendor] = {}
    for key, name, contact, industry, crit, access, desc, _, days, _, _ in VENDORS:
        slug = "".join(c for c in name.lower().split()[0] if c.isalpha())
        vendors[key] = v = Vendor(company_name=name, contact_person=contact, email=f"security@{slug}.example", industry=industry,
                                  website=f"https://www.{slug}.example", description=desc, criticality=Criticality(crit), data_access_level=DataAccess(access),
                                  status=VendorStatus.active, registration_date=(now - timedelta(days=days + 30)).date())
        v.created_at = now - timedelta(days=days + 30)
        db.add(v)
    pending = Vendor(company_name="Juniper Row Translations", contact_person="Clara Dufour", email="clara@juniperrow.example",
                     industry="Professional Services", description="", status=VendorStatus.pending_approval)
    db.add(pending)
    db.flush()
    users = {}
    for email, name, role, vkey in ACCOUNTS:
        users[email] = u = User(email=email, full_name=name, role=Role(role), vendor_id=vendors[vkey].id if vkey else None, password_hash=pw)
        db.add(u)
    db.flush()
    admin, analyst = users["admin@vendorshield.example"], users["analyst@vendorshield.example"]

    def log(action, user, when, **kw):
        audit.record(db, action, user=user, ip="127.0.0.1", **kw)
        db.flush()
        entry = db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(1)).one()
        entry.created_at = when
        db.flush()

    log("auth.registered", None, now - timedelta(hours=20), entity_type="vendor", entity_id=pending.id, vendor_id=pending.id,
        summary=f"{pending.company_name} registered and is waiting for approval")
    for key, name, contact, _, _, _, _, stage, days, answers, docs in VENDORS:
        v = vendors[key]
        vendor_user = next((u for u in users.values() if u.vendor_id == v.id), None)
        assigned = now - timedelta(days=days + (18 if stage == "completed" else 0))
        log("vendor.created", admin, v.created_at, entity_type="vendor", entity_id=v.id, vendor_id=v.id, summary=f"Added {name}")
        for i, (dtype, filename, keys) in enumerate(docs):
            d = store_document(db, vendor_id=v.id, user_id=vendor_user.id if vendor_user else None, filename=filename,
                               content_type="application/pdf", data=make_pdf(name, filename, keys), document_type=dtype)
            d.created_at = min(assigned + timedelta(days=2, minutes=i * 4), now - timedelta(hours=3))
            log("document.uploaded", vendor_user, d.created_at, entity_type="document", entity_id=d.id, vendor_id=v.id, summary=f"{name} uploaded {filename}")
        if stage == "none":
            continue
        a = Assessment(vendor_id=v.id, questionnaire_id=questionnaire.id, assigned_by_id=admin.id, status=St.assigned,
                       title=f"Security assessment {assigned:%B %Y}", due_date=(assigned + timedelta(days=21)).date())
        a.created_at = assigned
        db.add(a)
        db.flush()
        log("assessment.assigned", admin, assigned, entity_type="assessment", entity_id=a.id, vendor_id=v.id, summary=f"Assigned {a.title} to {name}")
        for q, value in zip(questions, answers or []):
            if value:
                a.answers.append(QuestionnaireAnswer(question_id=q.id, answer=value, answered_by_id=vendor_user.id if vendor_user else None))
        if stage == "in_progress":
            a.status = St.in_progress
        db.flush()
        if stage not in ("submitted", "under_review", "completed"):
            continue
        svc.submit(db, a)
        a.submitted_at = min(assigned + timedelta(days=5), now - timedelta(hours=2))
        log("questionnaire.submitted", vendor_user, a.submitted_at, entity_type="assessment", entity_id=a.id, vendor_id=v.id, summary=f"{name} submitted {a.title}")
        if stage == "submitted":
            continue
        run = svc.analyze(db, a, MockProvider(), analyst)
        run.created_at = a.analyzed_at = a.submitted_at + timedelta(hours=1)
        log("assessment.analyzed", analyst, a.analyzed_at, entity_type="assessment", entity_id=a.id, vendor_id=v.id, summary=f"Simulated analysis of {name} with {run.model_id}")
        if stage == "under_review":
            continue
        done = now - timedelta(days=days)
        for r in a.control_results:
            r.validated_status, r.validated_by_id, r.validated_at = ControlStatus(r.ai_status), analyst.id, done
        for f in a.findings:
            f.review_status, f.reviewed_by_id, f.reviewed_at = ReviewStatus.approved, analyst.id, done
        svc.complete(db, a, SUMMARIES[key], analyst)
        a.completed_at, a.results_released = done, key in ("cobalt", "halden", "tess")
        db.flush()
        db.expire(a, ["reviewed_by"])
        rep = reports.generate(db, a, analyst)
        rep.created_at = done
        log("assessment.completed", analyst, done, entity_type="assessment", entity_id=a.id, vendor_id=v.id, summary=f"Completed {a.title}, risk score {a.risk_score}")
        log("report.generated", analyst, done, entity_type="report", entity_id=rep.id, vendor_id=v.id, summary=f"{name}, report version {rep.version}")
    db.commit()
    for model in (Document, Assessment, AssessmentReport, Vendor):  # keep update times consistent with the back-dated rows
        if hasattr(model, "updated_at"):
            db.execute(update(model).values(updated_at=model.created_at))
    db.commit()
