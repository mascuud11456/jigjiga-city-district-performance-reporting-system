"use client";
import { useCallback, useEffect, useState } from "react";

import { RequireRole } from "@/components/Session";
import { api, ApiError } from "@/lib/api";
import { useI18n, type Key } from "@/lib/i18n";

type District = { id: number; number: number; name: Record<string, string> };
type Account = {
  id: number; username: string; first_name: string; last_name: string;
  role: "officer" | "mayor" | "deputy_mayor" | "admin"; is_active: boolean; locked: boolean;
  mfa_enrolled: boolean; last_login: string | null; district: District | null; can_manage: boolean;
};
type Panel = { kind: "password" | "edit"; user: Account } | null;

export default function AccountsPage() {
  return <RequireRole roles={["admin", "mayor", "deputy_mayor"]}><Accounts /></RequireRole>;
}

function Accounts() {
  const { t, lang } = useI18n();
  const [users, setUsers] = useState<Account[]>([]);
  const [districts, setDistricts] = useState<District[]>([]);
  const [roles, setRoles] = useState<string[]>([]);
  const [showClosed, setShowClosed] = useState(false);
  const [panel, setPanel] = useState<Panel>(null);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => {
    api("/api/accounts/").then((r) => {
      setUsers(r.users); setDistricts(r.districts); setRoles(r.creatable_roles);
    }).catch(() => setMsg({ ok: false, text: t("error") }));
  }, [t]);
  useEffect(load, [load]);

  const dName = (d: District | null) => (d ? d.name[lang] || d.name.so : "—");
  const fail = (x: unknown) => setMsg({ ok: false, text: x instanceof ApiError ? x.body?.detail || t("error") : t("error") });

  async function act(u: Account, body: Record<string, unknown>, done: Key = "acc_done") {
    setBusy(true); setMsg(null);
    try {
      await api(`/api/accounts/${u.id}/`, { body });
      setMsg({ ok: true, text: `${u.username}: ${t(done)}` });
      setPanel(null); load();
    } catch (x) { fail(x); } finally { setBusy(false); }
  }

  const visible = users.filter((u) => showClosed || u.is_active);

  return (
    <div className="space-y-6">
      <div>
        <h1>{t("nav_accounts")}</h1>
        <p className="mt-1 text-sm text-slate-600">{t("acc_intro")}</p>
      </div>
      {msg && <p role="alert" className={`rounded p-3 text-sm ${msg.ok ? "bg-green-50 text-green-800" : "bg-red-50 text-red-800"}`}>{msg.text}</p>}

      {panel?.kind === "password" && (
        <PasswordPanel user={panel.user} busy={busy} onCancel={() => setPanel(null)}
          onSave={(password) => act(panel.user, { action: "set_password", password })} />
      )}
      {panel?.kind === "edit" && (
        <EditPanel user={panel.user} districts={districts} busy={busy} dName={dName} onCancel={() => setPanel(null)}
          onSave={(body) => act(panel.user, { action: "update", ...body })} />
      )}

      <section className="card overflow-x-auto">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
          <h2>{t("nav_accounts")}</h2>
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={showClosed} onChange={(e) => setShowClosed(e.target.checked)} />
            {t("acc_show_closed")}
          </label>
        </div>
        <table className="tbl">
          <thead>
            <tr>
              <th>{t("username")}</th><th>{t("acc_role")}</th><th>{t("district")}</th><th>{t("acc_state")}</th>
              <th>{t("acc_qr")}</th><th>{t("acc_last_login")}</th><th>{t("acc_actions")}</th>
            </tr>
          </thead>
          <tbody>
            {visible.map((u) => (
              <tr key={u.id} className={u.is_active ? "" : "opacity-60"}>
                <td><b>{u.username}</b>{(u.first_name || u.last_name) && <div className="text-xs text-slate-500">{u.first_name} {u.last_name}</div>}</td>
                <td>{t(`role_${u.role}` as Key)}</td>
                <td>{dName(u.district)}</td>
                <td>
                  {!u.is_active ? <span className="text-red-700">{t("acc_inactive")}</span>
                    : u.locked ? <span className="text-amber-700">{t("acc_locked")}</span>
                    : <span className="text-green-700">{t("acc_active")}</span>}
                </td>
                <td>{u.mfa_enrolled ? t("acc_qr_yes") : <span className="text-amber-700">{t("acc_qr_no")}</span>}</td>
                <td className="whitespace-nowrap text-sm">{u.last_login ? new Date(u.last_login).toLocaleString() : t("acc_never")}</td>
                <td>
                  {u.can_manage && (
                    <div className="flex flex-wrap gap-1">
                      <button className="btn-secondary text-xs" disabled={busy}
                        onClick={() => window.confirm(t("acc_confirm_qr")) && act(u, { action: "reset_mfa" }, "acc_done_qr")}>{t("acc_reset_qr")}</button>
                      <button className="btn-secondary text-xs" disabled={busy}
                        onClick={() => { setMsg(null); setPanel({ kind: "password", user: u }); }}>{t("acc_new_password")}</button>
                      <button className="btn-secondary text-xs" disabled={busy}
                        onClick={() => { setMsg(null); setPanel({ kind: "edit", user: u }); }}>{t("acc_edit")}</button>
                      {u.locked && <button className="btn-secondary text-xs" disabled={busy}
                        onClick={() => act(u, { action: "unlock" })}>{t("acc_unlock")}</button>}
                      {u.is_active
                        ? <button className="btn-secondary text-xs text-red-700" disabled={busy}
                            onClick={() => window.confirm(t("acc_confirm_close")) && act(u, { action: "deactivate" })}>{t("acc_close")}</button>
                        : <button className="btn-secondary text-xs" disabled={busy}
                            onClick={() => act(u, { action: "activate" })}>{t("acc_open")}</button>}
                    </div>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      <CreatePanel roles={roles} districts={districts} dName={dName} onCreated={(name) => { setMsg({ ok: true, text: `${name}: ${t("acc_done")}` }); load(); }} onError={fail} />
    </div>
  );
}

function PasswordPanel({ user, busy, onCancel, onSave }: { user: Account; busy: boolean; onCancel: () => void; onSave: (pw: string) => void }) {
  const { t } = useI18n();
  const [pw, setPw] = useState("");
  const [pw2, setPw2] = useState("");
  const mismatch = pw2.length > 0 && pw !== pw2;
  return (
    <section className="card space-y-3 border-2 border-blue-200">
      <h2>{t("acc_new_password")}: {user.username}</h2>
      <p className="text-sm text-slate-600">{t("acc_pw_help")}</p>
      <div className="grid gap-3 md:grid-cols-2">
        <div><label className="label" htmlFor="pw1">{t("password")}</label>
          <input id="pw1" className="input" type="password" autoComplete="new-password" value={pw} onChange={(e) => setPw(e.target.value)} /></div>
        <div><label className="label" htmlFor="pw2">{t("password")} (2)</label>
          <input id="pw2" className="input" type="password" autoComplete="new-password" value={pw2} onChange={(e) => setPw2(e.target.value)} /></div>
      </div>
      {mismatch && <p className="text-sm text-red-700">{t("acc_mismatch")}</p>}
      <div className="flex gap-2">
        <button className="btn-primary" disabled={busy || pw.length < 12 || pw !== pw2} onClick={() => onSave(pw)}>{t("acc_save")}</button>
        <button className="btn-secondary" onClick={onCancel}>{t("cancel")}</button>
      </div>
    </section>
  );
}

function EditPanel({ user, districts, busy, dName, onCancel, onSave }: {
  user: Account; districts: District[]; busy: boolean; dName: (d: District | null) => string;
  onCancel: () => void; onSave: (body: Record<string, unknown>) => void;
}) {
  const { t } = useI18n();
  const [username, setUsername] = useState(user.username);
  const [first, setFirst] = useState(user.first_name);
  const [last, setLast] = useState(user.last_name);
  const [district, setDistrict] = useState(user.district?.id ?? "");
  return (
    <section className="card space-y-3 border-2 border-blue-200">
      <h2>{t("acc_edit")}: {user.username}</h2>
      <div className="grid gap-3 md:grid-cols-2">
        <div><label className="label" htmlFor="eu">{t("username")}</label>
          <input id="eu" className="input" value={username} onChange={(e) => setUsername(e.target.value)} /></div>
        {user.role === "officer" && (
          <div><label className="label" htmlFor="ed">{t("district")}</label>
            <select id="ed" className="input" value={district} onChange={(e) => setDistrict(Number(e.target.value))}>
              {districts.map((d) => <option key={d.id} value={d.id}>{d.number}. {dName(d)}</option>)}
            </select></div>
        )}
        <div><label className="label" htmlFor="ef">{t("acc_first_name")}</label>
          <input id="ef" className="input" value={first} onChange={(e) => setFirst(e.target.value)} /></div>
        <div><label className="label" htmlFor="el">{t("acc_last_name")}</label>
          <input id="el" className="input" value={last} onChange={(e) => setLast(e.target.value)} /></div>
      </div>
      <div className="flex gap-2">
        <button className="btn-primary" disabled={busy || !username.trim()}
          onClick={() => onSave({ username, first_name: first, last_name: last, ...(user.role === "officer" ? { district } : {}) })}>{t("acc_save")}</button>
        <button className="btn-secondary" onClick={onCancel}>{t("cancel")}</button>
      </div>
    </section>
  );
}

function CreatePanel({ roles, districts, dName, onCreated, onError }: {
  roles: string[]; districts: District[]; dName: (d: District | null) => string;
  onCreated: (username: string) => void; onError: (x: unknown) => void;
}) {
  const { t } = useI18n();
  const [username, setUsername] = useState("");
  const [first, setFirst] = useState("");
  const [last, setLast] = useState("");
  const [role, setRole] = useState("officer");
  const [district, setDistrict] = useState<number | "">("");
  const [pw, setPw] = useState("");
  const [pw2, setPw2] = useState("");
  const [busy, setBusy] = useState(false);
  const ready = username.trim() && pw.length >= 12 && pw === pw2 && (role !== "officer" || district !== "");

  async function create() {
    setBusy(true);
    try {
      await api("/api/accounts/", { body: { username, first_name: first, last_name: last, role, password: pw,
        ...(role === "officer" ? { district } : {}) } });
      onCreated(username.trim().toLowerCase());
      setUsername(""); setFirst(""); setLast(""); setPw(""); setPw2("");
    } catch (x) { onError(x); } finally { setBusy(false); }
  }

  return (
    <section className="card space-y-3">
      <h2>{t("acc_new")}</h2>
      <p className="text-sm text-slate-600">{t("acc_pw_help")}</p>
      <div className="grid gap-3 md:grid-cols-3">
        <div><label className="label" htmlFor="cu">{t("username")}</label>
          <input id="cu" className="input" value={username} onChange={(e) => setUsername(e.target.value)} /></div>
        <div><label className="label" htmlFor="cf">{t("acc_first_name")}</label>
          <input id="cf" className="input" value={first} onChange={(e) => setFirst(e.target.value)} /></div>
        <div><label className="label" htmlFor="cl">{t("acc_last_name")}</label>
          <input id="cl" className="input" value={last} onChange={(e) => setLast(e.target.value)} /></div>
        {roles.length > 1 && (
          <div><label className="label" htmlFor="cr">{t("acc_role")}</label>
            <select id="cr" className="input" value={role} onChange={(e) => setRole(e.target.value)}>
              {roles.map((r) => <option key={r} value={r}>{t(`role_${r}` as Key)}</option>)}
            </select></div>
        )}
        {role === "officer" && (
          <div><label className="label" htmlFor="cd">{t("district")}</label>
            <select id="cd" className="input" value={district} onChange={(e) => setDistrict(e.target.value ? Number(e.target.value) : "")}>
              <option value="">—</option>
              {districts.map((d) => <option key={d.id} value={d.id}>{d.number}. {dName(d)}</option>)}
            </select></div>
        )}
        <div><label className="label" htmlFor="cp">{t("password")}</label>
          <input id="cp" className="input" type="password" autoComplete="new-password" value={pw} onChange={(e) => setPw(e.target.value)} /></div>
        <div><label className="label" htmlFor="cp2">{t("password")} (2)</label>
          <input id="cp2" className="input" type="password" autoComplete="new-password" value={pw2} onChange={(e) => setPw2(e.target.value)} /></div>
      </div>
      {pw2.length > 0 && pw !== pw2 && <p className="text-sm text-red-700">{t("acc_mismatch")}</p>}
      <button className="btn-primary" disabled={busy || !ready} onClick={create}>{t("acc_create")}</button>
    </section>
  );
}
