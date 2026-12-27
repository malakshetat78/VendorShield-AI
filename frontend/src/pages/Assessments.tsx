import { useState } from "react";
import { Link } from "react-router-dom";
import { RiskCell, StageLabel } from "../components/risk";
import { Empty, Input, LoadError, Loading, PageHeader, Panel, Select } from "../components/ui";
import { useApi } from "../lib/api";
import { useUser } from "../lib/auth";
import { date, label, overdue } from "../lib/format";
import type { Assessment } from "../lib/types";

const ORDER = ["submitted", "under_review", "in_progress", "assigned", "completed"];

export default function Assessments() {
  const vendor = useUser().role === "vendor";
  const [status, setStatus] = useState("");
  const [text, setText] = useState("");
  const { data, error, reload } = useApi<Assessment[]>("/assessments");
  const rows = (data ?? []).filter((a) => (!status || a.status === status) && `${a.vendor_name} ${a.title}`.toLowerCase().includes(text.toLowerCase()));
  if (!vendor) rows.sort((a, b) => ORDER.indexOf(a.status) - ORDER.indexOf(b.status) || b.created_at.localeCompare(a.created_at));
  return (
    <>
      <PageHeader title={vendor ? "Questionnaires" : "Assessments"} sub={vendor ? "Questionnaires your customer has assigned to you." : "Work waiting for an analyst is listed first."} />
      {!vendor && <div className="mb-4 flex flex-wrap gap-2">
        <Input type="search" aria-label="Search assessments" placeholder="Search by vendor or title" className="min-w-56 flex-1" value={text} onChange={(e) => setText(e.target.value)} />
        <Select aria-label="Status" className="!w-auto" value={status} onChange={(e) => setStatus(e.target.value)}><option value="">Status: all</option>{ORDER.map((s) => <option key={s} value={s}>{label(s)}</option>)}</Select>
      </div>}
      {error ? <LoadError message={error} retry={reload} /> : !data ? <Loading /> : (
        <Panel flush>{rows.length === 0 ? <Empty title={data.length ? "No assessments match" : "No assessments yet"}>{!data.length && (vendor ? "When your customer assigns one, it appears here." : "An admin can assign one from the Vendors page.")}</Empty> : (
          <div className="overflow-x-auto"><table className="data">
            <thead><tr>{!vendor && <th>Vendor</th>}<th>Assessment</th><th>Status</th><th>Answered</th><th>Due</th><th>Risk</th></tr></thead>
            <tbody>{rows.map((a) => {
              const to = vendor && !a.rating ? `/questionnaires/${a.id}` : `/assessments/${a.id}`;
              return (
                <tr key={a.id}>
                  {!vendor && <td className="font-semibold">{a.vendor_name}</td>}
                  <td><Link className="link" to={to}>{a.title}</Link></td><td><StageLabel s={a.status} /></td>
                  <td><div className="flex items-center gap-2"><div className="h-1.5 w-20 rounded-sm bg-[#e3e8ef]"><div className="h-full rounded-sm bg-blue" style={{ width: `${a.progress.percent}%` }} /></div><span className="num">{a.progress.percent}%</span></div></td>
                  <td className={`whitespace-nowrap ${overdue(a.due_date, a.status) ? "font-semibold text-high" : ""}`}>{date(a.due_date) || "No date"}{overdue(a.due_date, a.status) && ", overdue"}</td>
                  <td>{a.rating ? <><RiskCell r={a.rating} />{a.status !== "completed" && <span className="text-sm text-muted">Provisional</span>}</> : <span className="text-muted">{vendor && a.status === "completed" ? "Not shared" : "Not scored"}</span>}</td>
                </tr>
              );
            })}</tbody>
          </table></div>
        )}</Panel>
      )}
    </>
  );
}
