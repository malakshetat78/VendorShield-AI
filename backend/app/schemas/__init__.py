"""Request and response models."""
from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, Any, Generic, Literal, TypeVar

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field, StringConstraints, field_validator, model_validator

from app.core.security import password_problem
from app.models.enums import (
    AnswerValue, AssessmentStatus, ControlStatus, Criticality, DataAccess, DocumentType, EvidenceBasis, ExtractionStatus,
    FindingType, ReviewStatus, RiskLevel, Role, Severity, VendorStatus,
)

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)]
Company = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=160)]
Industry = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=80)]
LongText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=4000)]
Email = Annotated[EmailStr, AfterValidator(lambda v: v.strip().lower())]


def _url(v: str | None) -> str | None:
    v = (v or "").strip()
    if not v:
        return None
    if not v.lower().startswith(("https://", "http://")) or any(c in v for c in " \"'<>") or len(v) > 300 or "." not in v:
        raise ValueError("Enter a full address that starts with https:// or http://")
    return v


Url = Annotated[str | None, AfterValidator(_url)]


class In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


T = TypeVar("T")


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: Any = None


class ErrorResponse(BaseModel):
    error: ErrorDetail


class Message(BaseModel):
    message: str


# ---- auth and users
class LoginIn(In):
    email: Email
    password: str = Field(min_length=1, max_length=256)


class RegisterIn(In):
    """There is no role field: registration always creates a vendor account."""
    company_name: Company
    industry: Industry
    full_name: Name
    email: Email
    password: str = Field(max_length=256)

    @model_validator(mode="after")
    def _pw(self):
        if p := password_problem(self.password, self.email):
            raise ValueError(p)
        return self


class ChangePasswordIn(In):
    current_password: str = Field(max_length=256)
    new_password: str = Field(max_length=256)


class ProfileIn(In):
    full_name: Name


class UserOut(Out):
    id: str
    email: str
    full_name: str
    role: Role
    vendor_id: str | None
    vendor_name: str | None = None
    is_active: bool
    must_change_password: bool
    last_login_at: datetime | None
    created_at: datetime


class SessionOut(BaseModel):
    user: UserOut
    csrf_token: str
    expires_at: datetime


class TokenOut(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int


class UserCreate(In):
    email: Email
    full_name: Name
    role: Role
    vendor_id: str | None = None
    temporary_password: str = Field(max_length=256)

    @model_validator(mode="after")
    def _check(self):
        if (self.role == Role.vendor) != bool(self.vendor_id):
            raise ValueError("Choose a vendor for vendor users, and only for them")
        if p := password_problem(self.temporary_password, self.email):
            raise ValueError(p)
        return self


class UserUpdate(In):
    full_name: Name | None = None
    is_active: bool | None = None
    temporary_password: str | None = Field(default=None, max_length=256)


# ---- vendors
class VendorCreate(In):
    company_name: Company
    contact_person: Name
    email: Email
    industry: Industry
    website: Url = None
    description: LongText = ""
    criticality: Criticality = Criticality.medium
    data_access_level: DataAccess = DataAccess.internal


class NoNulls(In):
    @model_validator(mode="after")
    def _no_nulls(self):
        for k in self.model_fields_set - {"website"}:
            if getattr(self, k) is None:
                raise ValueError(f"{k} cannot be empty")
        return self


class VendorUpdate(NoNulls):
    company_name: Company | None = None
    contact_person: Name | None = None
    email: Email | None = None
    industry: Industry | None = None
    website: Url = None
    description: LongText | None = None
    criticality: Criticality | None = None
    data_access_level: DataAccess | None = None
    status: VendorStatus | None = None


class VendorSelfUpdate(NoNulls):
    """What a vendor may change about itself. Criticality and data access stay with the customer."""
    contact_person: Name | None = None
    email: Email | None = None
    industry: Industry | None = None
    website: Url = None
    description: LongText | None = None


class ScoreSummary(BaseModel):
    assessment_id: str
    risk_score: int | None
    compliance_score: int | None
    risk_level: RiskLevel | None
    confirmed_risk: int
    unverified_risk: int
    evidence_confidence: int | None
    completeness: int
    low_max: int
    medium_max: int
    completed_at: datetime | None


class VendorProfile(Out):
    id: str
    company_name: str
    contact_person: str
    email: str
    industry: str
    website: str | None
    description: str
    status: VendorStatus
    registration_date: date


class VendorOut(VendorProfile):
    criticality: Criticality
    data_access_level: DataAccess
    created_at: datetime
    updated_at: datetime
    assessment_status: str
    latest_assessment_id: str | None
    has_open_assessment: bool
    due_date: date | None
    rating: ScoreSummary | None


# ---- questionnaires
class QuestionOut(Out):
    id: str
    category: str
    text: str
    help_text: str
    position: int
    is_required: bool
    is_active: bool
    control_id: str


class QuestionnaireOut(Out):
    id: str
    title: str
    version: str
    description: str
    is_active: bool
    question_count: int = 0


class QuestionnaireDetail(QuestionnaireOut):
    questions: list[QuestionOut]


class QuestionCreate(In):
    control_id: str
    category: Name
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=8, max_length=500)]
    help_text: LongText = ""
    is_required: bool = True


class QuestionUpdate(NoNulls):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=8, max_length=500)] | None = None
    help_text: LongText | None = None
    is_required: bool | None = None
    is_active: bool | None = None


class AnswerIn(In):
    question_id: str
    answer: AnswerValue | None
    comment: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] = ""


class AnswersIn(In):
    answers: list[AnswerIn] = Field(max_length=300)


class AnswerOut(BaseModel):
    question_id: str
    category: str
    text: str
    help_text: str
    is_required: bool
    answer: AnswerValue | None
    comment: str


# ---- assessments
class AssessmentCreate(In):
    vendor_id: str
    questionnaire_id: str | None = None
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=160)] | None = None
    due_date: date | None = None

    @field_validator("due_date")
    @classmethod
    def _future(cls, v):
        if v and v < date.today():
            raise ValueError("Choose today or a later date")
        return v


class Progress(BaseModel):
    answered: int
    total: int
    percent: int


class AssessmentOut(BaseModel):
    id: str
    title: str
    vendor_id: str
    vendor_name: str
    questionnaire_title: str
    status: AssessmentStatus
    due_date: date | None
    created_at: datetime
    submitted_at: datetime | None
    completed_at: datetime | None
    return_note: str | None
    results_released: bool
    progress: Progress
    rating: ScoreSummary | None = Field(None, description="Hidden from vendors until the results are released")


class AssessmentDetail(AssessmentOut):
    answers: list[AnswerOut]


class ControlResultOut(BaseModel):
    id: str
    key: str
    name: str
    category: str
    weight: float
    ai_status: ControlStatus
    validated_status: ControlStatus | None
    status: ControlStatus
    evidence_basis: EvidenceBasis
    rationale: str
    risk_explanation: str
    evidence: list[dict]
    analyst_note: str


class FindingOut(BaseModel):
    id: str
    finding_type: FindingType
    severity: Severity
    control_key: str
    control_name: str
    title: str
    description: str
    evidence: list[dict]
    recommendation: str
    review_status: ReviewStatus
    review_note: str


class AnalysisRunOut(Out):
    id: str
    provider: str
    model_id: str
    is_simulated: bool
    status: str
    error_code: str | None
    warnings: list[str]
    duration_ms: int
    created_at: datetime


class ResultsOut(BaseModel):
    assessment: AssessmentOut
    is_simulated: bool
    provisional: bool
    reviewer: str | None
    analyst_summary: str | None
    score: dict | None
    controls: list[ControlResultOut]
    findings: list[FindingOut]
    runs: list[AnalysisRunOut]


class ControlValidateIn(In):
    status: ControlStatus
    note: LongText = ""


class FindingReviewIn(In):
    review_status: Literal["approved", "rejected", "pending"]
    note: LongText = ""


class CompleteIn(In):
    summary: LongText = ""


class ReturnIn(In):
    note: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=2000)]


class ReleaseIn(In):
    released: bool


# ---- documents, reports
class DocumentOut(Out):
    id: str
    vendor_id: str
    vendor_name: str = ""
    document_type: DocumentType
    original_filename: str
    size_bytes: int
    page_count: int
    sha256: str
    extraction_status: ExtractionStatus
    created_at: datetime


class ReportOut(BaseModel):
    id: str
    assessment_id: str
    assessment_title: str
    vendor_id: str
    vendor_name: str
    version: int
    risk_score: int | None
    risk_level: RiskLevel | None
    results_released: bool
    generated_by: str
    created_at: datetime


class ReportDetail(ReportOut):
    content: dict


# ---- settings, audit
class ControlWeight(In):
    key: str
    weight: float = Field(ge=0, le=100)


class ScoringIn(In):
    low_max: int = Field(ge=0, le=98)
    medium_max: int = Field(ge=1, le=99)
    partial_credit: float = Field(ge=0, le=1)
    insufficient_credit: float = Field(ge=0, le=1)
    weights: list[ControlWeight] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def _check(self):
        if self.low_max >= self.medium_max:
            raise ValueError("The low limit must be below the medium limit")
        if self.insufficient_credit > self.partial_credit:
            raise ValueError("Insufficient evidence cannot earn more credit than partial implementation")
        if abs(sum(w.weight for w in self.weights) - 100) > 0.01:
            raise ValueError("Weights must add up to 100")
        if len({w.key for w in self.weights}) != len(self.weights):
            raise ValueError("Each control can appear once")
        return self


class ControlOut(Out):
    id: str
    key: str
    name: str
    category: str
    description: str
    weight: float


class ScoringOut(BaseModel):
    low_max: int
    medium_max: int
    partial_credit: float
    insufficient_credit: float
    controls: list[ControlOut]


class AuditOut(Out):
    id: str
    created_at: datetime
    user_email: str
    user_role: str
    action: str
    outcome: str
    entity_type: str
    entity_id: str
    summary: str
    ip_address: str
