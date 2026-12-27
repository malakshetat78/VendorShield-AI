import { ChevronDown, CornerUpLeft, FlaskConical, ScanSearch, Share2 } from "lucide-react";
import { useState, type ReactNode } from "react";
import { Link, useParams } from "react-router-dom";
import { DocumentTable } from "../components/DocumentTable";
import { ControlStatusLabel, RiskBadge, RiskTrack, SeverityTag, StageLabel, TrackLegend } from "../components/risk";
import { Button, buttonClass, Confirm, Dialog, Empty, Field, LoadError, Loading, Notice, PageHeader, Panel, Select, Tabs, Textarea, useToast } from "../components/ui";
import { api, errorText, useApi } from "../lib/api";
import { useUser } from "../lib/auth";
import { date, dateTime, label, plural } from "../lib/format";
import type { Assessment, AssessmentDetail, ControlResult, ControlStatus, Doc, Evidence, Finding, FindingType, Report, Results, Score } from "../lib/types";

export default function AssessmentPage() {
  const { id = "" } = useParams(), user = useUser(), toast = useToast();
  const base = `/assessments/${id}`;
  const { data: res, setData: setRes, error, reload } = useApi<Results>(`${base}/results`);
  const detail = useApi<AssessmentDetail>(base);
  const [tab, setTab] = useState<"results" | "answers" | "documents">("results");
  const [busy, setBusy] = useState(false);
  const [dlg, setDlg] = useState<"rerun" | "return" | "complete" | null>(null);
  const [text, setText] = useState("");
  const docs = useApi<Doc[]>(res && !user.is("vendor") ? "/documents" : null, { vendor_id: res?.assessment.vendor_id });
  const reports = useApi<Report[]>("/reports");
  if (error) return <LoadError message={error} retry={reload} />;
  if (!res) return <Loading />;
  const a = res.assessment, analyst = user.is("analyst"), staff = user.is("admin", "analyst");
  const reviewing = analyst && a.status === "under_review";
  const report = reports.data?.find((r) => r.assessment_id === id);
  const openControls = res.controls.filter((c) => !c.validated_status).length;
  const openFindings = res.findings.filter((f) => f.review_status === "pending").length;

  const act = async (fn: () => Promise<{ data: Results }>, done?: string) => {
    try { setRes((await fn()).data); if (done) toast.ok(done); return true; } catch (e) { toast.fail(e); return false; }
  };
  const analyze = async () => { setBusy(true); setDlg(null); const ok = await act(() => api.post<Results>(`${base}/analyze`), "Analysis finished"); if (!ok) void reload(); setBusy(false); };
  const release = async (released: boolean) => {
    try { const r = await api.post<Assessment>(`${base}/release`, { released }); setRes({ ...res, assessment: r.data }); toast.ok(released ? "Results shared with the vendor" : "Results are no longer shared"); } catch (e) { toast.fail(e); }
  };

  return (
    <>
      <PageHeader title={staff ? <Link to={`/vendors/${a.vendor_id}`} className="hover:underline">{a.vendor_name}</Link> : a.title}
        sub={<span className="flex flex-wrap items-center gap-x-4 gap-y-1">{staff && <span>{a.title}</span>}<StageLabel s={a.status} />{a.completed_at && <span>{date(a.completed_at)}, reviewed by {res.reviewer}</span>}</span>}
        actions={<>
          {analyst && ["submitted", "under_review"].includes(a.status) && <Button variant="secondary" icon={CornerUpLeft} onClick={() => { setText(""); setDlg("return"); }}>Return to vendor</Button>}
          {analyst && a.status === "submitted" && <Button icon={ScanSearch} busy={busy} onClick={analyze}>Run analysis</Button>}
          {reviewing && <><Button variant="secondary" icon={ScanSearch} busy={busy} onClick={() => setDlg("rerun")}>Run again</Button><Button disabled={openControls + openFindings > 0} title={openControls + openFindings ? "Finish the review first" : undefined} onClick={() => { setText(""); setDlg("complete"); }}>Complete assessment</Button></>}
          {staff && a.status === "completed" && <Button variant="secondary" icon={Share2} onClick={() => release(!a.results_released)}>{a.results_released ? "Stop sharing" : "Share with vendor"}</Button>}
          {report && <Link className={buttonClass()} to={`/reports/${report.id}`}>View report</Link>}
        </>} />
      {staff && a.status === "completed" && <p className="-mt-3 mb-5 text-muted">{a.results_released ? "The vendor can see these results and the report." : "The vendor cannot see these results."}</p>}

      {staff && <Tabs value={tab} onChange={setTab} tabs={[{ id: "results", label: "Results" }, { id: "answers", label: "Questionnaire answers" }, { id: "documents", label: `Documents${docs.data ? ` (${docs.data.length})` : ""}` }]} />}
      {tab === "answers" && (detail.data ? <Answers a={detail.data} /> : <Loading />)}
      {tab === "documents" && <Panel flush>{docs.data ? <DocumentTable docs={docs.data} empty="This vendor has not uploaded any documents." /> : <Loading />}</Panel>}
      {tab === "results" && (busy ? <div className="panel"><Loading text="Comparing answers with document text" /></div> : !res.score ? (
        <>
          {res.runs[0]?.status === "failed" && <Notice tone="bad" title="The last analysis did not finish">No results were changed. Error code: {res.runs[0].error_code}.</Notice>}
          <Panel><Empty title={a.status === "submitted" ? "Ready for analysis" : "Waiting for the vendor"}
            action={analyst && a.status === "submitted" ? <Button icon={ScanSearch} onClick={analyze}>Run analysis</Button> : undefined}>
            {a.status === "submitted" ? "The analysis compares each answer with the text of the uploaded documents, and suggests a status for every control." : `${a.progress.answered} of ${a.progress.total} questions are answered. Results appear after the questionnaire is submitted and analysed.`}
          </Empty></Panel>
        </>
      ) : (
        <div className="space-y-6">
          <div className="[&>*]:mb-3 [&>*:last-child]:mb-0">
            {res.is_simulated && <Notice tone="warn" icon={FlaskConical} title="Simulated analysis">These suggestions come from a rule-based simulator that matches keywords. They are not the output of an AI model.</Notice>}
            {(res.runs.find((r) => r.status === "succeeded")?.warnings ?? []).map((w) => <Notice key={w} tone="bad" title="Check this">{w}</Notice>)}
            {res.runs[0]?.status === "failed" && <Notice tone="bad" title="The last run did not finish">The results below are from an earlier run. Error code: {res.runs[0].error_code}.</Notice>}
            {reviewing && <Notice title={openControls + openFindings ? `${plural(openControls, "control")} and ${plural(openFindings, "finding")} need a decision` : "Review finished"}
              action={openControls > 0 && <Button small variant="secondary" onClick={() => act(() => api.post<Results>(`${base}/controls/confirm-remaining`), "Remaining controls confirmed")}>Confirm remaining controls</Button>}>
              {openControls + openFindings ? "The score is provisional until the assessment is completed." : "You can now complete the assessment. This locks the score and creates the report."}</Notice>}
          </div>
          <ScorePanel s={res.score} provisional={res.provisional} />
          {res.analyst_summary && <Panel title="Analyst summary"><p className="max-w-[75ch] whitespace-pre-wrap">{res.analyst_summary}</p></Panel>}
          <Panel title="Security controls" sub="Open a control to see the evidence behind its status" flush>
            <ul className="divide-y divide-line border-t border-line">{res.controls.map((c) => <ControlRow key={c.id} c={c} reviewing={reviewing} staff={staff} save={(status, note) => act(() => api.patch<Results>(`${base}/controls/${c.id}`, { status, note }), `${c.name}: ${label(status)}`)} />)}</ul>
          </Panel>
          <Findings list={res.findings} reviewing={reviewing} staff={staff} review={(f, review_status) => act(() => api.patch<Results>(`${base}/findings/${f.id}`, { review_status, note: "" }))} />
          {res.runs.length > 0 && <details className="text-sm text-muted"><summary className="font-semibold">Analysis history</summary><ul className="mt-2 space-y-1">{res.runs.map((r) => <li key={r.id}>{dateTime(r.created_at)}: {r.is_simulated ? "simulator" : r.provider}, {r.model_id}, {r.status === "failed" ? `failed (${r.error_code})` : `finished in ${(r.duration_ms / 1000).toFixed(1)} s`}</li>)}</ul></details>}
        </div>
      ))}

      <Confirm open={dlg === "rerun"} title="Run the analysis again?" action="Run analysis" onClose={() => setDlg(null)} onConfirm={analyze}>This replaces the current suggestions and clears every decision you made on controls and findings.</Confirm>
      <TextDialog open={dlg === "return"} title="Return to vendor" action="Return questionnaire" labelText="What should the vendor change?" required value={text} set={setText} onClose={() => setDlg(null)}
        note="The vendor can edit answers again. Current analysis results are cleared." submit={async () => { await api.post(`${base}/return`, { note: text }); toast.ok("Returned to the vendor"); setDlg(null); void reload(); void detail.reload(); }} />
      <TextDialog open={dlg === "complete"} title="Complete assessment" action="Complete assessment" labelText="Summary for the report" value={text} set={setText} onClose={() => setDlg(null)}
        note="The score is locked and the first report is created. This cannot be reversed." submit={async () => { setRes((await api.post<Results>(`${base}/complete`, { summary: text })).data); toast.ok("Assessment completed"); setDlg(null); void reports.reload(); }} />
    </>
  );
}

function TextDialog({ open, title, action, labelText, note, required, value, set, submit, onClose }: { open: boolean; title: string; action: string; labelText: string; note: string; required?: boolean; value: string; set: (v: string) => void; submit: () => Promise<void>; onClose: () => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  return (
    <Dialog open={open} onClose={onClose} title={title}>
      <form onSubmit={async (e) => { e.preventDefault(); setBusy(true); setError(""); try { await submit(); } catch (x) { setError(errorText(x)); } finally { setBusy(false); } }}>
        <p className="mb-4 text-muted">{note}</p>
        <Field label={labelText} error={error || undefined}><Textarea rows={5} autoFocus required={required} minLength={required ? 5 : undefined} maxLength={required ? 2000 : 4000} value={value} onChange={(e) => set(e.target.value)} /></Field>
        <div className="mt-5 flex justify-end gap-2"><Button variant="secondary" onClick={onClose}>Cancel</Button><Button type="submit" busy={busy}>{action}</Button></div>
      </form>
    </Dialog>
  );
}

export function ScorePanel({ s, provisional }: { s: Score; provisional?: boolean }) {
  return (
    <Panel>
      {s.risk_score == null || !s.risk_level ? <Empty title="No risk score">{s.explanation[0]}</Empty> : (
        <div className="grid gap-x-12 gap-y-6 lg:grid-cols-[minmax(0,1.35fr)_minmax(0,1fr)]">
          <div>
            <div className="mb-5 flex flex-wrap items-end gap-x-5 gap-y-1"><span className="num text-7xl leading-[0.85] font-bold tracking-tighter">{s.risk_score}</span><div><p className="text-muted">Risk score out of 100{provisional && ", provisional"}</p><p className="text-xl"><RiskBadge level={s.risk_level} /></p></div></div>
            <RiskTrack r={{ ...s, ...s.config }} tall /><TrackLegend level={s.risk_level} />
          </div>
          <dl className="grid content-start gap-y-3 lg:border-l lg:border-line lg:pl-10">
            {([["Compliance score", s.compliance_score, "Credit earned across scored controls"], ["Questions answered", `${s.completeness}%`, `${s.answered} of ${s.total_questions}`], ["Evidence confidence", `${s.evidence_confidence}%`, "How well documents back up the answers"]] as [string, ReactNode, string][]).map(([k, v, h]) => (
              <div key={k} className="flex items-baseline justify-between gap-4"><dt><span className="font-semibold">{k}</span><span className="block text-sm text-muted">{h}</span></dt><dd className="num text-2xl font-bold">{v}</dd></div>
            ))}
          </dl>
        </div>
      )}
      <details className="mt-5 border-t border-line pt-4" open>
        <summary className="font-semibold">How this score was calculated</summary>
        <ul className="mt-2 max-w-[80ch] space-y-1">{s.explanation.map((x) => <li key={x}>{x}</li>)}</ul>
        <div className="mt-4 overflow-x-auto"><table className="data"><thead><tr><th>Control</th><th>Status</th><th className="!text-right">Weight</th><th className="!text-right">Weight used</th><th className="!text-right">Credit</th><th className="!text-right">Risk points</th></tr></thead>
          <tbody>{s.controls.filter((c) => c.weight > 0).map((c) => <tr key={c.key}><td className="font-semibold">{c.name}</td><td className="whitespace-nowrap"><ControlStatusLabel s={c.status} /></td><td className="num text-right">{c.weight}%</td><td className="num text-right">{c.credit == null ? "Left out" : `${c.effective_weight}%`}</td><td className="num text-right">{c.credit == null ? "" : `${Math.round(c.credit * 100)}%`}</td><td className="num text-right font-semibold">{c.credit == null ? "" : c.risk_points}</td></tr>)}</tbody></table></div>
      </details>
    </Panel>
  );
}

export function EvidenceList({ items }: { items: Evidence[] }) {
  return (
    <ul className="space-y-2.5">{items.map((e, i) => e.source === "questionnaire" ? (
      <li key={i}><span className="text-muted">Questionnaire:</span> {e.quote} <b>{label(e.answer)}</b>{e.comment && <span className="block text-muted">Vendor comment: {e.comment}</span>}</li>
    ) : (
      <li key={i} className={`border-l-[3px] pl-3 ${e.stance === "contradicts" ? "border-high" : e.stance === "partial" ? "border-[#e09a00]" : "border-low"}`}>
        <q>{e.quote}</q><span className="block text-sm text-muted">{e.filename}, page {e.page}. {e.stance === "contradicts" ? "Speaks against the control" : e.stance === "partial" ? "Shows limited coverage" : "Supports the control"}.</span>
      </li>
    ))}</ul>
  );
}

const STATUSES: ControlStatus[] = ["implemented", "partially_implemented", "not_implemented", "insufficient_evidence", "not_applicable"];

function ControlRow({ c, reviewing, staff, save }: { c: ControlResult; reviewing: boolean; staff: boolean; save: (s: ControlStatus, note: string) => Promise<boolean> }) {
  const [open, setOpen] = useState(false);
  const [status, setStatus] = useState<ControlStatus>(c.status);
  const [note, setNote] = useState(c.analyst_note);
  const [busy, setBusy] = useState(false);
  const changed = status !== c.ai_status;
  return (
    <li>
      <button type="button" aria-expanded={open} onClick={() => setOpen(!open)} className="grid w-full grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 gap-y-1 px-5 py-3 text-left hover:bg-[#f8fafc] md:grid-cols-[minmax(0,1fr)_14rem_12rem_auto]">
        <span><b className="font-semibold">{c.name}</b><span className="block text-sm text-muted">{c.weight > 0 ? `${c.weight}% of the score` : "Not scored"}</span></span>
        <ChevronDown size={18} className={`text-muted transition-transform md:order-last ${open ? "rotate-180" : ""}`} />
        <ControlStatusLabel s={c.status} />
        <span className="text-sm text-muted max-md:col-span-2">{label(c.evidence_basis)}{staff && reviewing && <span className={`block font-semibold ${c.validated_status ? "text-low" : "text-medium"}`}>{c.validated_status ? "Validated" : "Needs a decision"}</span>}</span>
      </button>
      {open && (
        <div className="grid gap-6 border-t border-line bg-[#f8fafc] px-5 py-5 lg:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
          <div className="space-y-4">
            <p>{c.rationale}</p>{c.risk_explanation && <p><b>Risk:</b> {c.risk_explanation}</p>}
            <div><h3 className="mb-2">Evidence</h3><EvidenceList items={c.evidence} /></div>
          </div>
          {reviewing ? (
            <form className="panel space-y-3 self-start p-4" onSubmit={async (e) => { e.preventDefault(); setBusy(true); await save(status, note); setBusy(false); }}>
              <Field label="Validated status" hint={`Suggested: ${label(c.ai_status)}`}><Select value={status} onChange={(e) => setStatus(e.target.value as ControlStatus)}>{STATUSES.map((s) => <option key={s} value={s}>{label(s)}</option>)}</Select></Field>
              <Field label={changed ? "Reason for the change" : "Note (optional)"}><Textarea rows={2} required={changed} value={note} onChange={(e) => setNote(e.target.value)} /></Field>
              <Button type="submit" busy={busy}>{changed ? "Save changed status" : "Confirm status"}</Button>
            </form>
          ) : (c.analyst_note || c.ai_status !== c.status) && <div className="self-start"><h3 className="mb-1">Analyst decision</h3>{c.ai_status !== c.status && <p>Changed from {label(c.ai_status)}.</p>}<p className="whitespace-pre-wrap">{c.analyst_note}</p></div>}
        </div>
      )}
    </li>
  );
}

const GROUPS: { types: FindingType[]; title: string; sub: string }[] = [
  { types: ["confirmed_gap"], title: "Confirmed security gaps", sub: "The vendor or a document says the control is missing or partial" },
  { types: ["inconsistency"], title: "Inconsistencies", sub: "The questionnaire and a document say different things" },
  { types: ["missing_evidence", "insufficient_documentation"], title: "Missing or insufficient evidence", sub: "The control may exist, but nothing proves it yet" },
];

function Findings({ list, reviewing, staff, review }: { list: Finding[]; reviewing: boolean; staff: boolean; review: (f: Finding, s: "approved" | "rejected" | "pending") => Promise<boolean> }) {
  if (!list.length) return <Panel title="Findings"><Empty title="No findings" /></Panel>;
  return (
    <>{GROUPS.map((g) => {
      const items = list.filter((f) => g.types.includes(f.finding_type));
      return items.length > 0 && (
        <Panel key={g.title} title={`${g.title} (${items.length})`} sub={g.sub} flush>
          <ul className="divide-y divide-line border-t border-line">{items.map((f) => (
            <li key={f.id} className={`grid gap-x-8 gap-y-3 px-5 py-4 lg:grid-cols-[minmax(0,1fr)_auto] ${f.review_status === "rejected" ? "opacity-60" : ""}`}>
              <div className="max-w-[80ch]">
                <div className="mb-1 flex flex-wrap items-center gap-x-3 gap-y-1"><SeverityTag s={f.severity} /><h3>{f.title}</h3>{g.types.length > 1 && <span className="text-sm text-muted">{label(f.finding_type)}</span>}</div>
                <p>{f.description}</p><p className="mt-2"><b>Recommended action:</b> {f.recommendation}</p>
              </div>
              {reviewing ? (
                <div className="flex items-start gap-2">{(["approved", "rejected"] as const).map((s) => (
                  <Button key={s} small variant={f.review_status === s ? "primary" : "secondary"} aria-pressed={f.review_status === s} onClick={() => review(f, f.review_status === s ? "pending" : s)}>{s === "approved" ? (f.review_status === s ? "Approved" : "Approve") : f.review_status === s ? "Rejected" : "Reject"}</Button>
                ))}</div>
              ) : staff && <span className="text-sm font-semibold text-muted">{label(f.review_status)}</span>}
            </li>
          ))}</ul>
        </Panel>
      );
    })}</>
  );
}

function Answers({ a }: { a: AssessmentDetail }) {
  const groups = [...new Set(a.answers.map((x) => x.category))].map((c) => [c, a.answers.filter((x) => x.category === c)] as const);
  const tone: Record<string, string> = { yes: "text-low", no: "text-high", partially: "text-medium" };
  return (
    <Panel title={`${a.progress.answered} of ${a.progress.total} questions answered`} sub={a.submitted_at ? `Submitted ${date(a.submitted_at)}` : "Not submitted yet"} flush>
      {groups.map(([cat, qs]) => (
        <section key={cat} className="border-t border-line"><h3 className="bg-page px-5 py-2">{cat}</h3>
          <dl className="divide-y divide-line">{qs.map((q) => <div key={q.question_id} className="grid gap-x-6 px-5 py-3 sm:grid-cols-[minmax(0,1fr)_9rem]"><dt>{q.text}{q.comment && <span className="mt-1 block whitespace-pre-wrap text-muted">Comment: {q.comment}</span>}</dt><dd className={`font-semibold ${tone[q.answer ?? ""] ?? "text-muted"}`}>{label(q.answer ?? "unanswered")}</dd></div>)}</dl>
        </section>
      ))}
    </Panel>
  );
}
