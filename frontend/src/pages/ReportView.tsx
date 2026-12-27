import { Download, FilePlus2, FlaskConical } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ControlStatusLabel, SeverityTag } from "../components/risk";
import { Button, LoadError, Loading, Notice, PageHeader, Panel, useToast } from "../components/ui";
import { api, downloadFile, useApi } from "../lib/api";
import { useUser } from "../lib/auth";
import { date, label } from "../lib/format";
import type { FindingType, Report, ReportContent } from "../lib/types";
import { ScorePanel } from "./AssessmentPage";

const GROUPS: [string, FindingType[], string][] = [
  ["Identified security gaps", ["confirmed_gap"], "No confirmed security gaps."],
  ["Missing or insufficient evidence", ["missing_evidence", "insufficient_documentation"], "No missing evidence."],
  ["Questionnaire and document inconsistencies", ["inconsistency"], "No inconsistencies."],
];

export default function ReportView() {
  const { id = "" } = useParams(), user = useUser(), toast = useToast(), go = useNavigate();
  const { data, error, reload } = useApi<Report & { content: ReportContent }>(`/reports/${id}`);
  const [busy, setBusy] = useState("");
  if (error) return <LoadError message={error} retry={reload} />;
  if (!data) return <Loading />;
  const c = data.content, v = c.vendor;
  const run = (name: string, fn: () => Promise<unknown>) => async () => { setBusy(name); try { await fn(); } catch (e) { toast.fail(e); } finally { setBusy(""); } };
  const facts = [["Contact", `${v.contact_person}, ${v.email}`], ["Industry", v.industry], ["Website", v.website ?? "Not provided"], ["Criticality", label(v.criticality)], ["Data access", label(v.data_access_level)], ["Assessment date", date(c.assessment.completed_at)], ["Questionnaire", c.assessment.questionnaire], ["Review status", `${c.review.status}, ${c.review.reviewer}`]];
  return (
    <>
      <PageHeader title={`${data.vendor_name} risk report`} sub={<>Version {data.version}, created {date(data.created_at)}. <Link className="link" to={`/assessments/${data.assessment_id}`}>Open the assessment</Link></>} actions={<>
        {user.is("admin", "analyst") && <Button variant="secondary" icon={FilePlus2} busy={busy === "new"} onClick={run("new", async () => { const r = await api.post<Report>(`/reports/assessments/${data.assessment_id}`); toast.ok(`Version ${r.data.version} created`); go(`/reports/${r.data.id}`); })}>Create new version</Button>}
        <Button icon={Download} busy={busy === "pdf"} onClick={run("pdf", () => downloadFile(`/reports/${id}/pdf`))}>Download PDF</Button></>} />
      {c.analysis?.is_simulated && <Notice tone="warn" icon={FlaskConical} title="Simulated analysis">The control analysis came from a rule-based simulator, not from an AI model. An analyst reviewed each result.</Notice>}
      <div className="space-y-5">
        <ScorePanel s={c.score} />
        {c.review.summary && <Panel title="Analyst summary"><p className="max-w-[75ch] whitespace-pre-wrap">{c.review.summary}</p></Panel>}
        <Panel title="Vendor information"><dl className="grid gap-x-10 gap-y-2.5 sm:grid-cols-2">{facts.map(([k, x]) => <div key={k} className="grid grid-cols-[9rem_minmax(0,1fr)]"><dt className="text-muted">{k}</dt><dd className="break-words">{x}</dd></div>)}</dl></Panel>
        <Panel title="Security control summary" flush><div className="overflow-x-auto"><table className="data"><thead><tr><th>Control</th><th>Status</th><th>Evidence</th><th>What was found</th></tr></thead><tbody>{c.controls.map((x) => <tr key={x.name}><td className="font-semibold">{x.name}</td><td className="whitespace-nowrap"><ControlStatusLabel s={x.status} /></td><td>{label(x.evidence_basis)}</td><td className="min-w-72">{x.rationale} {x.risk_explanation}{x.analyst_note && <span className="block text-muted">Analyst note: {x.analyst_note}</span>}</td></tr>)}</tbody></table></div></Panel>
        {GROUPS.map(([title, types, empty]) => {
          const items = c.findings.filter((f) => types.includes(f.type));
          return <Panel key={title} title={title}>{!items.length ? <p className="text-muted">{empty}</p> : <ul className="space-y-5">{items.map((f) => (
            <li key={f.title} className="max-w-[85ch]"><div className="mb-1 flex flex-wrap items-center gap-3"><SeverityTag s={f.severity} /><h3>{f.title}</h3></div><p>{f.description}</p>
              {f.evidence.slice(0, 2).map((e, i) => <p key={i} className="mt-1.5 border-l-2 border-line pl-3 text-muted"><q>{e.quote}</q> {e.filename}, page {e.page}</p>)}
              <p className="mt-1.5"><b>Recommended action:</b> {f.recommendation}</p></li>
          ))}</ul>}</Panel>;
        })}
      </div>
    </>
  );
}
