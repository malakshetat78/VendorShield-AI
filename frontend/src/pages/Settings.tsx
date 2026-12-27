import { useState } from "react";
import { Button, Field, Input, LoadError, Loading, Notice, PageHeader, Panel, Tabs, Textarea, useToast } from "../components/ui";
import { api, errorText, useApi } from "../lib/api";
import { useAuth, useUser } from "../lib/auth";
import { date, label } from "../lib/format";
import type { ScoringSettings, User, VendorProfile } from "../lib/types";
import { PasswordForm } from "./Access";

type Tab = "account" | "company" | "scoring";

export default function SettingsPage() {
  const user = useUser();
  const [tab, setTab] = useState<Tab>("account");
  const tabs: { id: Tab; label: string }[] = [{ id: "account", label: "Your account" }];
  if (user.role === "vendor") tabs.push({ id: "company", label: "Company profile" }); else tabs.push({ id: "scoring", label: "Risk scoring" });
  return (<><PageHeader title="Profile and settings" /><Tabs tabs={tabs} value={tab} onChange={setTab} />{tab === "account" ? <Account /> : tab === "company" ? <Company /> : <Scoring />}</>);
}

function Account() {
  const user = useUser(), { setUser } = useAuth(), toast = useToast();
  const [name, setName] = useState(user.full_name);
  return (
    <div className="grid items-start gap-5 lg:grid-cols-2">
      <Panel title="Profile"><form className="max-w-sm space-y-4" onSubmit={async (e) => { e.preventDefault(); try { setUser((await api.patch<User>("/auth/me", { full_name: name })).data); toast.ok("Changes saved"); } catch (x) { toast.fail(x); } }}>
        <Field label="Full name"><Input required minLength={2} value={name} onChange={(e) => setName(e.target.value)} /></Field>
        <dl className="space-y-2"><div><dt className="text-sm font-semibold">Email</dt><dd>{user.email}</dd></div><div><dt className="text-sm font-semibold">Role</dt><dd>{label(user.role)}</dd></div></dl>
        <Button type="submit" disabled={name.trim() === user.full_name}>Save changes</Button></form></Panel>
      <Panel title="Password" sub="Changing it signs you out on your other devices"><PasswordForm onDone={() => toast.ok("Password changed")} /></Panel>
    </div>
  );
}

function Company() {
  const { data, error, setData, reload } = useApi<VendorProfile>("/vendors/me");
  if (error) return <LoadError message={error} retry={reload} />;
  return data ? <CompanyForm v={data} onSaved={setData} /> : <Loading />;
}
function CompanyForm({ v, onSaved }: { v: VendorProfile; onSaved: (v: VendorProfile) => void }) {
  const [f, setF] = useState({ contact_person: v.contact_person, email: v.email, industry: v.industry, website: v.website ?? "", description: v.description });
  const [error, setError] = useState("");
  const toast = useToast();
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });
  return (
    <Panel title={v.company_name} sub={`Registered ${date(v.registration_date)}. Ask your customer if the company name needs to change.`}>
      <form className="grid max-w-2xl gap-4 sm:grid-cols-2" onSubmit={async (e) => { e.preventDefault(); setError(""); try { onSaved((await api.patch<VendorProfile>("/vendors/me", { ...f, website: f.website || null })).data); toast.ok("Changes saved"); } catch (x) { setError(errorText(x)); } }}>
        {error && <div className="-mb-5 sm:col-span-2"><Notice tone="bad"><span role="alert">{error}</span></Notice></div>}
        <Field label="Contact person"><Input required minLength={2} value={f.contact_person} onChange={set("contact_person")} /></Field><Field label="Contact email"><Input required type="email" value={f.email} onChange={set("email")} /></Field>
        <Field label="Industry"><Input required minLength={2} value={f.industry} onChange={set("industry")} /></Field><Field label="Website"><Input type="url" placeholder="https://" value={f.website} onChange={set("website")} /></Field>
        <Field label="Company description" className="sm:col-span-2"><Textarea rows={4} maxLength={4000} value={f.description} onChange={set("description")} /></Field>
        <div><Button type="submit">Save changes</Button></div>
      </form>
    </Panel>
  );
}

function Scoring() {
  const { data, error, setData, reload } = useApi<ScoringSettings>("/settings/scoring");
  if (error) return <LoadError message={error} retry={reload} />;
  return data ? <ScoringForm key={JSON.stringify(data)} s={data} onSaved={setData} /> : <Loading />;
}
function ScoringForm({ s, onSaved }: { s: ScoringSettings; onSaved: (s: ScoringSettings) => void }) {
  const admin = useUser().role === "admin", toast = useToast();
  const [w, setW] = useState(() => Object.fromEntries(s.controls.map((c) => [c.key, String(c.weight)])));
  const [f, setF] = useState({ low: String(s.low_max), med: String(s.medium_max), partial: String(Math.round(s.partial_credit * 100)), ins: String(Math.round(s.insufficient_credit * 100)) });
  const [error, setError] = useState("");
  const total = Math.round(Object.values(w).reduce((a, b) => a + (Number(b) || 0), 0) * 100) / 100;
  const n = (k: keyof typeof f, name: string, hint: string, max: number) => <Field label={name} hint={hint}><Input type="number" min={0} max={max} required disabled={!admin} value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })} /></Field>;
  return (
    <form className="grid items-start gap-5 lg:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]" onSubmit={async (e) => { e.preventDefault(); setError(""); try {
      onSaved((await api.put<ScoringSettings>("/settings/scoring", { low_max: Number(f.low), medium_max: Number(f.med), partial_credit: Number(f.partial) / 100, insufficient_credit: Number(f.ins) / 100, weights: s.controls.map((c) => ({ key: c.key, weight: Number(w[c.key]) || 0 })) })).data); toast.ok("Scoring settings saved"); } catch (x) { setError(errorText(x)); } }}>
      <Panel title="Control weights" sub="A control with weight 0 is assessed and reported, but does not change the score" flush>
        <table className="data"><thead><tr><th>Control</th><th className="w-32 !text-right">Weight, %</th></tr></thead><tbody>{s.controls.map((c) => <tr key={c.key}><td><label htmlFor={`w-${c.key}`} className="font-semibold">{c.name}</label><div className="text-muted">{c.description}</div></td><td><Input id={`w-${c.key}`} type="number" min={0} max={100} step="0.5" disabled={!admin} className="num text-right" value={w[c.key]} onChange={(e) => setW({ ...w, [c.key]: e.target.value })} /></td></tr>)}
          <tr><td className="font-semibold">Total</td><td className={`num text-right font-bold ${total === 100 ? "text-low" : "text-high"}`}>{total}{total !== 100 && <div className="text-sm font-semibold">Must be 100</div>}</td></tr></tbody></table>
      </Panel>
      <div className="space-y-5">
        <Panel title="Thresholds and credit"><div className="space-y-4">{n("low", "Low risk, up to", "Risk score from 0", 98)}{n("med", "Medium risk, up to", "Anything above this is high risk", 99)}{n("partial", "Credit for partial implementation, %", "Share of the weight that is earned", 100)}{n("ins", "Credit for insufficient evidence, %", "Kept apart from confirmed gaps whatever the value", 100)}</div></Panel>
        {error && <Notice tone="bad"><span role="alert">{error}</span></Notice>}
        {admin ? <><p className="text-sm text-muted">Changes apply to assessments under review. Completed assessments keep the score they were signed off with.</p><Button type="submit" disabled={total !== 100}>Save scoring settings</Button></> : <p className="text-muted">Only admins can change these settings.</p>}
      </div>
    </form>
  );
}
