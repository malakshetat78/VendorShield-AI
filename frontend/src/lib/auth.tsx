import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api, setCsrf, setExpiredHandler } from "./api";
import type { Role, Session, User } from "./types";

interface Auth {
  user: User | null; ready: boolean; expired: boolean;
  start: (s: Session) => void; setUser: (u: User) => void; signOut: () => Promise<void>;
}
const Ctx = createContext<Auth | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [ready, setReady] = useState(false);
  const [expired, setExpired] = useState(false);

  const start = useCallback((s: Session) => { setCsrf(s.csrf_token); setExpired(false); setUser(s.user); }, []);
  const signOut = useCallback(async () => {
    try { await api.post("/auth/logout"); } finally { setCsrf(""); setUser(null); }
  }, []);

  useEffect(() => {
    setExpiredHandler(() => { setCsrf(""); setUser((u) => { if (u) setExpired(true); return null; }); });
    api.get<Session>("/auth/me").then((r) => start(r.data)).catch(() => {}).finally(() => setReady(true));
  }, [start]);

  const value = useMemo(() => ({ user, ready, expired, start, setUser, signOut }), [user, ready, expired, start, signOut]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useAuth() {
  const v = useContext(Ctx);
  if (!v) throw new Error("AuthProvider is missing");
  return v;
}
/** For pages behind a guard, where a user always exists. */
export function useUser(): User & { is: (...r: Role[]) => boolean } {
  const { user } = useAuth();
  if (!user) throw new Error("not signed in");
  return { ...user, is: (...r) => r.includes(user.role) };
}
