from enum import Enum


class StrEnum(str, Enum):  # Python 3.10 compatible
    def __str__(self) -> str:
        return self.value


class Role(StrEnum):
    admin = "admin"
    analyst = "analyst"
    vendor = "vendor"


class VendorStatus(StrEnum):
    pending_approval = "pending_approval"
    active = "active"
    inactive = "inactive"


class Criticality(StrEnum):
    low = "low"
    medium = "medium"
    high = "high"
    critical = "critical"


class DataAccess(StrEnum):
    none = "none"
    public = "public"
    internal = "internal"
    confidential = "confidential"
    restricted = "restricted"


class AssessmentStatus(StrEnum):
    assigned = "assigned"
    in_progress = "in_progress"
    submitted = "submitted"
    under_review = "under_review"
    completed = "completed"


class AnswerValue(StrEnum):
    yes = "yes"
    no = "no"
    partially = "partially"
    not_applicable = "not_applicable"


class DocumentType(StrEnum):
    security_policy = "security_policy"
    backup_policy = "backup_policy"
    access_control_policy = "access_control_policy"
    incident_response_plan = "incident_response_plan"
    encryption_policy = "encryption_policy"
    vulnerability_report = "vulnerability_report"
    other = "other"


class ExtractionStatus(StrEnum):
    extracted = "extracted"
    no_text = "no_text"
    failed = "failed"


class ControlStatus(StrEnum):
    implemented = "implemented"
    partially_implemented = "partially_implemented"
    not_implemented = "not_implemented"
    insufficient_evidence = "insufficient_evidence"
    not_applicable = "not_applicable"


class EvidenceBasis(StrEnum):
    corroborated = "corroborated"  # questionnaire and a document agree
    document_only = "document_only"
    questionnaire_only = "questionnaire_only"
    conflicting = "conflicting"
    none = "none"


class FindingType(StrEnum):
    confirmed_gap = "confirmed_gap"
    missing_evidence = "missing_evidence"
    insufficient_documentation = "insufficient_documentation"
    inconsistency = "inconsistency"


class Severity(StrEnum):
    low = "low"
    medium = "medium"
    high = "high"
    critical = "critical"


class ReviewStatus(StrEnum):
    pending = "pending"
    approved = "approved"
    rejected = "rejected"


class RiskLevel(StrEnum):
    low = "low"
    medium = "medium"
    high = "high"


class AnalysisStatus(StrEnum):
    succeeded = "succeeded"
    failed = "failed"
