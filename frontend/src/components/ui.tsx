import { AlertCircle, CheckCircle2, LoaderCircle, X, type LucideIcon } from "lucide-react";
import {
  createContext, useCallback, useContext, useEffect, useId, useRef, useState,
  type ButtonHTMLAttributes, type InputHTMLAttributes, type ReactElement, type ReactNode, type SelectHTMLAttributes, type TextareaHTMLAttributes,
} from "react";
import { cloneElement } from "react";
import { errorText } from "../lib/api";

type Variant = "primary" | "secondary" | "quiet" | "danger";
const VARIANT: Record<Variant, string> = {
  primary: "bg-blue text-white hover:bg-blue-dark border border-transparent",
  secondary: "bg-white text-ink border border-[#b9c5d4] hover:border-[#8a9bb1] hover:bg-[#f8fafc]",
  quiet: "text-blue-dark hover:bg-blue-wash border border-transparent",
  danger: "bg-high text-white hover:bg-[#991d25] border border-transparent",
};
export const buttonClass = (v: Variant = "primary", small = false) =>
  `inline-flex items-center justify-center gap-2 rounded-[5px] font-semibold transition-colors disabled:opacity-50 whitespace-nowrap ${
    small ? "min-h-8 px-3 text-sm" : "min-h-10 px-4"} ${VARIANT[v]}`;

export function Button({ variant = "primary", small, busy, icon: Icon, children, className = "", ...p }:
  ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; small?: boolean; busy?: boolean; icon?: LucideIcon }) {
  return (
    <button type="button" {...p} disabled={p.disabled || busy} aria-busy={busy} className={`${buttonClass(variant, small)} ${className}`}>
      {busy ? <LoaderCircle size={16} className="animate-spin" /> : Icon && <Icon size={16} aria-hidden />}
      {children}
    </button>
  );
}

export function Field({ label, hint, error, children, className = "" }: { label: string; hint?: ReactNode; error?: string; children: ReactElement<Record<string, unknown>>; className?: string }) {
  const id = useId();
  return (
    <div className={className}>
      <label htmlFor={id} className="mb-1 block font-semibold text-sm">{label}</label>
      {cloneElement(children, { id, "aria-invalid": error ? true : undefined, "aria-describedby": hint || error ? `${id}-h` : undefined })}
      {(error || hint) && <p id={`${id}-h`} className={`mt-1 text-sm ${error ? "text-high" : "text-muted"}`}>{error ?? hint}</p>}
    </div>
  );
}
export const Input = (p: InputHTMLAttributes<HTMLInputElement>) => <input {...p} className={`control ${p.className ?? ""}`} />;
export const Textarea = (p: TextareaHTMLAttributes<HTMLTextAreaElement>) => <textarea rows={3} {...p} className={`control ${p.className ?? ""}`} />;
export const Select = (p: SelectHTMLAttributes<HTMLSelectElement>) => <select {...p} className={`control ${p.className ?? ""}`} />;

export function PageHeader({ title, sub, actions }: { title: ReactNode; sub?: ReactNode; actions?: ReactNode }) {
  return (
    <header className="mb-6 flex flex-wrap items-start justify-between gap-x-6 gap-y-3">
      <div className="min-w-0">
        <h1 className="text-[1.65rem] leading-tight">{title}</h1>
        {sub && <div className="mt-1 max-w-[70ch] text-muted">{sub}</div>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </header>
  );
}

export function Panel({ title, sub, action, children, className = "", flush }: { title?: ReactNode; sub?: ReactNode; action?: ReactNode; children: ReactNode; className?: string; flush?: boolean }) {
  return (
    <section className={`panel min-w-0 ${className}`}>
      {title && (
        <div className="flex flex-wrap items-start justify-between gap-3 px-5 pt-4 pb-3">
          <div><h2 className="text-[1.05rem]">{title}</h2>{sub && <p className="text-sm text-muted">{sub}</p>}</div>
          {action}
        </div>
      )}
      <div className={flush ? "" : title ? "px-5 pb-5" : "p-5"}>{children}</div>
    </section>
  );
}

export function Loading({ text = "Loading" }: { text?: string }) {
  return <div role="status" className="flex items-center justify-center gap-3 py-20 text-muted"><LoaderCircle className="animate-spin" size={20} />{text}</div>;
}
export function LoadError({ message, retry }: { message: string; retry?: () => void }) {
  return (
    <div role="alert" className="panel flex flex-col items-start gap-3 p-6">
      <p className="flex items-center gap-2 font-semibold"><AlertCircle size={18} className="text-high" />{message}</p>
      {retry && <Button variant="secondary" onClick={retry}>Try again</Button>}
    </div>
  );
}
export function Empty({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="px-6 py-12 text-center">
      <p className="font-semibold">{title}</p>
      {children && <p className="mx-auto mt-1 max-w-[52ch] text-muted">{children}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function Notice({ tone = "info", icon: Icon = AlertCircle, title, children, action }: { tone?: "info" | "warn" | "bad" | "good"; icon?: LucideIcon; title?: string; children?: ReactNode; action?: ReactNode }) {
  const c = { info: "bg-blue-wash text-blue-dark", warn: "bg-medium-wash text-medium", bad: "bg-high-wash text-high", good: "bg-low-wash text-low" }[tone];
  return (
    <div className={`mb-5 flex flex-wrap items-start gap-3 rounded-lg px-4 py-3 ${c}`}>
      <Icon size={18} className="mt-0.5 shrink-0" aria-hidden />
      <div className="min-w-0 flex-1 basis-60 text-ink">{title && <p className="font-semibold">{title}</p>}{children}</div>
      {action}
    </div>
  );
}

export function Dialog({ open, onClose, title, children, wide }: { open: boolean; onClose: () => void; title: string; children: ReactNode; wide?: boolean }) {
  const ref = useRef<HTMLDialogElement>(null);
  const id = useId();
  useEffect(() => {
    const d = ref.current;
    if (open && !d?.open) d?.showModal();
    if (!open && d?.open) d.close();
  }, [open]);
  return (
    <dialog ref={ref} aria-labelledby={id} onCancel={(e) => { e.preventDefault(); onClose(); }}
      className={`m-auto max-h-[92dvh] w-[calc(100%-2rem)] overflow-auto rounded-lg bg-white p-0 shadow-2xl ${wide ? "max-w-5xl" : "max-w-xl"}`}>
      {open && (
        <>
          <div className="sticky top-0 z-10 flex items-center justify-between gap-4 border-b border-line bg-white px-5 py-3">
            <h2 id={id} className="min-w-0 truncate text-lg">{title}</h2>
            <button type="button" onClick={onClose} aria-label="Close" className="rounded p-1.5 text-muted hover:bg-page"><X size={18} /></button>
          </div>
          <div className="p-5">{children}</div>
        </>
      )}
    </dialog>
  );
}

export function Confirm({ open, title, children, action, danger, onConfirm, onClose }: { open: boolean; title: string; children: ReactNode; action: string; danger?: boolean; onConfirm: () => Promise<unknown>; onClose: () => void }) {
  const [busy, setBusy] = useState(false);
  return (
    <Dialog open={open} onClose={onClose} title={title}>
      <div className="text-muted">{children}</div>
      <div className="mt-6 flex justify-end gap-2">
        <Button variant="secondary" onClick={onClose}>Cancel</Button>
        <Button variant={danger ? "danger" : "primary"} busy={busy} onClick={async () => { setBusy(true); try { await onConfirm(); } finally { setBusy(false); } }}>{action}</Button>
      </div>
    </Dialog>
  );
}

export function Tabs<T extends string>({ tabs, value, onChange }: { tabs: { id: T; label: ReactNode }[]; value: T; onChange: (t: T) => void }) {
  return (
    <div role="tablist" className="mb-5 flex gap-6 overflow-x-auto overflow-y-hidden border-b border-line">
      {tabs.map((t) => (
        <button key={t.id} type="button" role="tab" aria-selected={value === t.id} onClick={() => onChange(t.id)}
          className={`whitespace-nowrap border-b-2 px-0.5 pt-1 pb-2.5 font-semibold transition-colors ${value === t.id ? "border-blue text-ink" : "border-transparent text-muted hover:text-ink"}`}>
          {t.label}
        </button>
      ))}
    </div>
  );
}

export function Pager({ page, pageSize, total, onPage }: { page: number; pageSize: number; total: number; onPage: (p: number) => void }) {
  const last = Math.max(1, Math.ceil(total / pageSize));
  if (!total) return null;
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line px-4 py-3 text-sm text-muted">
      <span className="num">{(page - 1) * pageSize + 1} to {Math.min(page * pageSize, total)} of {total}</span>
      {last > 1 && <span className="flex gap-2">
        <Button small variant="secondary" disabled={page <= 1} onClick={() => onPage(page - 1)}>Previous</Button>
        <Button small variant="secondary" disabled={page >= last} onClick={() => onPage(page + 1)}>Next</Button>
      </span>}
    </div>
  );
}

interface Toast { id: number; text: string; bad?: boolean }
const ToastCtx = createContext<{ ok: (t: string) => void; fail: (e: unknown) => void }>({ ok: () => {}, fail: () => {} });
export const useToast = () => useContext(ToastCtx);
export function ToastProvider({ children }: { children: ReactNode }) {
  const [list, setList] = useState<Toast[]>([]);
  const next = useRef(0);
  const box = useRef<HTMLDivElement>(null);
  const push = useCallback((text: string, bad?: boolean) => {
    const id = ++next.current;
    setList((l) => [...l.slice(-2), { id, text, bad }]);
    setTimeout(() => setList((l) => l.filter((t) => t.id !== id)), bad ? 9000 : 4500);
  }, []);
  // A popover sits in the top layer, so messages stay visible above an open dialog
  useEffect(() => {
    const b = box.current;
    if (!b?.showPopover) return;
    if (b.matches(":popover-open")) b.hidePopover();
    if (list.length) b.showPopover();
  }, [list]);
  const [value] = useState(() => ({ ok: (t: string) => push(t), fail: (e: unknown) => push(typeof e === "string" ? e : errorText(e), true) }));
  return (
    <ToastCtx.Provider value={value}>
      {children}
      <div ref={box} popover="manual" aria-live="polite" className="fixed inset-auto right-4 bottom-4 m-0 w-[min(24rem,calc(100vw-2rem))] overflow-visible bg-transparent p-0">
        {list.map((t) => (
          <div key={t.id} role={t.bad ? "alert" : undefined} className="mt-2 flex items-start gap-3 rounded-lg bg-navy px-4 py-3 text-white shadow-xl">
            {t.bad ? <AlertCircle size={18} className="mt-0.5 shrink-0 text-[#ff9aa0]" /> : <CheckCircle2 size={18} className="mt-0.5 shrink-0 text-[#6fd3a3]" />}
            <span className="min-w-0 flex-1">{t.text}</span>
            <button type="button" aria-label="Dismiss" onClick={() => setList((l) => l.filter((x) => x.id !== t.id))}><X size={16} /></button>
          </div>
        ))}
      </div>
    </ToastCtx.Provider>
  );
}
