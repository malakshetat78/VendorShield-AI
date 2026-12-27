import { Building2, ClipboardList, Columns3, FileText, FolderLock, LayoutDashboard, LogOut, Menu, ScrollText, Settings, Users, X, type LucideIcon } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router-dom";
import { useAuth, useUser } from "../lib/auth";
import { label } from "../lib/format";
import type { Role } from "../lib/types";

const NAV: { to: string; text: string; icon: LucideIcon; roles: Role[] }[] = [
  { to: "/", text: "Dashboard", icon: LayoutDashboard, roles: ["admin", "analyst", "vendor"] },
  { to: "/vendors", text: "Vendors", icon: Building2, roles: ["admin", "analyst"] },
  { to: "/assessments", text: "Assessments", icon: ClipboardList, roles: ["admin", "analyst"] },
  { to: "/questionnaires", text: "Questionnaires", icon: ClipboardList, roles: ["vendor"] },
  { to: "/documents", text: "Documents", icon: FolderLock, roles: ["admin", "analyst", "vendor"] },
  { to: "/reports", text: "Reports", icon: FileText, roles: ["admin", "analyst", "vendor"] },
  { to: "/comparison", text: "Comparison", icon: Columns3, roles: ["admin", "analyst"] },
  { to: "/users", text: "Users", icon: Users, roles: ["admin"] },
  { to: "/audit-logs", text: "Audit logs", icon: ScrollText, roles: ["admin"] },
  { to: "/settings", text: "Settings", icon: Settings, roles: ["admin", "analyst", "vendor"] },
];

export function Logo() {
  return (
    <span className="flex items-center gap-2.5 text-[1.1rem] font-bold tracking-tight text-white">
      <svg viewBox="0 0 32 32" width="28" height="28" aria-hidden><path d="M16 2 28 6v9c0 8-5 13-12 15C9 28 4 23 4 15V6z" fill="#1d5fd1" /><path d="M9 19h14" stroke="#a9c8fb" strokeWidth="3" /><path d="M9 13h8" stroke="#fff" strokeWidth="3" /></svg>
      VendorShield AI
    </span>
  );
}

export default function Layout() {
  const user = useUser();
  const { signOut } = useAuth();
  const [open, setOpen] = useState(false);
  const loc = useLocation();
  useEffect(() => { setOpen(false); window.scrollTo(0, 0); }, [loc.pathname]);

  return (
    <div className="lg:grid lg:min-h-dvh lg:grid-cols-[15.5rem_minmax(0,1fr)]">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded focus:bg-white focus:px-3 focus:py-2">Skip to content</a>
      <div className="sticky top-0 z-30 flex items-center justify-between bg-navy px-4 py-3 lg:hidden">
        <Link to="/"><Logo /></Link>
        <button type="button" onClick={() => setOpen(true)} aria-label="Open menu" aria-expanded={open} className="rounded p-2 text-white"><Menu size={22} /></button>
      </div>
      {open && <div className="fixed inset-0 z-40 bg-navy/50 lg:hidden" onClick={() => setOpen(false)} />}
      <aside className={`fixed inset-y-0 left-0 z-50 flex w-64 flex-col overflow-y-auto bg-navy text-[#c9d6e8] transition-transform lg:sticky lg:top-0 lg:z-0 lg:h-dvh lg:w-auto lg:translate-x-0 ${open ? "translate-x-0" : "-translate-x-full max-lg:invisible"}`}>
        <div className="flex items-center justify-between px-5 pt-5 pb-6">
          <Link to="/"><Logo /></Link>
          <button type="button" onClick={() => setOpen(false)} aria-label="Close menu" className="p-1 text-white lg:hidden"><X size={20} /></button>
        </div>
        <nav aria-label="Main" className="flex-1 px-3">
          {NAV.filter((n) => user.is(...n.roles)).map(({ to, text, icon: Icon }) => (
            <NavLink key={to} to={to} end={to === "/"} className={({ isActive }) =>
              `mb-0.5 flex items-center gap-3 rounded-[5px] px-3 py-2 font-medium transition-colors ${isActive ? "bg-navy-2 text-white" : "hover:bg-white/5 hover:text-white"}`}>
              <Icon size={18} aria-hidden />{text}
            </NavLink>
          ))}
        </nav>
        <div className="border-t border-white/10 p-4">
          <p className="truncate font-semibold text-white">{user.full_name}</p>
          <p className="truncate text-sm">{user.vendor_name ?? label(user.role)}</p>
          <button type="button" onClick={() => void signOut()} className="mt-3 flex items-center gap-2 text-sm font-medium hover:text-white"><LogOut size={16} />Sign out</button>
        </div>
      </aside>
      <main id="main" className="mx-auto w-full max-w-[88rem] min-w-0 px-4 py-6 sm:px-8 sm:py-8"><Outlet /></main>
    </div>
  );
}
