import { AlertOctagon, AlertTriangle, CheckCircle2, CircleDashed, CircleHelp, CircleMinus, CircleSlash2, Clock, FileCheck2, Search, ShieldCheck, XCircle, type LucideIcon } from "lucide-react";
import { label } from "../lib/format";
import type { ControlStatus, Rating, RiskLevel } from "../lib/types";

export const RISK_FILL: Record<RiskLevel, string> = { low: "#0b8a55", medium: "#e09a00", high: "#d0353d" };
export const STATUS_FILL: Record<ControlStatus, string> = {
  implemented: "#0b8a55", partially_implemented: "#e09a00", not_implemented: "#d0353d", insufficient_evidence: "#8494aa", not_applicable: "#dbe2eb",
};
const RISK: Record<RiskLevel, { icon: LucideIcon; cls: string }> = {
  low: { icon: ShieldCheck, cls: "text-low" }, medium: { icon: AlertTriangle, cls: "text-medium" }, high: { icon: AlertOctagon, cls: "text-high" },
};

export function RiskBadge({ level }: { level: RiskLevel | null | undefined }) {
  if (!level) return <span className="inline-flex items-center gap-1.5 whitespace-nowrap text-muted"><CircleDashed size={16} />Not rated</span>;
  const { icon: Icon, cls } = RISK[level];
  return <span className={`inline-flex items-center gap-1.5 whitespace-nowrap font-semibold ${cls}`}><Icon size={16} aria-hidden />{label(level)} risk</span>;
}

type TrackData = Pick<Rating, "risk_score" | "risk_level" | "confirmed_risk" | "unverified_risk" | "low_max" | "medium_max">;

/** The 100-point risk scale. Solid is confirmed risk, hatched is risk that could not be verified, ticks are the thresholds. */
export function RiskTrack({ r, tall }: { r: TrackData; tall?: boolean }) {
  if (r.risk_score == null || !r.risk_level) return null;
  const c = RISK_FILL[r.risk_level];
  const text = `Risk ${r.risk_score} of 100. ${r.confirmed_risk} confirmed, ${r.unverified_risk} unverified.`;
  return (
    <div role="img" aria-label={text} title={text} className={tall ? "pt-1 pb-6" : ""}>
      <div className={`relative w-full rounded-[2px] bg-[#e3e8ef] ${tall ? "h-5" : "h-2"}`}>
        <div className="absolute inset-y-0 left-0 rounded-l-[2px] transition-[width] duration-300" style={{ width: `${r.confirmed_risk}%`, background: c }} />
        {r.unverified_risk > 0 && (
          <div className="absolute inset-y-0 transition-all duration-300" style={{
            left: `${r.confirmed_risk}%`, width: `${r.unverified_risk}%`, boxShadow: `inset 0 0 0 1px ${c}`,
            background: `repeating-linear-gradient(135deg, ${c} 0 ${tall ? 2 : 1.5}px, #fff ${tall ? 2 : 1.5}px ${tall ? 6 : 4}px)`,
          }} />
        )}
        {[r.low_max, r.medium_max].map((v, i) => (
          <div key={i} className={`absolute w-px bg-navy ${tall ? "-inset-y-1.5" : "-inset-y-0.5"}`} style={{ left: `${v}%` }}>
            {tall && <span className="num absolute top-full left-1/2 mt-0.5 -translate-x-1/2 whitespace-nowrap text-xs text-muted">{i ? "Medium" : "Low"} to {v}</span>}
          </div>
        ))}
      </div>
    </div>
  );
}

export function TrackLegend({ level }: { level: RiskLevel }) {
  const c = RISK_FILL[level];
  return (
    <p className="flex flex-wrap gap-x-5 gap-y-1 text-sm text-muted">
      <span className="flex items-center gap-2"><i className="h-3 w-5" style={{ background: c }} />Confirmed risk</span>
      <span className="flex items-center gap-2"><i className="h-3 w-5" style={{ boxShadow: `inset 0 0 0 1px ${c}`, background: `repeating-linear-gradient(135deg, ${c} 0 1.5px, #fff 1.5px 4px)` }} />Could not be verified</span>
    </p>
  );
}

export function RiskCell({ r }: { r: Rating | null }) {
  if (!r || r.risk_score == null) return <RiskBadge level={null} />;
  return (
    <div className="w-44">
      <div className="mb-1.5 flex items-baseline justify-between gap-2"><RiskBadge level={r.risk_level} /><span className="num font-semibold">{r.risk_score}</span></div>
      <RiskTrack r={r} />
    </div>
  );
}

const CONTROL: Record<ControlStatus, { icon: LucideIcon; cls: string }> = {
  implemented: { icon: CheckCircle2, cls: "text-low" }, partially_implemented: { icon: CircleMinus, cls: "text-medium" },
  not_implemented: { icon: XCircle, cls: "text-high" }, insufficient_evidence: { icon: CircleHelp, cls: "text-[#4c5d74]" },
  not_applicable: { icon: CircleSlash2, cls: "text-muted" },
};
export function ControlStatusLabel({ s }: { s: ControlStatus }) {
  const { icon: Icon, cls } = CONTROL[s];
  return <span className={`inline-flex items-center gap-1.5 font-semibold ${cls}`}><Icon size={16} className="shrink-0" aria-hidden />{label(s)}</span>;
}

const STAGE: Record<string, { icon: LucideIcon; cls: string }> = {
  assigned: { icon: Clock, cls: "text-ink" }, in_progress: { icon: Clock, cls: "text-blue-dark" }, submitted: { icon: FileCheck2, cls: "text-blue-dark" },
  under_review: { icon: Search, cls: "text-medium" }, completed: { icon: CheckCircle2, cls: "text-low" }, not_assessed: { icon: CircleDashed, cls: "text-muted" },
};
export function StageLabel({ s }: { s: string }) {
  const { icon: Icon, cls } = STAGE[s] ?? STAGE.not_assessed;
  return <span className={`inline-flex items-center gap-1.5 whitespace-nowrap ${cls}`}><Icon size={16} aria-hidden />{label(s)}</span>;
}

export function SeverityTag({ s }: { s: string }) {
  const c = s === "critical" ? "bg-high text-white" : s === "high" ? "bg-high-wash text-high" : s === "medium" ? "bg-medium-wash text-medium" : "bg-page text-muted";
  return <span className={`inline-block whitespace-nowrap rounded px-2 py-0.5 text-sm font-semibold ${c}`}>{label(s)}</span>;
}
