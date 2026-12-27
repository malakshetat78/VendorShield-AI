import { useState, type FormEvent, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { Logo } from "../components/Layout";
import { RiskBadge, RiskTrack } from "../components/risk";
import { Button, Field, Input, Notice } from "../components/ui";
import { api, errorText } from "../lib/api";
import { useAuth } from "../lib/auth";
import type { RiskLevel, Session } from "../lib/types";

const SAMPLE = [
  { name: "Multi-factor authentication", weight: 25 },
  { name: "Data encryption", weight: 25 },
  { name: "Backup and recovery", weight: 20 },
  { name: "Incident response", weight: 15 },
  { name: "Access review", weight: 15 },
];
const STATES = ["In place", "Not verified", "Missing"] as const;

/** The scoring rule itself, small enough to try before signing in. */
function ScoreSample() {
  const [st, setSt] = useState([1, 0, 1, 0, 2]);
  const sum = (k: number) => SAMPLE.reduce((n, c, i) => n + (st[i] === k ? c.weight : 0), 0);
  const confirmed = sum(2), unverified = sum(1), risk = confirmed + unverified;
  const level: RiskLevel = risk <= 30 ? "low" : risk <= 60 ? "medium" : "high";
  return (
    <div className="rounded-lg bg-white p-5 text-ink sm:p-6">
      <div className="mb-3 flex items-center justify-between"><p className="font-semibold">Example vendor</p><RiskBadge level={level} /></div>
      <div className="flex items-start gap-5">
        <span className="num w-16 text-5xl leading-[0.9] font-bold tracking-tight" aria-live="polite">{risk}</span>
        <div className="flex-1"><RiskTrack tall r={{ risk_score: risk, risk_level: level, confirmed_risk: confirmed, unverified_risk: unverified, low_max: 30, medium_max: 60 }} /></div>
      </div>
      <ul className="mt-2 divide-y divide-line border-t border-line">
        {SAMPLE.map((c, i) => (
          <li key={c.name} className="flex items-center justify-between gap-3 py-1.5">
            <span>{c.name}</span>
            <button type="button" onClick={() => setSt((s) => s.map((v, j) => (j === i ? (v + 1) % 3 : v)))} aria-label={`${c.name}: ${STATES[st[i]]}. Change`}
              className={`w-28 rounded border px-2 py-1 text-sm font-semibold ${["border-low/40 bg-low-wash text-low", "border-[#8494aa] bg-white text-[#4c5d74]", "border-high/40 bg-high-wash text-high"][st[i]]}`}>
              {STATES[st[i]]}
            </button>
          </li>
        ))}
      </ul>
      <p className="mt-3 text-sm text-muted">Select a status to see how it moves the score. Claims without evidence count as unverified, not as missing.</p>
    </div>
  );
}

function Split({ children }: { children: ReactNode }) {
  return (
    <div className="min-h-dvh lg:grid lg:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)]">
      <div className="flex flex-col justify-between gap-10 bg-navy p-6 text-white lg:p-12">
        <Logo />
        <div className="hidden w-full max-w-xl lg:block">
          <p className="mb-6 text-[2.1rem] leading-[1.15] font-semibold tracking-tight text-balance">Know what a vendor can prove before you share your data.</p>
          <ScoreSample />
        </div>
        <span className="hidden lg:block" />
      </div>
      <div className="flex items-center justify-center p-6 lg:p-12"><div className="w-full max-w-sm">{children}</div></div>
    </div>
  );
}

function useSubmit(run: () => Promise<void>) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try { await run(); } catch (x) { setError(errorText(x)); } finally { setBusy(false); }
  };
  return { busy, error, setError, onSubmit };
}

export function Login() {
  const { start, expired } = useAuth();
  const [f, setF] = useState({ email: "", password: "" });
  const { busy, error, onSubmit } = useSubmit(async () => start((await api.post<Session>("/auth/login", f)).data));
  return (
    <Split>
      <h1 className="mb-6 text-2xl">Sign in</h1>
      {expired && !error && <Notice tone="warn">Your session ended. Sign in to continue.</Notice>}
      {error && <Notice tone="bad"><span role="alert">{error}</span></Notice>}
      <form onSubmit={onSubmit} className="space-y-4">
        <Field label="Email"><Input type="email" autoComplete="username" required autoFocus value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} /></Field>
        <Field label="Password"><Input type="password" autoComplete="current-password" required value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} /></Field>
        <Button type="submit" busy={busy} className="w-full">Sign in</Button>
      </form>
      <p className="mt-6 text-muted">Are you a vendor? <Link className="link" to="/register">Register your company</Link></p>
    </Split>
  );
}

const PW_HINT = "At least 12 characters, with three of: lowercase, uppercase, numbers, symbols.";

export function Register() {
  const { start } = useAuth();
  const [f, setF] = useState({ company_name: "", industry: "", full_name: "", email: "", password: "" });
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });
  const { busy, error, onSubmit } = useSubmit(async () => start((await api.post<Session>("/auth/register", f)).data));
  return (
    <Split>
      <h1 className="text-2xl">Register your company</h1>
      <p className="mt-1 mb-6 text-muted">For vendors. Your customer approves the registration before sending a questionnaire.</p>
      {error && <Notice tone="bad"><span role="alert">{error}</span></Notice>}
      <form onSubmit={onSubmit} className="space-y-4">
        <Field label="Company name"><Input required minLength={2} autoComplete="organization" value={f.company_name} onChange={set("company_name")} /></Field>
        <Field label="Industry"><Input required minLength={2} value={f.industry} onChange={set("industry")} /></Field>
        <Field label="Your full name"><Input required minLength={2} autoComplete="name" value={f.full_name} onChange={set("full_name")} /></Field>
        <Field label="Work email"><Input required type="email" autoComplete="username" value={f.email} onChange={set("email")} /></Field>
        <Field label="Password" hint={PW_HINT}><Input required type="password" minLength={12} autoComplete="new-password" value={f.password} onChange={set("password")} /></Field>
        <Button type="submit" busy={busy} className="w-full">Register company</Button>
      </form>
      <p className="mt-6 text-muted">Already registered? <Link className="link" to="/login">Sign in</Link></p>
    </Split>
  );
}

export function PasswordForm({ onDone }: { onDone?: () => void }) {
  const { start } = useAuth();
  const [f, setF] = useState({ current: "", next: "", again: "" });
  const { busy, error, setError, onSubmit } = useSubmit(async () => {
    if (f.next !== f.again) { setError("The new passwords do not match"); return; }
    const r = await api.post<Session>("/auth/change-password", { current_password: f.current, new_password: f.next });
    setF({ current: "", next: "", again: "" });
    start(r.data);
    onDone?.();
  });
  return (
    <form onSubmit={onSubmit} className="max-w-sm space-y-4">
      {error && <Notice tone="bad"><span role="alert">{error}</span></Notice>}
      <Field label="Current password"><Input required type="password" autoComplete="current-password" value={f.current} onChange={(e) => setF({ ...f, current: e.target.value })} /></Field>
      <Field label="New password" hint={PW_HINT}><Input required type="password" minLength={12} autoComplete="new-password" value={f.next} onChange={(e) => setF({ ...f, next: e.target.value })} /></Field>
      <Field label="Repeat new password"><Input required type="password" autoComplete="new-password" value={f.again} onChange={(e) => setF({ ...f, again: e.target.value })} /></Field>
      <Button type="submit" busy={busy}>Change password</Button>
    </form>
  );
}

export function ForcePassword() {
  const { signOut } = useAuth();
  return (
    <Split>
      <h1 className="text-2xl">Set a new password</h1>
      <p className="mt-1 mb-6 text-muted">You signed in with a temporary password. Choose your own to continue.</p>
      <PasswordForm />
      <button type="button" className="link mt-6" onClick={() => void signOut()}>Sign out</button>
    </Split>
  );
}
