"use client";
import { useCallback, useEffect, useState } from "react";

import { RequireRole, useSession } from "@/components/Session";
import { api, ApiError } from "@/lib/api";
import { useI18n } from "@/lib/i18n";

export default function AdministrationPage() {
  return <RequireRole roles={["admin", "mayor"]}><Administration /></RequireRole>;
}

function Administration() {
  const { t } = useI18n();
  const { user } = useSession();
  const [audit, setAudit] = useState<any[]>([]);
  const [chain, setChain] = useState<{ ok: boolean; first_bad_id: number | null } | null>(null);
  const [storage, setStorage] = useState<any>(null);
  const [dels, setDels] = useState<any[]>([]);
  const [filter, setFilter] = useState("");
  const [err, setErr] = useState("");

  const load = useCallback(() => {
    api(`/api/audit/?limit=200${filter ? `&action=${encodeURIComponent(filter)}` : ""}`).then(setAudit).catch(() => {});
    api("/api/deletions/").then(setDels).catch(() => {});
    if (user?.role === "admin") api("/api/ops/storage/").then(setStorage).catch(() => {});
  }, [filter, user]);
  useEffect(load, [load]);

  async function decide(id: number, approve: boolean) {
    try { await api(`/api/deletions/${id}/decide/`, { body: { approve } }); load(); }
    catch (x) { setErr(x instanceof ApiError ? x.body?.detail : t("error")); }
  }

  return (
    <div className="space-y-6">
      <h1>{t("nav_admin")}</h1>
      {err && <p className="rounded bg-red-50 p-3 text-sm text-red-800">{err}</p>}
      {user?.role === "admin" && (
        <div className="card flex flex-wrap items-center justify-between gap-3">
          <p className="text-sm">{t("config")}</p>
          <a className="btn-primary" href="/admin/">Django admin ↗</a>
        </div>
      )}

      {storage && (
        <section className="card">
          <h2 className="mb-3">{t("storage")}</h2>
          <div className="grid gap-4 md:grid-cols-3">
            {storage.disks.map((d: any) => (
              <div key={d.path}>
                <p className="text-sm">{d.path}: <b className={d.percent >= 85 ? "text-red-700" : d.percent >= 70 ? "text-amber-700" : ""}>{d.percent}%</b></p>
                <div className="h-2 rounded bg-slate-100"><div className="h-2 rounded" style={{ width: `${d.percent}%`,
                  background: d.percent >= 85 ? "#c62828" : d.percent >= 70 ? "#f2a600" : "#257de0" }} /></div>
              </div>
            ))}
          </div>
          <table className="tbl mt-4">
            <thead><tr><th>{t("district")}</th><th className="num">MB</th><th className="num">%</th></tr></thead>
            <tbody>{storage.attachment_quotas.map((q: any) => (
              <tr key={q.district}><td>{q.district}</td><td className="num">{(q.used_bytes / 1048576).toFixed(1)} / {(q.quota_bytes / 1048576).toFixed(0)}</td>
                <td className={`num ${q.percent >= 80 ? "font-bold text-red-700" : ""}`}>{q.percent}</td></tr>
            ))}</tbody>
          </table>
        </section>
      )}

      {user?.role === "mayor" && <Delegation onError={setErr} />}

      <section className="card overflow-x-auto">
        <h2 className="mb-3">{t("deletions")}</h2>
        <table className="tbl">
          <thead><tr><th>#</th><th>Object</th><th>{t("reason")}</th><th>{t("status")}</th><th /></tr></thead>
          <tbody>
            {dels.length === 0 && <tr><td colSpan={5} className="text-slate-500">{t("none")}</td></tr>}
            {dels.map((d) => (
              <tr key={d.id}><td>{d.id}</td><td>{d.object_type}:{d.object_id}</td><td>{d.reason}</td><td>{d.status} ({d.requested_by})</td>
                <td>{user?.role === "mayor" && d.status === "PENDING" && (<span className="space-x-1">
                  <button className="btn-danger" onClick={() => decide(d.id, true)}>{t("approve")}</button>
                  <button className="btn-secondary" onClick={() => decide(d.id, false)}>{t("reject")}</button></span>)}</td></tr>
            ))}
          </tbody>
        </table>
      </section>

      <section className="card overflow-x-auto">
        <div className="mb-3 flex flex-wrap items-center gap-3">
          <h2 className="mr-auto">{t("audit_log")}</h2>
          <input className="input w-56" placeholder="ACTION" value={filter} onChange={(e) => setFilter(e.target.value.toUpperCase())} />
          <button className="btn-secondary" onClick={() => api("/api/audit/verify/").then(setChain)}>Verify hash chain</button>
          {chain && (chain.ok ? <span className="badge bg-green-100 text-green-900">✔ chain intact</span>
            : <span className="badge bg-red-100 text-red-900">✖ broken at #{chain.first_bad_id}</span>)}
        </div>
        <table className="tbl text-xs">
          <thead><tr><th>#</th><th>Time</th><th>User</th><th>Action</th><th>Outcome</th><th>Object</th><th>IP</th></tr></thead>
          <tbody>{audit.map((a) => (
            <tr key={a.id} className={a.outcome !== "SUCCESS" ? "bg-red-50" : ""}>
              <td>{a.id}</td><td className="whitespace-nowrap">{new Date(a.at).toLocaleString("en-GB", { timeZone: "Africa/Addis_Ababa" })}</td>
              <td>{a.user || "—"} <span className="text-slate-400">{a.role}</span></td><td>{a.action}</td><td>{a.outcome}</td>
              <td>{a.object}</td><td>{a.ip}</td>
            </tr>
          ))}</tbody>
        </table>
      </section>
    </div>
  );
}

function Delegation({ onError }: { onError: (s: string) => void }) {
  const { t } = useI18n();
  const [deputies, setDeputies] = useState<{ id: number; name: string; delegated_until: string | null; active: boolean }[]>([]);
  const [until, setUntil] = useState("");
  const load = useCallback(() => { api("/api/delegations/").then(setDeputies).catch(() => {}); }, []);
  useEffect(load, [load]);

  async function set(id: number, value: string | null) {
    try { await api("/api/delegations/", { body: { deputy_id: id, until: value } }); load(); }
    catch (x) { onError(x instanceof ApiError ? x.body?.detail : t("error")); }
  }

  return (
    <section className="card">
      <h2 className="mb-3">{t("delegation")}</h2>
      {deputies.map((d) => (
        <div key={d.id} className="flex flex-wrap items-center gap-3 py-1 text-sm">
          <b>{d.name}</b>
          {d.active
            ? <span className="badge bg-green-100 text-green-900">✔ {new Date(d.delegated_until!).toLocaleString("en-GB", { timeZone: "Africa/Addis_Ababa" })}</span>
            : <span className="badge bg-slate-100 text-slate-700">—</span>}
          <input type="datetime-local" className="input w-56" value={until} onChange={(e) => setUntil(e.target.value)} />
          <button className="btn-primary" disabled={!until} onClick={() => set(d.id, `${until}:00+03:00`)}>{t("delegate")}</button>
          {d.active && <button className="btn-secondary" onClick={() => set(d.id, null)}>{t("revoke")}</button>}
        </div>
      ))}
    </section>
  );
}
