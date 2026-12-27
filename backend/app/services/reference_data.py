"""Controls and the standard questionnaire. Needed by every installation, demo or not."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Question, Questionnaire, ScoringSettings, SecurityControl

IAM, DATA, NET, BACKUP, IR = ("Identity and Access Management", "Data Protection and Encryption", "Network Security",
                              "Backup and Disaster Recovery", "Incident Response")
VULN, MON, AWARE, BCP, TPRM = ("Vulnerability Management", "Security Monitoring and Logging", "Employee Security Awareness",
                               "Business Continuity", "Third-Party Risk Management")

# key, name, category, weight, description, risk, recommendation
CONTROLS = [
    ("mfa", "Multi-Factor Authentication", IAM, 25,
     "Users prove their identity with a second factor before reaching systems or customer data.",
     "A stolen or guessed password is enough to enter the vendor's systems and reach shared data.",
     "Enforce multi-factor authentication for all workforce and administrator accounts, starting with remote access, email and "
     "consoles that reach customer data. Prefer phishing-resistant methods for administrators."),
    ("encryption", "Data Encryption", DATA, 25,
     "Sensitive data is encrypted at rest and in transit, with managed keys.",
     "Data could be read if storage, backups or network traffic are exposed.",
     "Encrypt databases, file stores and backups that hold customer data, require TLS 1.2 or later on every connection, and "
     "document who controls the keys and how they are rotated."),
    ("backup_recovery", "Backup and Recovery", BACKUP, 20,
     "Data is backed up on a schedule, kept separate from production, and restores are tested.",
     "Ransomware, deletion or hardware failure could cause permanent data loss or a long outage.",
     "Run scheduled backups with an offline or immutable copy, set recovery time and recovery point targets, and test a full "
     "restore at least twice a year."),
    ("incident_response", "Incident Response", IR, 15,
     "A documented plan covers detection, escalation, containment and customer notification.",
     "A breach at the vendor may be found late, handled badly, or reported to you after legal deadlines.",
     "Maintain an incident response plan with named roles, set a customer notification deadline in the contract, and run an "
     "exercise every year."),
    ("access_review", "Access Review", IAM, 15,
     "User permissions are reviewed on a schedule and removed when no longer needed.",
     "Former staff or people who changed roles may keep access to sensitive data.",
     "Review access to systems holding customer data every quarter, have system owners sign off, and remove leavers' access "
     "within one working day."),
    ("network_security", "Network Protection", NET, 0,
     "Networks are segmented and protected by firewalls or equivalent controls.",
     "An attacker who gains a foothold could move freely between systems.",
     "Separate production from office networks, restrict inbound access by default, and review firewall rules regularly."),
    ("vulnerability_management", "Vulnerability Management", VULN, 0,
     "Systems are scanned and tested, and fixes are applied within set times.",
     "Known weaknesses could stay open long enough to be exploited.",
     "Scan at least monthly, commission an independent penetration test every year, and set deadlines for fixes by severity."),
    ("security_monitoring", "Security Monitoring", MON, 0,
     "Security events are logged, retained and reviewed.",
     "Attacks could go unnoticed and there may be no record to investigate.",
     "Collect logs centrally, alert on high-risk events, and keep logs for at least 12 months."),
    ("security_awareness", "Security Awareness", AWARE, 0,
     "Staff receive security training and are tested on phishing.",
     "Staff are more likely to be tricked into giving away access.",
     "Train all staff when they join and every year, and run phishing simulations with follow-up coaching."),
    ("business_continuity", "Business Continuity", BCP, 0,
     "A tested plan keeps critical services running through a disruption.",
     "A disruption at the vendor could stop a service you depend on.",
     "Keep a continuity plan based on a business impact analysis, and test it every year."),
    ("third_party_risk", "Subcontractor Oversight", TPRM, 0,
     "The vendor assesses its own suppliers that handle customer data.",
     "A weakness at a subcontractor could expose your data without your knowledge.",
     "Keep a register of subcontractors with access to customer data, assess each one before use, and pass security terms on "
     "in contracts."),
]

# category, control key, question, help
QUESTIONS = [
    (IAM, "mfa", "Does your organization enforce Multi-Factor Authentication?",
     "Answer Yes only if it is required, not just available, for every account that can reach customer data."),
    (IAM, "mfa", "Is Multi-Factor Authentication required for remote access and administrator accounts?",
     "Include VPN, cloud consoles and support tools."),
    (IAM, "access_review", "Are user permissions reviewed regularly?", "At least every six months for systems with customer data."),
    (IAM, "access_review", "Is access removed promptly when someone leaves or changes role?", "Within one working day is typical."),
    (DATA, "encryption", "Is sensitive data encrypted at rest and in transit?", "Include databases, file storage, backups and network traffic."),
    (DATA, "encryption", "Are encryption keys managed and rotated under a documented process?", ""),
    (NET, "network_security", "Are your networks protected by firewalls and separated into segments?", "For example, production separate from office networks."),
    (NET, "network_security", "Are firewall and remote access rules reviewed at least once a year?", ""),
    (BACKUP, "backup_recovery", "Are regular backups performed?", "For all systems that hold customer data."),
    (BACKUP, "backup_recovery", "Is backup restoration tested periodically?", "A test means restoring real data, not only checking that the job finished."),
    (IR, "incident_response", "Does your organization maintain an Incident Response Plan?", "It should name roles, escalation steps and contacts."),
    (IR, "incident_response", "Does the plan include a deadline for notifying customers of a breach?", ""),
    (VULN, "vulnerability_management", "Are vulnerability assessments performed periodically?", "Internal scans or independent tests."),
    (VULN, "vulnerability_management", "Are critical security patches applied within a defined time?", ""),
    (MON, "security_monitoring", "Does your organization monitor security events?", "For example with a SIEM or a managed detection service."),
    (MON, "security_monitoring", "Are security logs kept for at least 12 months?", ""),
    (AWARE, "security_awareness", "Do all employees receive security awareness training every year?", ""),
    (AWARE, "security_awareness", "Do you run phishing simulations or similar tests?", ""),
    (BCP, "business_continuity", "Do you maintain a business continuity plan?", ""),
    (BCP, "business_continuity", "Is the business continuity plan tested every year?", ""),
    (TPRM, "third_party_risk", "Do you assess the security of your own suppliers that handle customer data?", ""),
    (TPRM, "third_party_risk", "Do contracts with those suppliers include security requirements?", ""),
]
TITLE = "Standard Security Questionnaire"


def ensure_reference_data(db: Session) -> None:
    """Adds what is missing and leaves existing rows alone, so it is safe to run again."""
    existing = {c.key: c for c in db.scalars(select(SecurityControl))}
    for pos, (key, name, cat, weight, desc, risk, rec) in enumerate(CONTROLS, 1):
        if key not in existing:
            existing[key] = SecurityControl(key=key, name=name, category=cat, weight=weight, description=desc,
                                            risk_text=risk, recommendation_text=rec, position=pos)
            db.add(existing[key])
    if db.get(ScoringSettings, 1) is None:
        db.add(ScoringSettings(id=1))
    db.flush()
    if db.scalar(select(Questionnaire).where(Questionnaire.title == TITLE)) is None:
        q = Questionnaire(title=TITLE, version="1.0", description="Ten security domains for vendors that handle data or connect to our systems.")
        db.add(q)
        db.flush()
        for pos, (cat, key, text, help_text) in enumerate(QUESTIONS, 1):
            db.add(Question(questionnaire_id=q.id, control_id=existing[key].id, category=cat, text=text,
                            help_text=help_text, position=pos))
    db.commit()
