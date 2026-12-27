export const date = (v: string | null | undefined) =>
  v ? new Date(v.length === 10 ? `${v}T00:00:00` : v).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" }) : "";
export const dateTime = (v: string) =>
  new Date(v).toLocaleString("en-GB", { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
export const ago = (v: string) => {
  const m = Math.round((Date.now() - new Date(v).getTime()) / 60000);
  if (m < 1) return "just now";
  if (m < 60) return `${m} min ago`;
  if (m < 1440) return `${Math.round(m / 60)} h ago`;
  if (m < 2 * 1440) return "yesterday";
  return m < 14 * 1440 ? `${Math.floor(m / 1440)} days ago` : date(v);
};
export const size = (b: number) => (b < 1024 * 1024 ? `${Math.max(1, Math.round(b / 1024))} KB` : `${(b / 1048576).toFixed(1)} MB`);
export const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
export const overdue = (d: string | null, status: string) =>
  !!d && ["assigned", "in_progress"].includes(status) && new Date(`${d}T23:59:59`) < new Date();

export const LABEL: Record<string, string> = {
  low: "Low", medium: "Medium", high: "High", critical: "Critical",
  none: "None", public: "Public", internal: "Internal", confidential: "Confidential", restricted: "Restricted",
  pending_approval: "Waiting for approval", active: "Active", inactive: "Deactivated",
  not_assessed: "Not assessed", assigned: "Assigned", in_progress: "In progress", submitted: "Submitted", under_review: "Under review", completed: "Completed",
  yes: "Yes", no: "No", partially: "Partially", unanswered: "Not answered",
  implemented: "Implemented", partially_implemented: "Partially implemented", not_implemented: "Not implemented",
  insufficient_evidence: "Insufficient evidence", not_applicable: "Not applicable",
  confirmed_gap: "Confirmed security gap", missing_evidence: "Missing evidence", insufficient_documentation: "Insufficient documentation",
  inconsistency: "Inconsistency",
  security_policy: "Security policy", backup_policy: "Backup policy", access_control_policy: "Access control policy",
  incident_response_plan: "Incident response plan", encryption_policy: "Encryption policy", vulnerability_report: "Vulnerability assessment report", other: "Other document",
  corroborated: "Answer and document agree", document_only: "Document only", questionnaire_only: "Questionnaire only", conflicting: "Sources conflict",
  admin: "Admin", analyst: "Security analyst", vendor: "Vendor",
  pending: "Not reviewed", approved: "Approved", rejected: "Rejected",
};
export const label = (k: string | null | undefined) => (k ? (LABEL[k] ?? k.replace(/_/g, " ")) : "");
