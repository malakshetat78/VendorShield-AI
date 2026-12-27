import { Plus, Search } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { RiskCell, StageLabel } from "../components/risk";
import { Button, Empty, Input, LoadError, Loading, PageHeader, Pager, Select } from "../components/ui";
import { AssignDialog, VendorDialog } from "../components/vendorForms";
import { useApi } from "../lib/api";
import { useUser } from "../lib/auth";
import { date, label, overdue } from "../lib/format";
import type { Page, Vendor } from "../lib/types";

export default function Vendors() {
  const user = useUser(), go = useNavigate();
  const [q, setQ] = useSearchParams();
  const get = (k: string) => q.get(k) ?? "";
  const set = (patch: Record<string, string>) => setQ((p) => {
    const n = new URLSearchParams(p);
    if (!("page" in patch)) n.delete("page");
    Object.entries(patch).forEach(([k, v]) => (v ? n.set(k, v) : n.delete(k)));
    return n;
  }, { replace: true });
  const [text, setText] = useState(get("search"));
  useEffect(() => {
    if (text === get("search")) return;
    const t = setTimeout(() => set({ search: text }), 250);
    return () => clearTimeout(t);
  });
  const [sort, order] = (get("sort") || "company_name:asc").split(":");
  const { data, error, loading, reload } = useApi<Page<Vendor>>("/vendors", {
    search: get("search"), status: get("status"), risk_level: get("risk_level"), criticality: get("criticality"), assessment_status: get("assessment_status"), sort, order, page: get("page") || 1, page_size: 20,
  });
  const [adding, setAdding] = useState(false);
  const [assign, setAssign] = useState<Vendor | null>(null);
  const filtered = ["search", "status", "risk_level", "criticality", "assessment_status"].some(get);
  const filter = (k: string, name: string, opts: string[]) => (
    <Select aria-label={name} value={get(k)} onChange={(e) => set({ [k]: e.target.value })} className="!w-auto"><option value="">{name}: all</option>{opts.map((o) => <option key={o} value={o}>{o === "not_rated" ? "Not rated" : label(o)}</option>)}</Select>
  );
  return (
    <>
      <PageHeader title="Vendors" sub="Everyone who handles your data or connects to your systems." actions={user.is("admin") && <Button icon={Plus} onClick={() => setAdding(true)}>Add vendor</Button>} />
      <div className="mb-4 flex flex-wrap gap-2">
        <div className="relative min-w-56 flex-1"><Search size={17} className="absolute top-1/2 left-3 -translate-y-1/2 text-muted" /><Input type="search" aria-label="Search vendors" placeholder="Search company, contact, industry or email" className="!pl-9" value={text} onChange={(e) => setText(e.target.value)} /></div>
        {filter("risk_level", "Risk", ["high", "medium", "low", "not_rated"])}
        {filter("assessment_status", "Assessment", ["not_assessed", "assigned", "in_progress", "submitted", "under_review", "completed"])}
        {filter("criticality", "Criticality", ["critical", "high", "medium", "low"])}
        {filter("status", "Status", ["active", "pending_approval", "inactive"])}
        <Select aria-label="Sort by" value={`${sort}:${order}`} onChange={(e) => set({ sort: e.target.value })} className="!w-auto">
          <option value="company_name:asc">Name, A to Z</option><option value="risk:desc">Highest risk first</option><option value="risk:asc">Lowest risk first</option>
          <option value="criticality:desc">Most critical first</option><option value="registration_date:desc">Newest first</option>
        </Select>
      </div>
      {error ? <LoadError message={error} retry={reload} /> : !data ? <Loading /> : (
        <div className={`panel transition-opacity ${loading ? "opacity-60" : ""}`}>
          {data.items.length === 0 ? (
            <Empty title={filtered ? "No vendors match these filters" : "No vendors yet"} action={filtered ? <Button variant="secondary" onClick={() => { setText(""); setQ({}, { replace: true }); }}>Clear filters</Button> : user.is("admin") ? <Button onClick={() => setAdding(true)}>Add vendor</Button> : undefined} />
          ) : (
            <div className="overflow-x-auto"><table className="data">
              <thead><tr><th>Vendor</th><th>Criticality</th><th>Data access</th><th>Assessment</th><th>Current risk</th><th>Registered</th>{user.is("admin") && <th><span className="sr-only">Actions</span></th>}</tr></thead>
              <tbody>{data.items.map((v) => (
                <tr key={v.id}>
                  <td className="min-w-52"><Link className="link" to={`/vendors/${v.id}`}>{v.company_name}</Link><div className="text-muted">{v.industry}{v.status !== "active" && <span className="ml-2 font-semibold text-medium">{label(v.status)}</span>}</div></td>
                  <td>{label(v.criticality)}</td><td>{label(v.data_access_level)}</td>
                  <td><StageLabel s={v.assessment_status} />{overdue(v.due_date, v.assessment_status) && <div className="whitespace-nowrap text-high">Due {date(v.due_date)}</div>}</td>
                  <td><RiskCell r={v.rating} /></td><td className="whitespace-nowrap">{date(v.registration_date)}</td>
                  {user.is("admin") && <td className="text-right">{v.status === "active" && !v.has_open_assessment && <Button small variant="secondary" onClick={() => setAssign(v)}>Assign</Button>}</td>}
                </tr>
              ))}</tbody>
            </table></div>
          )}
          <Pager page={data.page} pageSize={data.page_size} total={data.total} onPage={(p) => set({ page: String(p) })} />
        </div>
      )}
      <VendorDialog open={adding} onClose={() => setAdding(false)} onSaved={(v) => { setAdding(false); go(`/vendors/${v.id}`); }} />
      <AssignDialog vendor={assign} onClose={() => setAssign(null)} onDone={() => { setAssign(null); void reload(); }} />
    </>
  );
}
