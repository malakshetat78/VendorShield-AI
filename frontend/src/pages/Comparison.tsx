import { ArrowDown, ArrowUp } from "lucide-react";
import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { ControlStatusLabel, RiskBadge, RiskCell, RiskTrack, StageLabel } from "../components/risk";
import { Button, Empty, Input, LoadError, Loading, PageHeader, Panel, Select } from "../components/ui";
import { useApi } from "../lib/api";
import { label, plural } from "../lib/format";
import type { ControlStatus, Rating } from "../lib/types";

interface Row {
  vendor_id: string; company_name: string; industry: string; criticality: string; data_access_level: string; assessment_status: string; rating: Rating | null;
  controls: Record<string, ControlStatus>; missing_controls: string[]; unverified_controls: string[];
}
type Key = "company_name" | "risk" | "compliance" | "missing" | "completeness" | "status";
const MAX = 4;
const STAGES = ["not_assessed", "assigned", "in_progress", "submitted", "under_review", "completed"];

export default function Comparison() {
  const { data, error, reload } = useApi<{ controls: { key: string; name: string; weight: number }[]; vendors: Row[] }>("/comparison");
  const [text, setText] = useState("");
  const [f, setF] = useState({ level: "", industry: "", status: "" });
  const [sort, setSort] = useState<{ key: Key; desc: boolean }>({ key: "risk", desc: true });
  const [picked, setPicked] = useState<string[] | null>(null);
  const vendors = data?.vendors ?? [];
  // Start with the riskiest vendors selected, so the page is useful before anything is clicked
  const selected = picked ?? [...vendors].filter((v) => v.rating?.risk_score != null).sort((a, b) => b.rating!.risk_score! - a.rating!.risk_score!).slice(0, 3).map((v) => v.vendor_id);
  const rows = useMemo(() => {
    const val = (v: Row): string | number | null => ({ company_name: v.company_name.toLowerCase(), risk: v.rating?.risk_score ?? null, compliance: v.rating?.compliance_score ?? null, missing: v.rating ? v.missing_controls.length : null, completeness: v.rating?.completeness ?? null, status: STAGES.indexOf(v.assessment_status) })[sort.key];
    return vendors.filter((v) => (!f.level || (v.rating?.risk_level ?? "not_rated") === f.level) && (!f.industry || v.industry === f.industry) && (!f.status || v.assessment_status === f.status) && `${v.company_name} ${v.industry}`.toLowerCase().includes(text.toLowerCase()))
      .sort((a, b) => { const x = val(a), y = val(b); if (x === y) return a.company_name.localeCompare(b.company_name); if (x == null) return 1; if (y == null) return -1; return (x < y ? -1 : 1) * (sort.desc ? -1 : 1); });
  }, [vendors, text, f, sort]);
  if (error) return <LoadError message={error} retry={reload} />;
  if (!data) return <Loading />;
  const cols = selected.map((id) => vendors.find((v) => v.vendor_id === id)).filter((v): v is Row => !!v);
  const toggle = (id: string) => setPicked(selected.includes(id) ? selected.filter((x) => x !== id) : [...selected, id]);
  const th = (key: Key, name: string, right?: boolean) => (
    <th aria-sort={sort.key === key ? (sort.desc ? "descending" : "ascending") : "none"} className={right ? "!text-right" : ""}>
      <button type="button" className="inline-flex items-center gap-1 font-semibold hover:text-ink" onClick={() => setSort({ key, desc: sort.key === key ? !sort.desc : key !== "company_name" })}>{name}{sort.key === key && (sort.desc ? <ArrowDown size={14} /> : <ArrowUp size={14} />)}</button>
    </th>
  );
  return (
    <>
      <PageHeader title="Vendor comparison" sub={`Select up to ${MAX} vendors to compare their controls side by side. Scores come from each vendor's latest completed assessment.`} />
      <Panel title="Side by side" action={selected.length > 0 && <Button small variant="quiet" onClick={() => setPicked([])}>Clear selection</Button>} className="mb-6" flush>
        {!cols.length ? <Empty title="No vendors selected">Select vendors in the table below.</Empty> : (
          <div className="overflow-x-auto border-t border-line"><table className="data table-fixed" style={{ minWidth: `${9 + cols.length * 12.5}rem` }}>
            <colgroup><col className="w-36 sm:w-52" />{cols.map((v) => <col key={v.vendor_id} />)}</colgroup>
            <thead><tr className="align-top"><th className="sticky left-0 z-10 bg-white">Control</th>{cols.map((v) => <th key={v.vendor_id} className="!whitespace-normal !text-ink"><Link className="link" to={`/vendors/${v.vendor_id}`}>{v.company_name}</Link>
              {v.rating?.risk_level ? <div className="mt-2 font-normal"><div className="mb-1.5 flex items-baseline justify-between"><RiskBadge level={v.rating.risk_level} /><span className="num text-xl font-bold">{v.rating.risk_score}</span></div><RiskTrack r={v.rating} /></div> : <div className="mt-2"><RiskBadge level={null} /></div>}</th>)}</tr></thead>
            <tbody>{data.controls.map((c) => <tr key={c.key}><th scope="row" className="sticky left-0 z-10 !whitespace-normal bg-white !text-ink">{c.name}<span className="block font-normal text-muted">{c.weight ? `${c.weight}%` : "Not scored"}</span></th>{cols.map((v) => <td key={v.vendor_id}>{v.controls[c.key] ? <ControlStatusLabel s={v.controls[c.key]} /> : <span className="text-muted">No result</span>}</td>)}</tr>)}</tbody>
          </table></div>
        )}
      </Panel>
      <div className="mb-4 flex flex-wrap gap-2">
        <Input type="search" aria-label="Search vendors" placeholder="Search by name or industry" className="min-w-56 flex-1" value={text} onChange={(e) => setText(e.target.value)} />
        <Select aria-label="Risk" className="!w-auto" value={f.level} onChange={(e) => setF({ ...f, level: e.target.value })}><option value="">Risk: all</option><option value="high">High</option><option value="medium">Medium</option><option value="low">Low</option><option value="not_rated">Not rated</option></Select>
        <Select aria-label="Industry" className="!w-auto" value={f.industry} onChange={(e) => setF({ ...f, industry: e.target.value })}><option value="">Industry: all</option>{[...new Set(vendors.map((v) => v.industry))].sort().map((i) => <option key={i}>{i}</option>)}</Select>
        <Select aria-label="Assessment status" className="!w-auto" value={f.status} onChange={(e) => setF({ ...f, status: e.target.value })}><option value="">Assessment: all</option>{STAGES.map((s) => <option key={s} value={s}>{label(s)}</option>)}</Select>
      </div>
      <Panel flush>{!rows.length ? <Empty title="No vendors match these filters" /> : (
        <div className="overflow-x-auto"><table className="data"><thead><tr><th><span className="sr-only">Compare</span></th>{th("company_name", "Vendor")}{th("risk", "Risk score")}{th("compliance", "Compliance", true)}{th("missing", "Missing controls")}{th("completeness", "Answered", true)}{th("status", "Latest assessment")}</tr></thead>
          <tbody>{rows.map((v) => { const on = selected.includes(v.vendor_id); return (
            <tr key={v.vendor_id} className={on ? "bg-blue-wash" : ""}><td className="!pr-0"><input type="checkbox" className="size-4.5 accent-blue" aria-label={`Compare ${v.company_name}`} checked={on} disabled={!on && selected.length >= MAX} title={!on && selected.length >= MAX ? `You can compare ${MAX} at a time` : undefined} onChange={() => toggle(v.vendor_id)} /></td>
              <td><Link className="link" to={`/vendors/${v.vendor_id}`}>{v.company_name}</Link><div className="text-muted">{v.industry}</div></td><td><RiskCell r={v.rating} /></td><td className="num text-right font-semibold">{v.rating?.compliance_score ?? ""}</td>
              <td className="min-w-52">{!v.rating ? "" : v.missing_controls.length ? v.missing_controls.join(", ") : <span className="text-muted">None confirmed</span>}{v.unverified_controls.length > 0 && <div className="text-muted">{plural(v.unverified_controls.length, "control")} not verified</div>}</td>
              <td className="num text-right">{v.rating ? `${v.rating.completeness}%` : ""}</td><td><StageLabel s={v.assessment_status} /></td></tr>); })}</tbody></table></div>
      )}</Panel>
    </>
  );
}
