import { UserPlus } from "lucide-react";
import { useState } from "react";
import { Button, Confirm, Dialog, Field, Input, LoadError, Loading, Notice, PageHeader, Panel, Select, useToast } from "../components/ui";
import { api, errorText, useApi } from "../lib/api";
import { useUser } from "../lib/auth";
import { ago, label } from "../lib/format";
import type { Page, User, Vendor } from "../lib/types";

/** 20 random characters, with every character class present. */
function makePassword() {
  const sets = ["abcdefghjkmnpqrstuvwxyz", "ABCDEFGHJKLMNPQRSTUVWXYZ", "23456789", "-_!%"];
  const pick = (s: string) => { const max = 256 - (256 % s.length); let n; do { n = crypto.getRandomValues(new Uint8Array(1))[0]; } while (n >= max); return s[n % s.length]; };
  return [...sets, ...Array.from({ length: 16 }, () => sets.join(""))].map(pick).join("");
}

export default function Users() {
  const me = useUser(), toast = useToast();
  const { data, error, reload } = useApi<User[]>("/users");
  const [adding, setAdding] = useState(false);
  const [reset, setReset] = useState<User | null>(null);
  const [off, setOff] = useState<User | null>(null);
  const [text, setText] = useState("");
  const [role, setRole] = useState("");
  const setActive = async (u: User, is_active: boolean) => { try { await api.patch(`/users/${u.id}`, { is_active }); toast.ok(is_active ? "Account activated" : "Account deactivated"); void reload(); } catch (e) { toast.fail(e); } setOff(null); };
  const rows = (data ?? []).filter((u) => (!role || u.role === role) && `${u.full_name} ${u.email} ${u.vendor_name ?? ""}`.toLowerCase().includes(text.toLowerCase()));
  return (
    <>
      <PageHeader title="Users" sub="Accounts for your team and for vendor contacts." actions={<Button icon={UserPlus} onClick={() => setAdding(true)}>Add user</Button>} />
      <div className="mb-4 flex flex-wrap gap-2"><Input type="search" aria-label="Search users" placeholder="Search by name, email or vendor" className="min-w-56 flex-1" value={text} onChange={(e) => setText(e.target.value)} /><Select aria-label="Role" className="!w-auto" value={role} onChange={(e) => setRole(e.target.value)}><option value="">Role: all</option>{["admin", "analyst", "vendor"].map((r) => <option key={r} value={r}>{label(r)}</option>)}</Select></div>
      {error ? <LoadError message={error} retry={reload} /> : !data ? <Loading /> : (
        <Panel flush><div className="overflow-x-auto"><table className="data"><thead><tr><th>User</th><th>Role</th><th>Status</th><th>Last sign-in</th><th><span className="sr-only">Actions</span></th></tr></thead>
          <tbody>{rows.map((u) => (
            <tr key={u.id}><td><b className="font-semibold">{u.full_name}</b>{u.id === me.id && <span className="text-muted"> (you)</span>}<div className="text-muted">{u.email}</div></td><td>{label(u.role)}{u.vendor_name && <div className="text-muted">{u.vendor_name}</div>}</td>
              <td>{u.is_active ? "Active" : <span className="font-semibold text-high">Deactivated</span>}{u.is_active && u.must_change_password && <div className="text-muted">Temporary password</div>}</td><td className="whitespace-nowrap">{u.last_login_at ? ago(u.last_login_at) : "Never"}</td>
              <td className="text-right whitespace-nowrap">{u.id !== me.id && <><Button small variant="quiet" onClick={() => setReset(u)}>Reset password</Button>{u.is_active ? <Button small variant="quiet" className="!text-high" onClick={() => setOff(u)}>Deactivate</Button> : <Button small variant="quiet" onClick={() => setActive(u, true)}>Activate</Button>}</>}</td></tr>
          ))}</tbody></table></div></Panel>
      )}
      <Dialog open={adding} onClose={() => setAdding(false)} title="Add user"><AddUser onClose={() => setAdding(false)} onDone={reload} /></Dialog>
      <Dialog open={!!reset} onClose={() => setReset(null)} title={`Reset password for ${reset?.full_name}`}>{reset && <ResetPassword u={reset} onClose={() => { setReset(null); void reload(); }} />}</Dialog>
      <Confirm open={!!off} title={`Deactivate ${off?.full_name}?`} action="Deactivate account" danger onClose={() => setOff(null)} onConfirm={() => setActive(off!, false)}>They are signed out at once and cannot sign in until you activate the account again.</Confirm>
    </>
  );
}

function Handover({ email, password, onClose }: { email: string; password: string; onClose: () => void }) {
  return <div><Notice tone="good" title="Send these details over a secure channel">The password is shown only now. They must change it when they first sign in.</Notice>
    <dl className="grid grid-cols-[10rem_minmax(0,1fr)] gap-y-2"><dt className="text-muted">Email</dt><dd className="break-all">{email}</dd><dt className="text-muted">Temporary password</dt><dd className="font-semibold break-all select-all">{password}</dd></dl>
    <div className="mt-5 flex justify-end"><Button onClick={onClose}>Done</Button></div></div>;
}

function AddUser({ onClose, onDone }: { onClose: () => void; onDone: () => void }) {
  const vendors = useApi<Page<Vendor>>("/vendors", { page_size: 100 });
  const [f, setF] = useState({ full_name: "", email: "", role: "analyst", vendor_id: "" });
  const [pw] = useState(makePassword);
  const [st, setSt] = useState<{ busy?: boolean; error?: string; done?: boolean }>({});
  if (st.done) return <Handover email={f.email} password={pw} onClose={onClose} />;
  return (
    <form className="space-y-4" onSubmit={async (e) => { e.preventDefault(); setSt({ busy: true }); try { await api.post("/users", { ...f, vendor_id: f.role === "vendor" ? f.vendor_id : null, temporary_password: pw }); setSt({ done: true }); onDone(); } catch (x) { setSt({ error: errorText(x) }); } }}>
      {st.error && <Notice tone="bad"><span role="alert">{st.error}</span></Notice>}
      <Field label="Full name"><Input required minLength={2} value={f.full_name} onChange={(e) => setF({ ...f, full_name: e.target.value })} /></Field>
      <Field label="Email"><Input required type="email" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} /></Field>
      <Field label="Role"><Select value={f.role} onChange={(e) => setF({ ...f, role: e.target.value })}><option value="analyst">Security analyst: reviews assessments</option><option value="admin">Admin: manages vendors, users and settings</option><option value="vendor">Vendor: answers questionnaires</option></Select></Field>
      {f.role === "vendor" && <Field label="Vendor company" hint="They see only this company's records"><Select required value={f.vendor_id} onChange={(e) => setF({ ...f, vendor_id: e.target.value })}><option value="">Choose a vendor</option>{vendors.data?.items.map((v) => <option key={v.id} value={v.id}>{v.company_name}</option>)}</Select></Field>}
      <div className="flex justify-end gap-2"><Button variant="secondary" onClick={onClose}>Cancel</Button><Button type="submit" busy={st.busy}>Add user</Button></div>
    </form>
  );
}
function ResetPassword({ u, onClose }: { u: User; onClose: () => void }) {
  const [pw] = useState(makePassword);
  const [done, setDone] = useState(false);
  const [busy, setBusy] = useState(false);
  const toast = useToast();
  if (done) return <Handover email={u.email} password={pw} onClose={onClose} />;
  return <><p className="text-muted">This creates a temporary password and signs them out everywhere.</p><div className="mt-5 flex justify-end gap-2"><Button variant="secondary" onClick={onClose}>Cancel</Button><Button busy={busy} onClick={async () => { setBusy(true); try { await api.patch(`/users/${u.id}`, { temporary_password: pw }); setDone(true); } catch (e) { toast.fail(e); } setBusy(false); }}>Reset password</Button></div></>;
}
