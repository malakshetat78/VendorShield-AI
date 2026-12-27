import { ClipboardPlus, Pencil } from "lucide-react";
import { useState, type ReactNode } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { DocumentTable } from "../components/DocumentTable";
import { RiskBadge, RiskCell, RiskTrack, StageLabel, TrackLegend } from "../components/risk";
import { Button, Confirm, Empty, LoadError, Loading, Notice, PageHeader, Panel, useToast } from "../components/ui";
import { AssignDialog, VendorDialog } from "../components/vendorForms";
import { api, readError, useApi } from "../lib/api";
import { useUser } from "../lib/auth";
import { date, label } from "../lib/format";
import type { Assessment, Doc, Vendor, VendorStatus } from "../lib/types";

export default function VendorDetails() {
  const { id = "" } = useParams(), go = useNavigate(), toast = useToast(), user = useUser();
  const { data: v, setData, error, reload } = useApi<Vendor>(`/vendors/${id}`);
  const list = useApi<Assessment[]>("/assessments", { vendor_id: id });
  const docs = useApi<Doc[]>("/documents", { vendor_id: id });
  const [dlg, setDlg] = useState<"edit" | "assign" | "deactivate" | "delete" | null>(null);
  if (error) return <LoadError message={error} retry={reload} />;
  if (!v) return <Loading />;
  const admin = user.is("admin");
  const setStatus = async (status: VendorStatus, done: string) => {
    try { setData((await api.patch<Vendor>(`/vendors/${id}`, { status })).data); toast.ok(done); setDlg(null); } catch (e) { toast.fail(e); }
  };
  const facts: [string, ReactNode][] = [
    ["Contact person", v.contact_person], ["Email", <a className="link break-all" href={`mailto:${v.email}`}>{v.email}</a>],
    ["Website", v.website ? <a className="link break-all" href={v.website} target="_blank" rel="noopener noreferrer">{v.website.replace(/^https?:\/\/(www\.)?/, "")}</a> : "Not provided"],
    ["Industry", v.industry], ["Criticality", label(v.criticality)], ["Data access", label(v.data_access_level)], ["Registered", date(v.registration_date)], ["Status", label(v.status)],
  ];
  return (
    <>
      <PageHeader title={v.company_name} sub={v.description || undefined} actions={admin && <>
        <Button variant="secondary" icon={Pencil} onClick={() => setDlg("edit")}>Edit</Button>
        {v.status === "active" && !v.has_open_assessment && <Button icon={ClipboardPlus} onClick={() => setDlg("assign")}>Assign assessment</Button>}
      </>} />
      {v.status === "pending_approval" && <Notice tone="warn" title="This company registered itself" action={admin && <Button small onClick={() => setStatus("active", "Vendor approved")}>Approve vendor</Button>}>Check who they are before you approve them. They cannot be assessed until then.</Notice>}
      {v.status === "inactive" && <Notice tone="warn" title="This vendor is deactivated" action={admin && <Button small onClick={() => setStatus("active", "Vendor activated")}>Activate vendor</Button>}>Its users cannot sign in. Its records are kept.</Notice>}
      <div className="grid gap-5 lg:grid-cols-3">
        <Panel title="Profile">
          <dl className="grid grid-cols-[8rem_minmax(0,1fr)] gap-y-2.5">{facts.map(([k, val]) => <div key={k} className="contents"><dt className="text-muted">{k}</dt><dd>{val}</dd></div>)}</dl>
        </Panel>
        <Panel title="Current rating" sub={v.rating ? `From the assessment completed ${date(v.rating.completed_at)}` : undefined} className="lg:col-span-2" action={v.rating && <Link className="link" to={`/assessments/${v.rating.assessment_id}`}>View results</Link>}>
          {!v.rating?.risk_level ? <Empty title="Not rated yet">A rating appears when an analyst completes an assessment.</Empty> : <>
            <div className="flex flex-wrap items-end gap-x-6"><span className="num text-6xl leading-none font-bold tracking-tight">{v.rating.risk_score}</span><span className="pb-1 text-lg"><RiskBadge level={v.rating.risk_level} /></span></div>
            <div className="mt-5"><RiskTrack r={v.rating} tall /><TrackLegend level={v.rating.risk_level} /></div>
            <dl className="mt-5 flex flex-wrap gap-x-10 gap-y-3 border-t border-line pt-4">
              {[["Compliance score", v.rating.compliance_score], ["Questions answered", `${v.rating.completeness}%`], ["Evidence confidence", `${v.rating.evidence_confidence}%`]].map(([k, n]) => <div key={k}><dd className="num text-xl font-bold">{n}</dd><dt className="text-sm text-muted">{k}</dt></div>)}
            </dl></>}
        </Panel>
        <Panel title="Assessments" className="lg:col-span-3" flush>
          {!list.data ? <Loading /> : list.data.length === 0 ? <Empty title="Never assessed">{admin ? "Assign an assessment to send this vendor a questionnaire." : "An admin can assign the first assessment."}</Empty> : (
            <div className="overflow-x-auto"><table className="data"><thead><tr><th>Assessment</th><th>Status</th><th>Answered</th><th>Due</th><th>Risk</th></tr></thead><tbody>
              {list.data.map((a) => <tr key={a.id}><td><Link className="link" to={`/assessments/${a.id}`}>{a.title}</Link></td><td><StageLabel s={a.status} /></td><td className="num">{a.progress.percent}%</td><td className="whitespace-nowrap">{date(a.due_date) || "No date"}</td><td><RiskCell r={a.rating} />{a.rating && a.status !== "completed" && <span className="text-sm text-muted">Provisional</span>}</td></tr>)}
            </tbody></table></div>
          )}
        </Panel>
        <Panel title="Documents" className="lg:col-span-3" flush>{docs.data ? <DocumentTable docs={docs.data} empty="This vendor has not uploaded any documents." /> : <Loading />}</Panel>
      </div>
      {admin && v.status !== "inactive" && (
        <div className="mt-8 flex flex-wrap gap-2 border-t border-line pt-5"><Button variant="secondary" onClick={() => setDlg("deactivate")}>Deactivate vendor</Button><Button variant="quiet" className="!text-high" onClick={() => setDlg("delete")}>Delete vendor</Button></div>
      )}
      <VendorDialog open={dlg === "edit"} vendor={v} onClose={() => setDlg(null)} onSaved={(n) => { setData(n); setDlg(null); }} />
      <AssignDialog vendor={dlg === "assign" ? v : null} onClose={() => setDlg(null)} onDone={() => { setDlg(null); void reload(); void list.reload(); }} />
      <Confirm open={dlg === "deactivate"} title={`Deactivate ${v.company_name}?`} action="Deactivate vendor" danger onClose={() => setDlg(null)} onConfirm={() => setStatus("inactive", "Vendor deactivated")}>Its users are signed out and cannot sign in again. Assessments, documents and reports are kept, and you can activate the vendor later.</Confirm>
      <Confirm open={dlg === "delete"} title={`Delete ${v.company_name}?`} action="Delete vendor" danger onClose={() => setDlg(null)} onConfirm={async () => {
        try { await api.delete(`/vendors/${id}`); toast.ok("Vendor deleted"); go("/vendors"); } catch (e) { toast.fail(readError(e).message); setDlg(null); }
      }}>This cannot be undone. Only vendors without assessments, documents or users can be deleted. Deactivate the others.</Confirm>
    </>
  );
}
