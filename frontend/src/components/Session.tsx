"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";

import { api, isLeader, resetCsrf, type User } from "@/lib/api";
import { LANGS, useI18n, type Key } from "@/lib/i18n";
import { wipeOffline } from "@/lib/offline";

const IDLE_MS = 15 * 60_000;
const WARN_MS = 14 * 60_000;

const SessionCtx = createContext<{ user: User | null; reload: () => Promise<void>; logout: () => Promise<void> }>({
  user: null, reload: async () => {}, logout: async () => {},
});
export const useSession = () => useContext(SessionCtx);

export function SessionProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [warn, setWarn] = useState(false);
  const last = useRef(Date.now());
  const path = usePathname();
  const router = useRouter();
  const { t, setLang } = useI18n();
  const isPublic = path.startsWith("/login");

  const reload = useCallback(async () => {
    try {
      const me = await api<User>("/api/auth/me/");
      setUser(me);
      if (!localStorage.getItem("jca.lang")) setLang(me.language);
    } catch {
      setUser(null);
    } finally {
      setLoaded(true);
    }
  }, [setLang]);

  const logout = useCallback(async () => {
    try { await api("/api/auth/logout/", { method: "POST" }); } catch { /* ignore */ }
    resetCsrf();
    await wipeOffline().catch(() => {});
    setUser(null);
    router.replace("/login");
  }, [router]);

  useEffect(() => { if (!isPublic) reload(); else setLoaded(true); }, [isPublic, reload]);
  useEffect(() => {
    if (loaded && !user && !isPublic) router.replace("/login");
  }, [loaded, user, isPublic, router]);

  // Client-side idle timer mirrors the server's 15-minute inactivity timeout.
  useEffect(() => {
    if (!user) return;
    const bump = () => { last.current = Date.now(); setWarn(false); };
    const events = ["mousedown", "keydown", "touchstart", "scroll"];
    events.forEach((e) => window.addEventListener(e, bump, { passive: true }));
    const id = setInterval(() => {
      const idle = Date.now() - last.current;
      if (idle >= IDLE_MS) {
        sessionStorage.setItem("jca.expired", "1");
        logout();
      } else setWarn(idle >= WARN_MS);
    }, 5_000);
    return () => { events.forEach((e) => window.removeEventListener(e, bump)); clearInterval(id); };
  }, [user, logout]);

  if (!loaded) return <div className="p-10 text-slate-500">{t("loading")}</div>;
  return (
    <SessionCtx.Provider value={{ user, reload, logout }}>
      {user && !isPublic && <Nav />}
      {warn && (
        <div role="alertdialog" className="fixed bottom-4 right-4 z-50 rounded-lg border border-amber-300 bg-amber-50 p-4 shadow-lg">
          <p className="mb-2 text-sm">{t("idle_warning")}</p>
          <button className="btn-primary" onClick={() => { last.current = Date.now(); setWarn(false); reload(); }}>
            {t("stay")}
          </button>
        </div>
      )}
      <main className="mx-auto max-w-7xl px-4 py-6">{children}</main>
    </SessionCtx.Provider>
  );
}

function Nav() {
  const { user, logout } = useSession();
  const { t, lang, setLang } = useI18n();
  const path = usePathname();
  if (!user) return null;
  const links: [string, Key][] = user.role === "officer"
    ? [["/submit", "nav_submit"], ["/receipts", "nav_receipts"]]
    : [["/dashboard", "nav_dashboard"], ["/daily", "nav_daily"], ["/reports", "nav_reports"],
      ["/corrections", "nav_corrections"], ["/targets", "nav_targets"]];
  if (user.role !== "officer") links.push(["/accounts", "nav_accounts"]);
  if (user.role === "admin" || user.role === "mayor") links.push(["/administration", "nav_admin"]);
  return (
    <header className="border-b border-slate-200 bg-white">
      <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-4 px-4 py-3">
        <Link href={isLeader(user) ? "/dashboard" : "/submit"} className="mr-4 flex items-center gap-2">
          <span className="grid h-9 w-9 place-items-center rounded-full border-2 border-brand-700 text-xs font-bold text-brand-700">JCA</span>
          <span className="leading-tight">
            <span className="block text-sm font-semibold text-brand-900">{t("office")}</span>
            <span className="block text-xs text-slate-500">DPRS</span>
          </span>
        </Link>
        <nav className="flex flex-1 flex-wrap gap-1">
          {links.map(([href, key]) => (
            <Link key={href} href={href}
              className={`rounded-md px-3 py-2 text-sm ${path.startsWith(href) ? "bg-brand-50 font-semibold text-brand-700" : "text-slate-600 hover:bg-slate-100"}`}>
              {t(key)}
            </Link>
          ))}
        </nav>
        <select aria-label="Language" className="input w-auto py-1" value={lang}
          onChange={(e) => { setLang(e.target.value as any); api("/api/auth/me/", { method: "PATCH", body: { language: e.target.value } }).catch(() => {}); }}>
          {LANGS.map((l) => <option key={l.code} value={l.code}>{l.label}</option>)}
        </select>
        <span className="text-sm text-slate-600">
          {user.full_name}{user.district ? ` · ${user.district.code}` : ""}
        </span>
        <button className="btn-secondary" onClick={logout}>{t("logout")}</button>
      </div>
    </header>
  );
}

export function RequireRole({ roles, children }: { roles: User["role"][]; children: React.ReactNode }) {
  const { user } = useSession();
  const { t } = useI18n();
  if (!user) return null;
  if (!roles.includes(user.role)) return <p className="rounded-md bg-red-50 p-4 text-red-800">{t("forbidden")}</p>;
  return <>{children}</>;
}
