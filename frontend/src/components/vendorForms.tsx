import { useState } from "react";
import { api, errorText } from "../lib/api";
import { label } from "../lib/format";
import type { Vendor } from "../lib/types";
import { Button, Dialog, Field, Input, Notice, Select, Textarea, useToast } from "./ui";

const BLANK = { company_name: "", contact_person: "", email: "", industry: "", website: "", description: "", criticality: "medium", data_access_level: "internal" };

export function VendorDialog({ open, vendor, onClose, onSaved }: { open: boolean; vendor?: Vendor; onClose: () => void; onSaved: (v: Vendor) => void }) {
  return <Dialog open={open} onClose={onClose} title={vendor ? "Edit vendor" : "Add vendor"}><VendorForm vendor={vendor} onClose={onClose} onSaved={onSaved} /></Dialog>;
}

function VendorForm({ vendor, onClose, onSaved }: { vendor?: Vendor; onClose: () => void; onSaved: (v: Vendor) => void }) {
  const [f, setF] = useState(() => (vendor ? { ...BLANK, ...Object.fromEntries(Object.keys(BLANK).map((k) => [k, String(vendor[k as keyof Vendor] ?? "")])) } : BLANK));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const toast = useToast();
  const set = (k: keyof typeof BLANK) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });
  return (
    <form className="grid gap-4 sm:grid-cols-2" onSubmit={async (e) => {
      e.preventDefault();
      setBusy(true);
      setError("");
      try {
        const body = { ...f, website: f.website || null };
        const r = vendor ? await api.patch<Vendor>(`/vendors/${vendor.id}`, body) : await api.post<Vendor>("/vendors", body);
        toast.ok(vendor ? "Changes saved" : `${r.data.company_name} added`);
        onSaved(r.data);
      } catch (x) { setError(errorText(x)); } finally { setBusy(false); }
    }}>
      {error && <div className="sm:col-span-2 -mb-5"><Notice tone="bad"><span role="alert">{error}</span></Notice></div>}
      <Field label="Company name" className="sm:col-span-2"><Input required minLength={2} maxLength={160} value={f.company_name} onChange={set("company_name")} /></Field>
      <Field label="Contact person"><Input required minLength={2} value={f.contact_person} onChange={set("contact_person")} /></Field>
      <Field label="Email"><Input required type="email" value={f.email} onChange={set("email")} /></Field>
      <Field label="Industry"><Input required minLength={2} value={f.industry} onChange={set("industry")} /></Field>
      <Field label="Website"><Input type="url" placeholder="https://" value={f.website} onChange={set("website")} /></Field>
      <Field label="Criticality" hint="How much you depend on this vendor"><Select value={f.criticality} onChange={set("criticality")}>{["low", "medium", "high", "critical"].map((x) => <option key={x} value={x}>{label(x)}</option>)}</Select></Field>
      <Field label="Data access" hint="Most sensitive data they can reach"><Select value={f.data_access_level} onChange={set("data_access_level")}>{["none", "public", "internal", "confidential", "restricted"].map((x) => <option key={x} value={x}>{label(x)}</option>)}</Select></Field>
      <Field label="Description" className="sm:col-span-2"><Textarea maxLength={4000} value={f.description} onChange={set("description")} /></Field>
      <div className="flex justify-end gap-2 sm:col-span-2"><Button variant="secondary" onClick={onClose}>Cancel</Button><Button type="submit" busy={busy}>{vendor ? "Save changes" : "Add vendor"}</Button></div>
    </form>
  );
}

export function AssignDialog({ vendor, onClose, onDone }: { vendor: Vendor | null; onClose: () => void; onDone: () => void }) {
  return <Dialog open={!!vendor} onClose={onClose} title={`Assign assessment to ${vendor?.company_name ?? ""}`}>{vendor && <AssignForm vendor={vendor} onClose={onClose} onDone={onDone} />}</Dialog>;
}
function AssignForm({ vendor, onClose, onDone }: { vendor: Vendor; onClose: () => void; onDone: () => void }) {
  const iso = (days: number) => { const d = new Date(Date.now() + days * 864e5); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; };
  const [title, setTitle] = useState(`Security assessment ${new Date().toLocaleDateString("en-GB", { month: "long", year: "numeric" })}`);
  const [due, setDue] = useState(iso(21));
  const [busy, setBusy] = useState(false);
  const toast = useToast();
  return (
    <form className="space-y-4" onSubmit={async (e) => {
      e.preventDefault();
      setBusy(true);
      try { await api.post("/assessments", { vendor_id: vendor.id, title, due_date: due || null }); toast.ok("Assessment assigned"); onDone(); } catch (x) { toast.fail(x); } finally { setBusy(false); }
    }}>
      <p className="text-muted">The vendor gets the Standard Security Questionnaire and can upload documents as evidence.</p>
      <Field label="Title"><Input required minLength={3} value={title} onChange={(e) => setTitle(e.target.value)} /></Field>
      <Field label="Due date"><Input type="date" min={iso(0)} value={due} onChange={(e) => setDue(e.target.value)} /></Field>
      <div className="flex justify-end gap-2"><Button variant="secondary" onClick={onClose}>Cancel</Button><Button type="submit" busy={busy}>Assign assessment</Button></div>
    </form>
  );
}
