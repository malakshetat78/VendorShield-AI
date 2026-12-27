import { useEffect, useState } from "react";
import { Empty, Input, LoadError, Loading, PageHeader, Pager, Select } from "../components/ui";
import { useApi } from "../lib/api";
import { dateTime, label } from "../lib/format";
import type { AuditEntry, Page } from "../lib/types";

const GROUPS: [string, string][] = [["auth.", "Sign-in and accounts"], ["auth.login_success", "Successful sign-ins"], ["auth.login_failed", "Failed sign-ins"], ["access.denied", "Permission denials"], ["vendor.", "Vendors"], ["document.", "Documents"], ["questionnaire.", "Questionnaires"], ["assessment.", "Assessments"], ["control.", "Control validation"], ["finding.", "Findings"], ["report.", "Reports"], ["user.", "User management"], ["settings.", "Settings"]];
const TONE: Record<string, string> = { failure: "text-medium", denied: "text-high", success: "text-low" };
const NAME: Record<string, string> = { success: "Success", failure: "Failed", denied: "Denied" };
const pretty = (a: string) => { const [g, v = ""] = a.split("."); const t = v.replace(/_/g, " "); return g === "auth" ? t[0].toUpperCase() + t.slice(1) : `${g[0].toUpperCase()}${g.slice(1)} ${t}`; };

export default function AuditLogs() {
  const [text, setText] = useState("");
  const [f, setF] = useState({ search: "", action: "", outcome: "", date_from: "", date_to: "", page: 1 });
  const set = (p: Partial<typeof f>) => setF((x) => ({ ...x, page: 1, ...p }));
  useEffect(() => { const t = setTimeout(() => setF((x) => (x.search === text ? x : { ...x, search: text, page: 1 })), 250); return () => clearTimeout(t); }, [text]);
  const { data, error, loading, reload } = useApi<Page<AuditEntry>>("/audit-logs", { ...f, page_size: 50 });
  return (
    <>
      <PageHeader title="Audit logs" sub="Who did what, and when. Entries cannot be edited or deleted here." />
      <div className="mb-4 flex flex-wrap items-end gap-2">
        <Input type="search" aria-label="Search audit logs" placeholder="Search user, event text or IP address" className="min-w-56 flex-1" value={text} onChange={(e) => setText(e.target.value)} />
        <Select aria-label="Event" className="!w-auto" value={f.action} onChange={(e) => set({ action: e.target.value })}><option value="">Event: all</option>{GROUPS.map(([k, n]) => <option key={k} value={k}>{n}</option>)}</Select>
        <Select aria-label="Outcome" className="!w-auto" value={f.outcome} onChange={(e) => set({ outcome: e.target.value })}><option value="">Outcome: all</option>{Object.entries(NAME).map(([k, n]) => <option key={k} value={k}>{n}</option>)}</Select>
        <label className="flex items-center gap-2 text-sm text-muted">From<Input type="date" className="!w-auto" value={f.date_from} onChange={(e) => set({ date_from: e.target.value })} /></label>
        <label className="flex items-center gap-2 text-sm text-muted">To<Input type="date" className="!w-auto" value={f.date_to} onChange={(e) => set({ date_to: e.target.value })} /></label>
      </div>
      {error ? <LoadError message={error} retry={reload} /> : !data ? <Loading /> : (
        <div className={`panel ${loading ? "opacity-60" : ""}`}>{!data.items.length ? <Empty title="No events match" /> : (
          <div className="overflow-x-auto"><table className="data"><thead><tr><th>Time</th><th>Event</th><th>Details</th><th>User</th><th>Outcome</th><th>IP address</th></tr></thead>
            <tbody>{data.items.map((r) => <tr key={r.id}><td className="num whitespace-nowrap">{dateTime(r.created_at)}</td><td className="font-semibold whitespace-nowrap">{pretty(r.action)}</td><td className="min-w-64">{r.summary}</td><td>{r.user_email || "Not recorded"}{r.user_role && <div className="text-muted">{label(r.user_role)}</div>}</td><td className={`font-semibold ${TONE[r.outcome] ?? ""}`}>{NAME[r.outcome] ?? r.outcome}</td><td className="num">{r.ip_address}</td></tr>)}</tbody></table></div>
        )}<Pager page={data.page} pageSize={data.page_size} total={data.total} onPage={(page) => set({ page })} /></div>
      )}
    </>
  );
}
