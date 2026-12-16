"use client";
import { useCallback, useEffect, useState } from "react";

import { RequireRole, useSession } from "@/components/Session";
import { api, ApiError, downloadSigned } from "@/lib/api";
import { LANGS, pick, useI18n } from "@/lib/i18n";

type Report = { id: number; ref_no: string; kind: string; period_key: string; period_label: string; language: string;
  status: string; created_at: string; created_by: string; approved_by: string | null; formats: string[]; content_hash: string };

const KINDS: [string, string, string][] = [  // kind, period type, label (so)
  ["DAILY", "DAY", "Maalinle / Daily"], ["WEEKLY", "WEEK", "Toddobaadle / Weekly"], ["MONTHLY", "MONTH", "Bille / Monthly"],
  ["QUARTERLY", "QUARTER", "Rubuc / Quarterly"], ["YEARLY", "YEAR", "Sanadle / Yearly"],
  ["DISTRICT", "MONTH", "Degmo keliya / Single district"], ["COMPARISON", "MONTH", "Isbarbardhig / Comparison"],
];

export default function ReportsPage() {
  return <RequireRole roles={["mayor", "deputy_mayor", "admin"]}><Reports /></RequireRole>;
}

function Reports() {
  const { t, lang } = useI18n();
  const { user } = useSession();
  const [rows, setRows] = useState<Report[]>([]);
  const [kind, setKind] = useState("MONTHLY");
  const [ptype, setPtype] = useState("MONTH");
  const [calendar, setCalendar] = useState("EC");
  const [periods, setPeriods] = useState<{ key: string; label: string }[]>([]);
  const [period, setPeriod] = useState("");
  const [rlang, setRlang] = useState(lang);
  const [districts, setDistricts] = useState<{ id: number; name: any }[]>([]);
  const [district, setDistrict] = useState("");
  const [chosen, setChosen] = useState<string[]>([]);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState("");

  const load = useCallback(() => { api<Report[]>("/api/reports/").then(setRows).catch(() => {}); }, []);
  useEffect(load, [load]);
  useEffect(() => { api("/api/catalog/").then((c) => setDistricts(c.districts)); }, []);
  useEffect(() => {
    const fixed = KINDS.find((k) => k[0] === kind)![1];
    if (!["DISTRICT", "COMPARISON"].includes(kind)) setPtype(fixed);
  }, [kind]);
  useEffect(() => {
    const cal = ["DAY", "WEEK"].includes(ptype) ? "GC" : calendar;
    api(`/api/periods/?type=${ptype}&calendar=${cal}&n=13`).then((p) => { setPeriods(p); setPeriod(p[0]?.key || ""); });
  }, [ptype, calendar]);

  async function create(e: React.FormEvent) {
    e.preventDefault();
    setBusy("create");
    setMsg(null);
    try {
      await api("/api/reports/", { body: { kind, period, language: rlang,
        ...(kind === "DISTRICT" && { district }), ...(kind === "COMPARISON" && chosen.length && { districts: chosen }) } });
      load();
    } catch (x) { setMsg({ ok: false, text: x instanceof ApiError ? x.body?.detail : t("error") }); }
    finally { setBusy(""); }
  }

  async function exportFile(r: Report, fmt: string) {
    setBusy(`${r.id}-${fmt}`);
    try {
      const link = await api(`/api/reports/${r.id}/export/`, { body: { format: fmt } });
      await downloadSigned(link.url);
      setMsg({ ok: true, text: t("link_expires") });
    } catch (x) { setMsg({ ok: false, text: x instanceof ApiError ? x.body?.detail : t("error") }); }
    finally { setBusy(""); }
  }

  async function approve(r: Report) {
    if (!confirm(`${t("approve")} ${r.ref_no}?`)) return;
    setBusy(`${r.id}-approve`);
    try { await api(`/api/reports/${r.id}/approve/`, { method: "POST" }); load(); }
    catch (x) { setMsg({ ok: false, text: x instanceof ApiError ? x.body?.detail : t("error") }); }
    finally { setBusy(""); }
  }

  return (
    <div className="space-y-6">
      <h1>{t("nav_reports")}</h1>
      <form onSubmit={create} className="card grid items-end gap-3 md:grid-cols-6">
        <label className="text-xs text-slate-500 md:col-span-2">{t("kind")}
          <select className="input" value={kind} onChange={(e) => setKind(e.target.value)}>
            {KINDS.map(([k, , l]) => <option key={k} value={k}>{l}</option>)}
          </select></label>
        {["DISTRICT", "COMPARISON"].includes(kind) && (
          <label className="text-xs text-slate-500">{t("period")}
            <select className="input" value={ptype} onChange={(e) => setPtype(e.target.value)}>
              {["DAY", "WEEK", "MONTH", "QUARTER", "YEAR"].map((p) => <option key={p}>{p}</option>)}
            </select></label>
        )}
        {!["DAY", "WEEK"].includes(ptype) && (
          <label className="text-xs text-slate-500">{t("calendar")}
            <select className="input" value={calendar} onChange={(e) => setCalendar(e.target.value)}>
              <option value="EC">{t("cal_ec")}</option><option value="GC">{t("cal_gc")}</option>
            </select></label>
        )}
        <label className="text-xs text-slate-500">{t("period")}
          <select className="input" value={period} onChange={(e) => setPeriod(e.target.value)}>
            {periods.map((p) => <option key={p.key} value={p.key}>{p.label}</option>)}
          </select></label>
        <label className="text-xs text-slate-500">{t("language")}
          <select className="input" value={rlang} onChange={(e) => setRlang(e.target.value as any)}>
            {LANGS.map((l) => <option key={l.code} value={l.code}>{l.label}</option>)}
          </select></label>
        {kind === "DISTRICT" && (
          <label className="text-xs text-slate-500">{t("district")}
            <select className="input" value={district} onChange={(e) => setDistrict(e.target.value)} required>
              <option value="" />
              {districts.map((d) => <option key={d.id} value={d.id}>{pick(d.name, lang)}</option>)}
            </select></label>
        )}
        {kind === "COMPARISON" && (
          <fieldset className="text-xs text-slate-500 md:col-span-6">{t("district")}:
            {districts.map((d) => (
              <label key={d.id} className="ml-3 inline-flex items-center gap-1 text-sm text-slate-800">
                <input type="checkbox" checked={chosen.includes(String(d.id))}
                  onChange={(e) => setChosen(e.target.checked ? [...chosen, String(d.id)] : chosen.filter((c) => c !== String(d.id)))} />
                {pick(d.name, lang)}
              </label>
            ))}
          </fieldset>
        )}
        <button className="btn-primary" disabled={!!busy}>{busy === "create" ? "…" : t("create")}</button>
      </form>
      {msg && <p className={`rounded p-3 text-sm ${msg.ok ? "bg-blue-50" : "bg-red-50 text-red-800"}`}>{msg.text}</p>}
      <div className="card overflow-x-auto p-0">
        <table className="tbl">
          <thead><tr><th>Ref.</th><th>{t("kind")}</th><th>{t("period")}</th><th>{t("language")}</th><th>{t("status")}</th><th>{t("export")}</th><th /></tr></thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id}>
                <td className="font-mono text-xs">{r.ref_no}</td>
                <td>{r.kind}</td>
                <td>{r.period_label}</td>
                <td>{r.language}</td>
                <td>{r.status === "APPROVED"
                  ? <span className="badge bg-green-100 text-green-900">✔ {t("approved")} · {r.approved_by}</span>
                  : <span className="badge bg-slate-100 text-slate-700">{t("draft")}</span>}</td>
                <td className="space-x-1 whitespace-nowrap">
                  {r.formats.map((f) => (
                    <button key={f} className="btn-secondary px-2 py-1 text-xs" disabled={!!busy} onClick={() => exportFile(r, f)}>
                      {busy === `${r.id}-${f}` ? "…" : f.toUpperCase()}
                    </button>
                  ))}
                </td>
                <td>{user?.can_approve && r.status !== "APPROVED" && (
                  <button className="btn-primary px-2 py-1 text-xs" disabled={!!busy} onClick={() => approve(r)}>{t("approve")}</button>
                )}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
