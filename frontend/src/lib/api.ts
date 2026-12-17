/**
 * Same-origin API client. Authentication is the HttpOnly, Secure, SameSite=Strict
 * session cookie set by Django – no token is ever stored in JavaScript. State-changing
 * requests carry the CSRF token fetched from /api/auth/csrf/ (kept in memory only).
 */
let csrfToken: string | null = null;

export class ApiError extends Error {
  constructor(public status: number, public body: any) {
    super(body?.detail || `HTTP ${status}`);
  }
}

async function ensureCsrf(): Promise<string> {
  if (csrfToken) return csrfToken;
  try {
    const r = await fetch("/api/auth/csrf/", { credentials: "same-origin" });
    csrfToken = (await r.json()).csrfToken;
  } catch {
    throw new ApiError(0, { code: "server_unreachable" });
  }
  if (!csrfToken) throw new ApiError(0, { code: "server_unreachable" });
  return csrfToken;
}

export function setCsrf(token: string | undefined) {
  if (token) csrfToken = token;
}

/** Forget the CSRF token (after logout the server starts a new session with a new token). */
export function resetCsrf() {
  csrfToken = null;
}

function onSessionExpired() {
  if (typeof window !== "undefined" && !location.pathname.startsWith("/login")) {
    sessionStorage.setItem("jca.expired", "1");
    location.href = "/login";
  }
}

export async function api<T = any>(path: string, opts: { method?: string; body?: any; form?: FormData } = {},
                                   retried = false): Promise<T> {
  const method = opts.method || (opts.body || opts.form ? "POST" : "GET");
  const headers: Record<string, string> = { Accept: "application/json" };
  if (method !== "GET") headers["X-CSRFToken"] = await ensureCsrf();
  let body: BodyInit | undefined;
  if (opts.form) body = opts.form;
  else if (opts.body !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(opts.body);
  }
  let r: Response;
  try {
    r = await fetch(path, { method, headers, body, credentials: "same-origin", cache: "no-store" });
  } catch {
    throw new ApiError(0, { code: "server_unreachable" });
  }
  const data = r.headers.get("content-type")?.includes("application/json") ? await r.json() : null;
  // No JSON from the API at all (404/5xx page): the backend is not connected or is down.
  if (!data && (r.status === 404 || r.status >= 500)) throw new ApiError(r.status, { code: "server_unreachable" });
  if (r.status === 401 && data?.code === "session_expired") onSessionExpired();
  // The CSRF token belongs to the session: after a logout, login or session change it is
  // replaced on the server. Fetch a fresh one and repeat the request once.
  if (r.status === 403 && method !== "GET" && String(data?.detail || "").includes("CSRF")) {
    csrfToken = null;
    if (!retried) return api<T>(path, opts, true);
  }
  if (!r.ok) throw new ApiError(r.status, data);
  return data as T;
}

/** Download through a short-lived signed link (10 minutes, bound to the current user). */
export async function downloadSigned(url: string) {
  const r = await fetch(url, { credentials: "same-origin" });
  if (!r.ok) throw new ApiError(r.status, await r.json().catch(() => null));
  const blob = await r.blob();
  const name = /filename="([^"]+)"/.exec(r.headers.get("content-disposition") || "")?.[1] || "download";
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 10_000);
}

export type User = {
  id: number; username: string; full_name: string; role: "mayor" | "deputy_mayor" | "admin" | "officer";
  language: "so" | "am" | "en"; can_approve: boolean;
  district: { id: number; number: number; code: string; name: Record<string, string> } | null;
};

export const isLeader = (u?: User | null) => !!u && ["mayor", "deputy_mayor", "admin"].includes(u.role);
