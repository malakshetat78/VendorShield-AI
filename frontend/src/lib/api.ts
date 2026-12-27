import axios, { AxiosError } from "axios";
import { useCallback, useEffect, useRef, useState } from "react";

/** The JWT lives in an HttpOnly cookie that scripts cannot read. Only the CSRF token is held here, in memory. */
export const api = axios.create({ baseURL: "/api/v1", withCredentials: true });

let csrf = "";
let onExpired: () => void = () => {};
export const setCsrf = (t: string) => { csrf = t; };
export const setExpiredHandler = (fn: () => void) => { onExpired = fn; };

api.interceptors.request.use((c) => {
  if (csrf) c.headers.set("X-CSRF-Token", csrf);
  return c;
});
api.interceptors.response.use(undefined, (e: AxiosError) => {
  if (e.response?.status === 401 && !e.config?.url?.startsWith("/auth/")) onExpired();
  return Promise.reject(e);
});

interface ApiError { code: string; message: string; details?: unknown }

export function readError(e: unknown): ApiError {
  if (axios.isAxiosError(e)) {
    const err = (e.response?.data as { error?: ApiError } | undefined)?.error;
    if (err) return err;
    if (!e.response || e.response.status >= 500) return { code: "offline", message: "The server cannot be reached. Check that the backend is running, then try again." };
  }
  return { code: "unknown", message: "Something went wrong. Try again." };
}

/** One message to show, with field problems spelled out. */
export function errorText(e: unknown): string {
  const { message, details } = readError(e);
  if (Array.isArray(details) && details[0]?.message) {
    return details.map((d: { field: string; message: string }) => (d.field ? `${d.field.replace(/_/g, " ")}: ${d.message}` : d.message)).join(". ");
  }
  return message;
}

export function useApi<T>(url: string | null, params?: Record<string, unknown>) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(!!url);
  const seq = useRef(0);
  const key = JSON.stringify(params ?? {});
  const reload = useCallback(async () => {
    if (!url) return;
    const mine = ++seq.current;
    setLoading(true);
    try {
      const clean = Object.fromEntries(Object.entries(JSON.parse(key)).filter(([, v]) => v !== "" && v != null));
      const r = await api.get<T>(url, { params: clean });
      if (mine === seq.current) { setData(r.data); setError(null); }
    } catch (e) {
      if (mine === seq.current) setError(errorText(e));
    } finally {
      if (mine === seq.current) setLoading(false);
    }
  }, [url, key]);
  useEffect(() => {
    void reload();
    return () => { seq.current++; };
  }, [reload]);
  return { data, setData, error, loading, reload };
}

export async function fetchBlob(url: string): Promise<{ blob: Blob; name: string }> {
  try {
    const r = await api.get<Blob>(url, { responseType: "blob" });
    const cd = String(r.headers["content-disposition"] ?? "");
    const utf = /filename\*=UTF-8''([^;]+)/.exec(cd)?.[1];
    return { blob: r.data, name: utf ? decodeURIComponent(utf) : "document.pdf" };
  } catch (e) {
    // Errors also arrive as a blob here, so turn them back into JSON
    if (axios.isAxiosError(e) && e.response?.data instanceof Blob) {
      try { e.response.data = JSON.parse(await e.response.data.text()); } catch { /* keep the generic message */ }
    }
    throw e;
  }
}

export async function downloadFile(url: string) {
  const { blob, name } = await fetchBlob(url);
  const href = URL.createObjectURL(blob);
  const a = Object.assign(document.createElement("a"), { href, download: name });
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(href), 10_000);
}
