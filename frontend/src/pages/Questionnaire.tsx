import { Check, CloudOff, MessageSquarePlus } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { StageLabel } from "../components/risk";
import { Button, Confirm, LoadError, Loading, Notice, PageHeader, Textarea, useToast } from "../components/ui";
import { api, errorText, readError, useApi } from "../lib/api";
import { date, label, plural } from "../lib/format";
import type { Answer, AnswerRow, AssessmentDetail } from "../lib/types";

const OPTIONS: Answer[] = ["yes", "partially", "no", "not_applicable"];

export default function QuestionnairePage() {
  const { id = "" } = useParams(), go = useNavigate(), toast = useToast();
  const { data, error, reload } = useApi<AssessmentDetail>(`/assessments/${id}`);
  const [rows, setRows] = useState<AnswerRow[]>([]);
  const [state, setState] = useState<"saved" | "saving" | "dirty" | string>("saved");
  const [missing, setMissing] = useState<string[]>([]);
  const [confirm, setConfirm] = useState(false);
  const dirty = useRef(new Set<string>());
  const latest = useRef(rows);
  latest.current = rows;
  const inFlight = useRef<Promise<boolean> | null>(null);
  useEffect(() => { if (data) setRows(data.answers); }, [data]);

  /** Sends only what changed. Anything edited while a save is running stays queued for the next one. */
  const save = useCallback(async (): Promise<boolean> => {
    if (inFlight.current) await inFlight.current;
    if (!dirty.current.size) return true;
    const ids = [...dirty.current];
    dirty.current.clear();
    setState("saving");
    const run = (async () => {
      try {
        await api.put(`/assessments/${id}/answers`, { answers: latest.current.filter((r) => ids.includes(r.question_id)).map((r) => ({ question_id: r.question_id, answer: r.answer, comment: r.comment })) });
        setState(dirty.current.size ? "dirty" : "saved");
        return true;
      } catch (e) {
        ids.forEach((x) => dirty.current.add(x));
        setState(errorText(e));
        return false;
      } finally { inFlight.current = null; }
    })();
    inFlight.current = run;
    return run;
  }, [id]);

  useEffect(() => {
    if (!dirty.current.size) return;
    const t = setTimeout(() => void save(), 1200);
    return () => clearTimeout(t);
  }, [rows, save]);
  useEffect(() => {
    const warn = (e: BeforeUnloadEvent) => { if (dirty.current.size) e.preventDefault(); };
    window.addEventListener("beforeunload", warn);
    return () => { window.removeEventListener("beforeunload", warn); if (dirty.current.size) void save(); };
  }, [save]);

  const groups = useMemo(() => {
    const m = new Map<string, AnswerRow[]>();
    rows.forEach((r) => m.set(r.category, [...(m.get(r.category) ?? []), r]));
    return [...m];
  }, [rows]);
  if (error) return <LoadError message={error} retry={reload} />;
  if (!data) return <Loading />;
  const editable = ["assigned", "in_progress"].includes(data.status);
  const change = (qid: string, patch: Partial<AnswerRow>) => {
    dirty.current.add(qid);
    setState("dirty");
    setMissing((m) => m.filter((x) => x !== qid));
    setRows((l) => l.map((r) => (r.question_id === qid ? { ...r, ...patch } : r)));
  };
  const done = rows.filter((r) => r.answer).length, pct = rows.length ? Math.round((100 * done) / rows.length) : 0;
  const anchor = (i: number) => `section-${i}`;
  const check = () => {
    const m = rows.filter((r) => r.is_required && !r.answer).map((r) => r.question_id);
    setMissing(m);
    if (m.length) { document.getElementById(`q-${m[0]}`)?.scrollIntoView({ block: "center" }); toast.fail(`${plural(m.length, "question")} still ${m.length === 1 ? "needs" : "need"} an answer`); } else setConfirm(true);
  };
  const submit = async () => {
    if (!(await save())) { toast.fail("Your last changes could not be saved, so nothing was submitted"); return; }
    try { await api.post(`/assessments/${id}/submit`); toast.ok("Questionnaire submitted"); go("/"); }
    catch (e) { const x = readError(e); if (x.code === "incomplete_questionnaire") setMissing(x.details as string[]); toast.fail(e); setConfirm(false); }
  };
  return (
    <>
      <PageHeader title={data.title} sub={editable ? <>Choose Yes only when the control is fully in place. <Link className="link" to="/documents">Upload documents</Link> that support your answers.</> : <StageLabel s={data.status} />} />
      {data.return_note && editable && <Notice tone="warn" title="The analyst returned your questionnaire">{data.return_note}</Notice>}
      {!editable && <Notice>Submitted {date(data.submitted_at)}. Answers can no longer be changed unless the analyst returns the questionnaire.</Notice>}
      <div className="items-start gap-8 lg:grid lg:grid-cols-[17rem_minmax(0,1fr)]">
        <div className="panel sticky top-14 z-10 mb-5 p-4 lg:top-6">
          <div className="flex items-baseline justify-between"><span className="num text-2xl font-bold">{pct}%</span><span className="num text-sm text-muted">{done} of {rows.length} answered</span></div>
          <div role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100} aria-label="Questionnaire completion" className="mt-2 h-2 rounded-sm bg-[#e3e8ef]"><div className="h-full rounded-sm bg-blue transition-[width]" style={{ width: `${pct}%` }} /></div>
          <nav aria-label="Sections" className="mt-4 hidden lg:block">
            {groups.map(([cat, qs], i) => {
              const n = qs.filter((q) => q.answer).length;
              return <a key={cat} href={`#${anchor(i)}`} className="flex items-center justify-between gap-2 rounded px-1 py-1.5 text-sm leading-tight hover:bg-page"><span>{cat}</span>{n === qs.length ? <Check size={16} className="shrink-0 text-low" aria-label="Complete" /> : <span className="num text-muted">{n}/{qs.length}</span>}</a>;
            })}
          </nav>
          {editable && <div className="mt-3 flex items-center gap-2 lg:mt-4 lg:block">
            <p aria-live="polite" className="flex-1 text-sm text-muted lg:mb-3">{state === "saved" ? "All changes saved" : state === "saving" ? "Saving" : state === "dirty" ? "Unsaved changes" : <span className="flex items-start gap-1.5 text-high"><CloudOff size={16} className="mt-0.5 shrink-0" />{state}</span>}</p>
            <div className="flex gap-2 lg:flex-col"><Button variant="secondary" small className="lg:min-h-10" onClick={async () => { if (await save()) toast.ok("Progress saved"); }}>Save progress</Button><Button small className="lg:min-h-10" onClick={check}>Submit</Button></div>
          </div>}
        </div>
        <div className="space-y-6">
          {groups.map(([cat, qs], i) => (
            <section key={cat} id={anchor(i)} className="panel scroll-mt-48 lg:scroll-mt-6">
              <h2 className="border-b border-line px-5 py-3.5 text-[1.05rem]">{cat}</h2>
              <div className="divide-y divide-line">{qs.map((q) => <QuestionRow key={q.question_id} q={q} editable={editable} missing={missing.includes(q.question_id)} change={change} />)}</div>
            </section>
          ))}
          {editable && <div className="flex justify-end"><Button onClick={check}>Submit questionnaire</Button></div>}
        </div>
      </div>
      <Confirm open={confirm} title="Submit this questionnaire?" action="Submit questionnaire" onConfirm={submit} onClose={() => setConfirm(false)}>The analyst reviews your answers with the documents you uploaded. You cannot change answers after this unless the analyst returns the questionnaire.</Confirm>
    </>
  );
}

function QuestionRow({ q, editable, missing, change }: { q: AnswerRow; editable: boolean; missing: boolean; change: (id: string, p: Partial<AnswerRow>) => void }) {
  const [note, setNote] = useState(false);
  const showNote = note || !!q.comment;
  return (
    <fieldset id={`q-${q.question_id}`} className={`min-w-0 px-5 py-4 ${missing ? "bg-high-wash" : ""}`}>
      <legend className="float-left mb-1 w-full font-semibold">{q.text}{!q.is_required && <span className="font-normal text-muted"> (optional)</span>}</legend>
      <div className="clear-both">
        {q.help_text && <p className="text-sm text-muted">{q.help_text}</p>}
        {missing && <p className="text-sm font-semibold text-high">Choose an answer</p>}
        <div className="mt-3 flex flex-wrap items-center gap-2">
          {OPTIONS.map((o) => (
            <label key={o} className={`relative rounded-[5px] border px-4 py-1.5 font-medium transition-colors has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-blue ${q.answer === o ? "border-blue bg-blue text-white" : "border-[#b9c5d4] bg-white"} ${editable ? "cursor-pointer hover:border-blue" : q.answer !== o ? "opacity-50" : ""}`}>
              <input type="radio" name={q.question_id} className="absolute inset-0 opacity-0" checked={q.answer === o} disabled={!editable} onChange={() => change(q.question_id, { answer: o })} />{label(o)}
            </label>
          ))}
          {editable && !showNote && <Button small variant="quiet" icon={MessageSquarePlus} disabled={!q.answer} onClick={() => setNote(true)}>Add comment</Button>}
        </div>
        {showNote && (editable ? <Textarea className="mt-3" rows={2} maxLength={2000} disabled={!q.answer} aria-label={`Comment on: ${q.text}`} placeholder="Scope, exceptions or where the evidence is" value={q.comment} onChange={(e) => change(q.question_id, { comment: e.target.value })} /> : <p className="mt-3 border-l-2 border-line pl-3 whitespace-pre-wrap text-muted">{q.comment}</p>)}
      </div>
    </fieldset>
  );
}
