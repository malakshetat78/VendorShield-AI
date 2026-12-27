import { Link } from "react-router-dom";
import { RiskBadge, RiskTrack, StageLabel, TrackLegend } from "../components/risk";
import { buttonClass, Empty, LoadError, Loading, Notice, PageHeader, Panel } from "../components/ui";
import { useApi } from "../lib/api";
import { date, overdue, plural } from "../lib/format";
import type { Assessment } from "../lib/types";

const NEXT: Record<string, string> = {
  assigned: "Answer the questionnaire and upload documents that support your answers.",
  in_progress: "Finish the remaining questions, then submit the questionnaire.",
  submitted: "Submitted. A security analyst will review your answers and documents.",
  under_review: "A security analyst is reviewing your answers and documents.",
};
const STEPS = ["assigned", "in_progress", "submitted", "under_review", "completed"];
const STEP_NAMES = ["Assigned", "In progress", "Submitted", "Under review", "Completed"];

export default function VendorDashboard() {
  const { data, error, reload } = useApi<{ company_name: string; status: string; documents: number; assessments: Assessment[] }>("/dashboard/vendor");
  if (error) return <LoadError message={error} retry={reload} />;
  if (!data) return <Loading />;
  const open = data.assessments.find((a) => a.status !== "completed");
  const shared = data.assessments.find((a) => a.rating);
  const editable = open && ["assigned", "in_progress"].includes(open.status);
  const step = open ? STEPS.indexOf(open.status) : -1;
  return (
    <>
      <PageHeader title={data.company_name} sub="Your security assessments, documents and shared results." />
      {data.status === "pending_approval" && <Notice title="Your registration is waiting for approval">Your customer will review it and assign a questionnaire. You can upload documents now.</Notice>}
      {open?.return_note && <Notice tone="warn" title="The analyst returned your questionnaire">{open.return_note}</Notice>}
      <div className="grid gap-5 lg:grid-cols-3">
        <Panel title={open ? open.title : "Current assessment"} sub={open?.due_date ? `Due ${date(open.due_date)}` : undefined} className="lg:col-span-2">
          {!open ? <Empty title="No open assessment">When your customer assigns a questionnaire, it appears here.</Empty> : (
            <>
              {overdue(open.due_date, open.status) && <p className="mb-3 font-semibold text-high">This questionnaire is overdue.</p>}
              <ol className="mb-6 grid grid-cols-5 gap-1.5">
                {STEP_NAMES.map((s, i) => (
                  <li key={s} aria-current={i === step ? "step" : undefined}>
                    <div className={`mb-1.5 h-1.5 rounded-sm ${i <= step ? "bg-blue" : "bg-[#e3e8ef]"}`} />
                    <span className={`text-xs sm:text-sm ${i === step ? "font-semibold" : "text-muted"}`}>{s}</span>
                  </li>
                ))}
              </ol>
              <p className="num text-3xl font-bold">{open.progress.percent}%</p>
              <p className="mb-4 text-muted">{open.progress.answered} of {open.progress.total} questions answered. {NEXT[open.status]}</p>
              <Link to={`/questionnaires/${open.id}`} className={buttonClass(editable ? "primary" : "secondary")}>
                {editable ? (open.progress.answered ? "Continue questionnaire" : "Start questionnaire") : "View your answers"}
              </Link>
            </>
          )}
        </Panel>
        <Panel title="Documents">
          <p className="num text-3xl font-bold">{data.documents}</p>
          <p className="mb-4 text-muted">{data.documents === 0 ? "Nothing uploaded yet. Answers without a supporting document cannot be verified." : "uploaded as evidence for your answers"}</p>
          <Link to="/documents" className={buttonClass("secondary")}>Manage documents</Link>
        </Panel>
        {shared?.rating?.risk_level && (
          <Panel title="Latest shared result" sub={`${shared.title}, completed ${date(shared.completed_at)}`} className="lg:col-span-3" action={<Link className="link" to={`/assessments/${shared.id}`}>View results</Link>}>
            <div className="flex flex-wrap items-center gap-x-8 gap-y-3">
              <div><span className="num text-4xl font-bold">{shared.rating.risk_score}</span><div><RiskBadge level={shared.rating.risk_level} /></div></div>
              <div className="min-w-60 flex-1"><RiskTrack r={shared.rating} tall /><TrackLegend level={shared.rating.risk_level} /></div>
            </div>
          </Panel>
        )}
        <Panel title="All assessments" className="lg:col-span-3" flush>
          {data.assessments.length === 0 ? <Empty title="No assessments yet" /> : (
            <div className="overflow-x-auto"><table className="data"><thead><tr><th>Assessment</th><th>Status</th><th>Progress</th><th>Result</th></tr></thead><tbody>
              {data.assessments.map((a) => (
                <tr key={a.id}>
                  <td><Link className="link" to={a.rating ? `/assessments/${a.id}` : `/questionnaires/${a.id}`}>{a.title}</Link></td>
                  <td><StageLabel s={a.status} /></td>
                  <td className="num">{a.progress.answered} of {plural(a.progress.total, "question")}</td>
                  <td>{a.rating ? <RiskBadge level={a.rating.risk_level} /> : <span className="text-muted">{a.status === "completed" ? "Not shared" : "Not ready"}</span>}</td>
                </tr>
              ))}
            </tbody></table></div>
          )}
        </Panel>
      </div>
    </>
  );
}
