import { Upload } from "lucide-react";
import { useMemo, useRef, useState } from "react";
import { DocumentTable } from "../components/DocumentTable";
import { Button, Confirm, Field, Input, LoadError, Loading, PageHeader, Panel, Select, useToast } from "../components/ui";
import { api, useApi } from "../lib/api";
import { useUser } from "../lib/auth";
import { label, size } from "../lib/format";
import type { Doc } from "../lib/types";

const TYPES = ["security_policy", "access_control_policy", "encryption_policy", "backup_policy", "incident_response_plan", "vulnerability_report", "other"];

export default function Documents() {
  const vendor = useUser().role === "vendor", toast = useToast();
  const { data, error, reload } = useApi<Doc[]>("/documents");
  const [del, setDel] = useState<Doc | null>(null);
  const [text, setText] = useState("");
  const [type, setType] = useState("");
  const shown = useMemo(() => (data ?? []).filter((d) => (!type || d.document_type === type) && `${d.original_filename} ${d.vendor_name}`.toLowerCase().includes(text.toLowerCase())), [data, text, type]);
  return (
    <>
      <PageHeader title="Documents" sub={vendor ? "Evidence for your answers. Only you and your customer's security team can open these files." : "Security documents uploaded by vendors."} />
      {vendor && <UploadPanel onDone={reload} />}
      {error ? <LoadError message={error} retry={reload} /> : !data ? <Loading /> : <>
        {data.length > 0 && <div className="mb-4 flex flex-wrap gap-2">
          <Input type="search" aria-label="Search documents" placeholder={vendor ? "Search by file name" : "Search by file name or vendor"} className="min-w-56 flex-1" value={text} onChange={(e) => setText(e.target.value)} />
          <Select aria-label="Document type" className="!w-auto" value={type} onChange={(e) => setType(e.target.value)}><option value="">Type: all</option>{TYPES.map((t) => <option key={t} value={t}>{label(t)}</option>)}</Select>
        </div>}
        <Panel flush><DocumentTable docs={shown} showVendor={!vendor} onDelete={vendor ? setDel : undefined} empty={data.length ? "Nothing matches this search." : vendor ? "Upload policies and reports that show your controls are in place." : "Vendors have not uploaded anything yet."} /></Panel>
      </>}
      <Confirm open={!!del} title="Delete this document?" action="Delete document" danger onClose={() => setDel(null)} onConfirm={async () => {
        try { await api.delete(`/documents/${del!.id}`); toast.ok("Document deleted"); void reload(); } catch (e) { toast.fail(e); }
        setDel(null);
      }}>{del?.original_filename} is removed permanently. Answers that rely on it can no longer be verified.</Confirm>
    </>
  );
}

function UploadPanel({ onDone }: { onDone: () => void }) {
  const [type, setType] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [pct, setPct] = useState<number | null>(null);
  const [over, setOver] = useState(false);
  const [error, setError] = useState("");
  const input = useRef<HTMLInputElement>(null);
  const toast = useToast();
  const pick = (f: File | undefined) => {
    if (!f) return;
    const bad = !/\.pdf$/i.test(f.name) ? "Only PDF files can be uploaded" : "";
    setError(bad);
    setFile(bad ? null : f);
  };
  return (
    <Panel title="Upload a document" sub="PDF only. Files with a password or scripts are refused." className="mb-6">
      <form className="grid items-end gap-4 md:grid-cols-[1fr_16rem_auto]" onSubmit={async (e) => {
        e.preventDefault();
        if (!file) { setError("Choose a PDF file"); return; }
        const body = new FormData();
        body.append("document_type", type);
        body.append("file", file);
        setPct(0);
        try {
          await api.post("/documents", body, { onUploadProgress: (p) => setPct(p.total ? Math.round((100 * p.loaded) / p.total) : 0) });
          toast.ok("Document uploaded");
          setFile(null); setType("");
          onDone();
        } catch (x) { toast.fail(x); } finally { setPct(null); }
      }}>
        <div>
          <input ref={input} type="file" accept="application/pdf,.pdf" className="sr-only" tabIndex={-1} aria-label="PDF file" onChange={(e) => { pick(e.target.files?.[0]); e.target.value = ""; }} />
          <button type="button" onClick={() => input.current?.click()} onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)} onDrop={(e) => { e.preventDefault(); setOver(false); pick(e.dataTransfer.files[0]); }}
            className={`flex w-full items-center gap-3 rounded-[5px] border border-dashed px-4 py-3 text-left ${over ? "border-blue bg-blue-wash" : "border-[#8a9bb1] hover:bg-[#f8fafc]"}`}>
            <Upload size={20} className="shrink-0 text-muted" /><span className="min-w-0 break-words">{file ? <><b>{file.name}</b>, {size(file.size)}</> : "Drop a PDF here, or select to choose one"}</span>
          </button>
          {error && <p role="alert" className="mt-1 text-sm text-high">{error}</p>}
        </div>
        <Field label="Document type"><Select required value={type} onChange={(e) => setType(e.target.value)}><option value="">Choose a type</option>{TYPES.map((t) => <option key={t} value={t}>{label(t)}</option>)}</Select></Field>
        <Button type="submit" busy={pct !== null}>{pct !== null ? `Uploading ${pct}%` : "Upload document"}</Button>
      </form>
    </Panel>
  );
}
