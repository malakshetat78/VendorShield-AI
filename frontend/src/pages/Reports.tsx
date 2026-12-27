import { Download } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { RiskBadge } from "../components/risk";
import { Button, Empty, Input, LoadError, Loading, PageHeader, Panel, Select, useToast } from "../components/ui";
import { downloadFile, useApi } from "../lib/api";
import { useUser } from "../lib/auth";
import { date } from "../lib/format";
import type { Report } from "../lib/types";

export default function Reports() {
  const vendor = useUser().role === "vendor", toast = useToast();
  const { data, error, reload } = useApi<Report[]>("/reports");
  const [text, setText] = useState("");
  const [level, setLevel] = useState("");
  const rows = (data ?? []).filter((r) => (!level || r.risk_level === level) && r.vendor_name.toLowerCase().includes(text.toLowerCase()));
  return (
    <>
      <PageHeader title="Reports" sub={vendor ? "Reports your customer has shared with you." : "One report is created when an assessment is completed. You can add new versions later."} />
      {!vendor && <div className="mb-4 flex flex-wrap gap-2"><Input type="search" aria-label="Search reports" placeholder="Search by vendor" className="min-w-56 flex-1" value={text} onChange={(e) => setText(e.target.value)} />
        <Select aria-label="Risk" className="!w-auto" value={level} onChange={(e) => setLevel(e.target.value)}><option value="">Risk: all</option><option value="high">High</option><option value="medium">Medium</option><option value="low">Low</option></Select></div>}
      {error ? <LoadError message={error} retry={reload} /> : !data ? <Loading /> : (
        <Panel flush>{!rows.length ? <Empty title={data.length ? "No reports match" : "No reports yet"}>{!data.length && (vendor ? "Reports appear here after your customer shares them." : "Complete an assessment to create its report.")}</Empty> : (
          <div className="overflow-x-auto"><table className="data"><thead><tr><th>Report</th><th>Risk</th><th className="!text-right">Score</th><th>Created</th>{!vendor && <th>Vendor access</th>}<th><span className="sr-only">Actions</span></th></tr></thead>
            <tbody>{rows.map((r) => (
              <tr key={r.id}><td><Link className="link" to={`/reports/${r.id}`}>{r.vendor_name}</Link><div className="text-muted">{r.assessment_title}, version {r.version}</div></td><td><RiskBadge level={r.risk_level} /></td><td className="num text-right font-semibold">{r.risk_score ?? ""}</td>
                <td className="whitespace-nowrap">{date(r.created_at)}<div className="text-muted">{r.generated_by}</div></td>{!vendor && <td>{r.results_released ? "Shared" : "Not shared"}</td>}
                <td className="text-right"><Button small variant="quiet" icon={Download} onClick={() => downloadFile(`/reports/${r.id}/pdf`).catch(toast.fail)}>Download PDF</Button></td></tr>
            ))}</tbody></table></div>
        )}</Panel>
      )}
    </>
  );
}
