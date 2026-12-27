import { Download, Eye, FileText, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { downloadFile, errorText, fetchBlob } from "../lib/api";
import { date, label, plural, size } from "../lib/format";
import type { Doc } from "../lib/types";
import { Button, Dialog, Empty, LoadError, Loading, useToast } from "./ui";

/** The file is fetched with the session, then shown from memory, so no shareable link to it ever exists. */
export function PreviewDialog({ doc, onClose }: { doc: Pick<Doc, "id" | "original_filename"> | null; onClose: () => void }) {
  const [url, setUrl] = useState("");
  const [error, setError] = useState("");
  const id = doc?.id;
  useEffect(() => {
    setUrl(""); setError("");
    if (!id) return;
    let href = "", live = true;
    fetchBlob(`/documents/${id}/content?disposition=inline`).then(({ blob }) => { if (live) { href = URL.createObjectURL(blob); setUrl(href); } }).catch((e) => live && setError(errorText(e)));
    return () => { live = false; if (href) URL.revokeObjectURL(href); };
  }, [id]);
  return (
    <Dialog open={!!doc} onClose={onClose} title={doc?.original_filename ?? ""} wide>
      {error ? <LoadError message={error} /> : url ? <iframe src={url} title={doc?.original_filename} className="h-[74dvh] w-full rounded border border-line" /> : <Loading text="Opening document" />}
    </Dialog>
  );
}

export function DocumentTable({ docs, empty, showVendor, onDelete }: { docs: Doc[]; empty: string; showVendor?: boolean; onDelete?: (d: Doc) => void }) {
  const [view, setView] = useState<Doc | null>(null);
  const toast = useToast();
  if (!docs.length) return <Empty title="No documents">{empty}</Empty>;
  return (
    <>
      <div className="overflow-x-auto"><table className="data">
        <thead><tr><th>Document</th>{showVendor && <th>Vendor</th>}<th>Type</th><th>Uploaded</th><th><span className="sr-only">Actions</span></th></tr></thead>
        <tbody>{docs.map((d) => (
          <tr key={d.id}>
            <td className="min-w-64"><div className="flex items-start gap-3"><FileText size={20} className="mt-0.5 shrink-0 text-muted" /><div className="min-w-0"><span className="font-semibold break-words">{d.original_filename}</span><div className="text-muted">{plural(d.page_count, "page")}, {size(d.size_bytes)}</div>
              {d.extraction_status !== "extracted" && <div className="font-semibold text-medium">No readable text, so the analysis cannot use it</div>}</div></div></td>
            {showVendor && <td><Link className="link" to={`/vendors/${d.vendor_id}`}>{d.vendor_name}</Link></td>}
            <td>{label(d.document_type)}</td><td className="whitespace-nowrap">{date(d.created_at)}</td>
            <td><div className="flex justify-end gap-1">
              <Button small variant="quiet" icon={Eye} onClick={() => setView(d)}>Preview</Button>
              <Button small variant="quiet" icon={Download} onClick={() => downloadFile(`/documents/${d.id}/content`).catch(toast.fail)}>Download</Button>
              {onDelete && <Button small variant="quiet" className="!text-high" icon={Trash2} onClick={() => onDelete(d)}>Delete</Button>}
            </div></td>
          </tr>
        ))}</tbody>
      </table></div>
      <PreviewDialog doc={view} onClose={() => setView(null)} />
    </>
  );
}
