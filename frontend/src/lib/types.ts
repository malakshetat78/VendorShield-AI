export type Role = "admin" | "analyst" | "vendor";
export type RiskLevel = "low" | "medium" | "high";
export type VendorStatus = "pending_approval" | "active" | "inactive";
export type AssessmentStatus = "assigned" | "in_progress" | "submitted" | "under_review" | "completed";
export type Answer = "yes" | "no" | "partially" | "not_applicable";
export type ControlStatus = "implemented" | "partially_implemented" | "not_implemented" | "insufficient_evidence" | "not_applicable";
export type FindingType = "confirmed_gap" | "missing_evidence" | "insufficient_documentation" | "inconsistency";
export type Severity = "low" | "medium" | "high" | "critical";

export interface User {
  id: string; email: string; full_name: string; role: Role; vendor_id: string | null; vendor_name: string | null;
  is_active: boolean; must_change_password: boolean; last_login_at: string | null; created_at: string;
}
export interface Session { user: User; csrf_token: string; expires_at: string }
export interface Page<T> { items: T[]; total: number; page: number; page_size: number }

export interface Rating {
  assessment_id: string; risk_score: number | null; compliance_score: number | null; risk_level: RiskLevel | null;
  confirmed_risk: number; unverified_risk: number; evidence_confidence: number | null; completeness: number;
  low_max: number; medium_max: number; completed_at: string | null;
}
export interface VendorProfile {
  id: string; company_name: string; contact_person: string; email: string; industry: string; website: string | null;
  description: string; status: VendorStatus; registration_date: string;
}
export interface Vendor extends VendorProfile {
  criticality: Severity; data_access_level: string; assessment_status: string; latest_assessment_id: string | null;
  has_open_assessment: boolean; due_date: string | null; rating: Rating | null;
}
export interface Assessment {
  id: string; title: string; vendor_id: string; vendor_name: string; questionnaire_title: string; status: AssessmentStatus;
  due_date: string | null; created_at: string; submitted_at: string | null; completed_at: string | null; return_note: string | null;
  results_released: boolean; progress: { answered: number; total: number; percent: number }; rating: Rating | null;
}
export interface AnswerRow {
  question_id: string; category: string; text: string; help_text: string; is_required: boolean; answer: Answer | null; comment: string;
}
export interface AssessmentDetail extends Assessment { answers: AnswerRow[] }
export interface Evidence {
  source: "questionnaire" | "document"; quote: string; answer?: string; comment?: string; document_id?: string; filename?: string;
  page?: number; stance?: "supports" | "contradicts" | "partial";
}
export interface ControlResult {
  id: string; key: string; name: string; category: string; weight: number; ai_status: ControlStatus; validated_status: ControlStatus | null;
  status: ControlStatus; evidence_basis: string; rationale: string; risk_explanation: string; evidence: Evidence[]; analyst_note: string;
}
export interface Finding {
  id: string; finding_type: FindingType; severity: Severity; control_key: string; control_name: string; title: string; description: string;
  evidence: Evidence[]; recommendation: string; review_status: "pending" | "approved" | "rejected"; review_note: string;
}
export interface ScoreRow {
  key: string; name: string; weight: number; status: ControlStatus; evidence_basis: string; effective_weight: number; credit: number | null;
  points_earned: number; risk_points: number;
}
export interface Score {
  risk_score: number | null; compliance_score: number | null; risk_level: RiskLevel | null; confirmed_risk: number; unverified_risk: number;
  evidence_confidence: number | null; completeness: number; answered: number; total_questions: number; explanation: string[]; controls: ScoreRow[];
  config: { low_max: number; medium_max: number; partial_credit: number; insufficient_credit: number };
}
export interface Run {
  id: string; provider: string; model_id: string; is_simulated: boolean; status: "succeeded" | "failed"; error_code: string | null;
  warnings: string[]; duration_ms: number; created_at: string;
}
export interface Results {
  assessment: Assessment; is_simulated: boolean; provisional: boolean; reviewer: string | null; analyst_summary: string | null;
  score: Score | null; controls: ControlResult[]; findings: Finding[]; runs: Run[];
}
export interface Doc {
  id: string; vendor_id: string; vendor_name: string; document_type: string; original_filename: string; size_bytes: number; page_count: number;
  extraction_status: "extracted" | "no_text" | "failed"; created_at: string;
}
export interface Report {
  id: string; assessment_id: string; assessment_title: string; vendor_id: string; vendor_name: string; version: number; risk_score: number | null;
  risk_level: RiskLevel | null; results_released: boolean; generated_by: string; created_at: string;
}
export interface ReportContent {
  vendor: Record<string, string | null>; assessment: Record<string, string | null>; generated_by: string;
  review: { status: string; reviewer: string; summary: string; rejected_findings: number };
  analysis: { provider: string; model_id: string; is_simulated: boolean } | null; score: Score;
  controls: { name: string; category: string; weight: number; status: ControlStatus; evidence_basis: string; rationale: string; risk_explanation: string; analyst_note: string }[];
  findings: { type: FindingType; severity: Severity; control: string; title: string; description: string; evidence: Evidence[]; recommendation: string }[];
}
export interface AuditEntry {
  id: string; created_at: string; user_email: string; user_role: string; action: string; outcome: string; summary: string; ip_address: string;
}
export interface ScoringSettings {
  low_max: number; medium_max: number; partial_credit: number; insufficient_credit: number;
  controls: { id: string; key: string; name: string; category: string; description: string; weight: number }[];
}
