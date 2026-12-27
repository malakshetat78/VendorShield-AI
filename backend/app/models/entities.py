from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    JSON, Boolean, CheckConstraint, Date, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, IdMixin, TimestampMixin, UTCDateTime, enum_col, utcnow
from app.models.enums import (
    AnalysisStatus, AnswerValue, AssessmentStatus, ControlStatus, Criticality, DataAccess, DocumentType, EvidenceBasis,
    ExtractionStatus, FindingType, ReviewStatus, RiskLevel, Role, Severity, VendorStatus,
)


class Vendor(IdMixin, TimestampMixin, Base):
    __tablename__ = "vendors"
    company_name: Mapped[str] = mapped_column(String(160), unique=True)
    contact_person: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(254))
    industry: Mapped[str] = mapped_column(String(80), index=True)
    website: Mapped[str | None] = mapped_column(String(300))
    description: Mapped[str] = mapped_column(Text, default="")
    criticality: Mapped[Criticality] = mapped_column(enum_col(Criticality, "criticality"), default=Criticality.medium)
    data_access_level: Mapped[DataAccess] = mapped_column(enum_col(DataAccess, "data_access"), default=DataAccess.internal)
    status: Mapped[VendorStatus] = mapped_column(enum_col(VendorStatus, "status"), default=VendorStatus.active, index=True)
    registration_date: Mapped[date] = mapped_column(Date, default=lambda: utcnow().date())
    assessments: Mapped[list["Assessment"]] = relationship(back_populates="vendor", order_by="Assessment.created_at.desc()")
    documents: Mapped[list["Document"]] = relationship(back_populates="vendor")
    users: Mapped[list["User"]] = relationship(back_populates="vendor")


class User(IdMixin, TimestampMixin, Base):
    __tablename__ = "users"
    email: Mapped[str] = mapped_column(String(254), unique=True)  # stored lowercase
    full_name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[Role] = mapped_column(enum_col(Role, "role"), index=True)
    vendor_id: Mapped[str | None] = mapped_column(ForeignKey("vendors.id", ondelete="RESTRICT"), index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=False)
    token_version: Mapped[int] = mapped_column(Integer, default=0)  # bump to end every session of this user
    last_login_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    vendor: Mapped[Vendor | None] = relationship(back_populates="users")
    __table_args__ = (
        CheckConstraint("(role = 'vendor' AND vendor_id IS NOT NULL) OR (role <> 'vendor' AND vendor_id IS NULL)",
                        name="vendor_role_has_vendor"),
    )


class RevokedToken(Base):
    __tablename__ = "revoked_tokens"
    jti: Mapped[str] = mapped_column(String(32), primary_key=True)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime, index=True)


class SecurityControl(IdMixin, Base):
    __tablename__ = "security_controls"
    key: Mapped[str] = mapped_column(String(60), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    category: Mapped[str] = mapped_column(String(80))
    description: Mapped[str] = mapped_column(Text)
    risk_text: Mapped[str] = mapped_column(Text)
    recommendation_text: Mapped[str] = mapped_column(Text)
    weight: Mapped[float] = mapped_column(Float, default=0)
    position: Mapped[int] = mapped_column(Integer, default=0)
    __table_args__ = (CheckConstraint("weight >= 0 AND weight <= 100", name="weight_range"),)


class ScoringSettings(Base):
    __tablename__ = "scoring_settings"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    low_max: Mapped[int] = mapped_column(Integer, default=30)
    medium_max: Mapped[int] = mapped_column(Integer, default=60)
    partial_credit: Mapped[float] = mapped_column(Float, default=0.5)
    insufficient_credit: Mapped[float] = mapped_column(Float, default=0.0)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)
    __table_args__ = (
        CheckConstraint("id = 1", name="singleton"),
        CheckConstraint("low_max >= 0 AND low_max < medium_max AND medium_max < 100", name="threshold_order"),
        CheckConstraint("partial_credit BETWEEN 0 AND 1", name="partial_range"),
        CheckConstraint("insufficient_credit BETWEEN 0 AND 1", name="insufficient_range"),
    )


class Questionnaire(IdMixin, TimestampMixin, Base):
    __tablename__ = "questionnaires"
    title: Mapped[str] = mapped_column(String(160))
    version: Mapped[str] = mapped_column(String(20), default="1.0")
    description: Mapped[str] = mapped_column(Text, default="")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    questions: Mapped[list["Question"]] = relationship(back_populates="questionnaire", order_by="Question.position")
    __table_args__ = (UniqueConstraint("title", "version", name="uq_questionnaires_title_version"),)


class Question(IdMixin, Base):
    __tablename__ = "questions"
    questionnaire_id: Mapped[str] = mapped_column(ForeignKey("questionnaires.id", ondelete="CASCADE"), index=True)
    control_id: Mapped[str] = mapped_column(ForeignKey("security_controls.id", ondelete="RESTRICT"), index=True)
    category: Mapped[str] = mapped_column(String(80))
    text: Mapped[str] = mapped_column(Text)
    help_text: Mapped[str] = mapped_column(Text, default="")
    position: Mapped[int] = mapped_column(Integer)
    is_required: Mapped[bool] = mapped_column(Boolean, default=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    questionnaire: Mapped[Questionnaire] = relationship(back_populates="questions")
    control: Mapped[SecurityControl] = relationship()


class Assessment(IdMixin, TimestampMixin, Base):
    __tablename__ = "assessments"
    vendor_id: Mapped[str] = mapped_column(ForeignKey("vendors.id", ondelete="RESTRICT"), index=True)
    questionnaire_id: Mapped[str] = mapped_column(ForeignKey("questionnaires.id", ondelete="RESTRICT"))
    assigned_by_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    reviewed_by_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    title: Mapped[str] = mapped_column(String(160))
    status: Mapped[AssessmentStatus] = mapped_column(enum_col(AssessmentStatus, "status"), default=AssessmentStatus.assigned, index=True)
    due_date: Mapped[date | None] = mapped_column(Date)
    submitted_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    analyzed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    completed_at: Mapped[datetime | None] = mapped_column(UTCDateTime, index=True)
    return_note: Mapped[str | None] = mapped_column(Text)
    analyst_summary: Mapped[str | None] = mapped_column(Text)
    results_released: Mapped[bool] = mapped_column(Boolean, default=False)
    risk_score: Mapped[int | None] = mapped_column(Integer)
    compliance_score: Mapped[int | None] = mapped_column(Integer)
    risk_level: Mapped[RiskLevel | None] = mapped_column(enum_col(RiskLevel, "risk_level"), index=True)
    score_detail: Mapped[dict | None] = mapped_column(JSON)
    vendor: Mapped[Vendor] = relationship(back_populates="assessments")
    questionnaire: Mapped[Questionnaire] = relationship()
    reviewed_by: Mapped[User | None] = relationship(foreign_keys=[reviewed_by_id])
    answers: Mapped[list["QuestionnaireAnswer"]] = relationship(cascade="all, delete-orphan")
    analyses: Mapped[list["AIAnalysisResult"]] = relationship(cascade="all, delete-orphan", order_by="AIAnalysisResult.created_at.desc()")
    control_results: Mapped[list["ControlResult"]] = relationship(cascade="all, delete-orphan")
    findings: Mapped[list["RiskFinding"]] = relationship(cascade="all, delete-orphan")
    recommendations: Mapped[list["RiskRecommendation"]] = relationship(cascade="all, delete-orphan")
    reports: Mapped[list["AssessmentReport"]] = relationship(cascade="all, delete-orphan", order_by="AssessmentReport.version.desc()")
    __table_args__ = (
        CheckConstraint("risk_score IS NULL OR (risk_score BETWEEN 0 AND 100)", name="risk_range"),
        CheckConstraint("compliance_score IS NULL OR (compliance_score BETWEEN 0 AND 100)", name="compliance_range"),
        Index("ix_assessments_vendor_status", "vendor_id", "status"),
    )


class QuestionnaireAnswer(IdMixin, TimestampMixin, Base):
    __tablename__ = "questionnaire_answers"
    assessment_id: Mapped[str] = mapped_column(ForeignKey("assessments.id", ondelete="CASCADE"), index=True)
    question_id: Mapped[str] = mapped_column(ForeignKey("questions.id", ondelete="RESTRICT"))
    answer: Mapped[AnswerValue] = mapped_column(enum_col(AnswerValue, "answer"))
    comment: Mapped[str] = mapped_column(Text, default="")
    answered_by_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    question: Mapped[Question] = relationship()
    __table_args__ = (UniqueConstraint("assessment_id", "question_id", name="uq_answers_assessment_question"),)


class Document(IdMixin, TimestampMixin, Base):
    __tablename__ = "documents"
    vendor_id: Mapped[str] = mapped_column(ForeignKey("vendors.id", ondelete="RESTRICT"), index=True)
    uploaded_by_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    document_type: Mapped[DocumentType] = mapped_column(enum_col(DocumentType, "document_type"))
    original_filename: Mapped[str] = mapped_column(String(200))
    storage_key: Mapped[str] = mapped_column(String(300), unique=True)
    content_type: Mapped[str] = mapped_column(String(80))
    size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    page_count: Mapped[int] = mapped_column(Integer, default=0)
    extraction_status: Mapped[ExtractionStatus] = mapped_column(enum_col(ExtractionStatus, "extraction_status"))
    extracted_pages: Mapped[list] = mapped_column(JSON, default=list, deferred=True)  # text per page, untrusted
    vendor: Mapped[Vendor] = relationship(back_populates="documents")
    __table_args__ = (CheckConstraint("size_bytes > 0", name="size_positive"),)


class AIAnalysisResult(IdMixin, Base):
    __tablename__ = "ai_analysis_results"
    assessment_id: Mapped[str] = mapped_column(ForeignKey("assessments.id", ondelete="CASCADE"), index=True)
    requested_by_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    provider: Mapped[str] = mapped_column(String(40))
    model_id: Mapped[str] = mapped_column(String(200))
    is_simulated: Mapped[bool] = mapped_column(Boolean)
    status: Mapped[AnalysisStatus] = mapped_column(enum_col(AnalysisStatus, "status"))
    error_code: Mapped[str | None] = mapped_column(String(60))
    raw_result: Mapped[dict | None] = mapped_column(JSON)
    warnings: Mapped[list] = mapped_column(JSON, default=list)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class ControlResult(IdMixin, Base):
    __tablename__ = "control_results"
    assessment_id: Mapped[str] = mapped_column(ForeignKey("assessments.id", ondelete="CASCADE"), index=True)
    analysis_id: Mapped[str] = mapped_column(ForeignKey("ai_analysis_results.id", ondelete="CASCADE"))
    control_id: Mapped[str] = mapped_column(ForeignKey("security_controls.id", ondelete="RESTRICT"))
    ai_status: Mapped[ControlStatus] = mapped_column(enum_col(ControlStatus, "ai_status"))
    validated_status: Mapped[ControlStatus | None] = mapped_column(enum_col(ControlStatus, "validated_status"))
    evidence_basis: Mapped[EvidenceBasis] = mapped_column(enum_col(EvidenceBasis, "evidence_basis"))
    rationale: Mapped[str] = mapped_column(Text)
    risk_explanation: Mapped[str] = mapped_column(Text, default="")
    evidence: Mapped[list] = mapped_column(JSON, default=list)
    analyst_note: Mapped[str] = mapped_column(Text, default="")
    validated_by_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    validated_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    control: Mapped[SecurityControl] = relationship()
    __table_args__ = (UniqueConstraint("assessment_id", "control_id", name="uq_control_results_assessment_control"),)


class RiskFinding(IdMixin, Base):
    __tablename__ = "risk_findings"
    assessment_id: Mapped[str] = mapped_column(ForeignKey("assessments.id", ondelete="CASCADE"), index=True)
    control_id: Mapped[str] = mapped_column(ForeignKey("security_controls.id", ondelete="RESTRICT"))
    finding_type: Mapped[FindingType] = mapped_column(enum_col(FindingType, "finding_type"))
    severity: Mapped[Severity] = mapped_column(enum_col(Severity, "severity"))
    title: Mapped[str] = mapped_column(String(240))
    description: Mapped[str] = mapped_column(Text)
    evidence: Mapped[list] = mapped_column(JSON, default=list)
    review_status: Mapped[ReviewStatus] = mapped_column(enum_col(ReviewStatus, "review_status"), default=ReviewStatus.pending)
    review_note: Mapped[str] = mapped_column(Text, default="")
    reviewed_by_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    reviewed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    control: Mapped[SecurityControl] = relationship()


class RiskRecommendation(IdMixin, Base):
    __tablename__ = "risk_recommendations"
    assessment_id: Mapped[str] = mapped_column(ForeignKey("assessments.id", ondelete="CASCADE"), index=True)
    finding_id: Mapped[str] = mapped_column(ForeignKey("risk_findings.id", ondelete="CASCADE"), index=True)
    control_id: Mapped[str] = mapped_column(ForeignKey("security_controls.id", ondelete="RESTRICT"))
    priority: Mapped[Severity] = mapped_column(enum_col(Severity, "priority"))
    action: Mapped[str] = mapped_column(Text)
    control: Mapped[SecurityControl] = relationship()


class AssessmentReport(IdMixin, Base):
    __tablename__ = "assessment_reports"
    assessment_id: Mapped[str] = mapped_column(ForeignKey("assessments.id", ondelete="CASCADE"), index=True)
    vendor_id: Mapped[str] = mapped_column(ForeignKey("vendors.id", ondelete="RESTRICT"), index=True)
    generated_by_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    version: Mapped[int] = mapped_column(Integer)
    storage_key: Mapped[str] = mapped_column(String(300), unique=True)
    content: Mapped[dict] = mapped_column(JSON)  # frozen copy of what the PDF says
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    assessment: Mapped[Assessment] = relationship(back_populates="reports")
    __table_args__ = (UniqueConstraint("assessment_id", "version", name="uq_reports_assessment_version"),)


class AuditLog(IdMixin, Base):
    """Append-only. No foreign keys, so entries outlive the rows they describe."""
    __tablename__ = "audit_logs"
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)
    user_id: Mapped[str | None] = mapped_column(String(36), index=True)
    user_email: Mapped[str] = mapped_column(String(254), default="")
    user_role: Mapped[str] = mapped_column(String(20), default="")
    action: Mapped[str] = mapped_column(String(60), index=True)
    outcome: Mapped[str] = mapped_column(String(20), default="success", index=True)
    entity_type: Mapped[str] = mapped_column(String(40), default="")
    entity_id: Mapped[str] = mapped_column(String(80), default="")
    vendor_id: Mapped[str | None] = mapped_column(String(36), index=True)
    summary: Mapped[str] = mapped_column(String(400), default="")
    ip_address: Mapped[str] = mapped_column(String(64), default="")
