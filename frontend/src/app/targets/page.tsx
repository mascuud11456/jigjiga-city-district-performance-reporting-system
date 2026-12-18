"use client";
import { useCallback, useEffect, useState } from "react";

import { RequireRole } from "@/components/Session";
import { api, ApiError } from "@/lib/api";
import { pick, useI18n, type Lang } from "@/lib/i18n";

type Names = Record<Lang, string>;
type Data = {
  year: number; current_year: number; years: number[];
  districts: { id: number; number: number; name: Names }[];
  sectors: { code: string; name: Names; indicators: { id: number; code: string; unit: string; name: Names }[] }[];
  values: Record<string, Record<string, string>>;
  inherited: Record<string, Record<string, string>>;
};

export default function TargetsPage() {
  return <RequireRole roles={["mayor", "deputy_mayor", "admin"]}><Targets /></RequireRole>;
}

function Targets() {
  const { t, lang } = useI18n();
  const [year, setYear] = useState<number | null>(null);
  const [data, setData] = useState<Data | null>(null);
  const [cells, setCells] = useState<Record<string, string>>({});
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback((y: number | null) => {
    api<Data>(`/api/targets/${y ? `?year=${y}` : ""}`).then((d) => {
      setData(d);
      setYear(d.year);
      const c: Record<string, string> = {};
      for (const [dist, row] of Object.entries(d.values)) for (const [ind, v] of Object.entries(row)) c[`${dist}:${ind}`] = v;
      setCells(c);
    }).catch(() => setMsg({ ok: false, text: t("error") }));
  }, [t]);
  useEffect(() => { load(null); }, [load]);

  async function save() {
    if (!data) return;
    setBusy(true); setMsg(null);
    const values = data.districts.flatMap((d) => data.sectors.flatMap((s) => s.indicators.map((i) => ({
      district: d.id, indicator: i.id, value: (cells[`${d.id}:${i.id}`] ?? "").replace(/,/g, "").trim() }))));
    try {
      await api("/api/targets/", { body: { year, values } });
      setMsg({ ok: true, text: t("tgt_saved") });
      load(year);
    } catch (err) {
      const n = err instanceof ApiError ? Object.keys(err.body?.errors || {}).length : 0;
      setMsg({ ok: false, text: n ? `${t("error")}: ${n}` : (err instanceof ApiError && err.body?.detail) || t("error") });
    } finally { setBusy(false); }
  }

  if (!data) return <p className="text-slate-500">{msg?.text || t("loading")}</p>;
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="max-w-3xl">
          <h1>{t("nav_targets")}</h1>
          <p className="text-sm text-slate-600">{t("tgt_intro")}</p>
        </div>
        <div>
          <label className="label" htmlFor="y">{t("tgt_year")}</label>
          <select id="y" className="input w-40" value={year ?? ""} onChange={(e) => load(Number(e.target.value))}>
            {data.years.map((y) => <option key={y} value={y}>EFY {y}</option>)}
          </select>
        </div>
      </div>
      {msg && <p role="alert" className={`rounded-md p-3 text-sm ${msg.ok ? "bg-green-50 text-green-800" : "bg-red-50 text-red-800"}`}>{msg.text}</p>}
      {Object.keys(data.inherited).length > 0 && <p className="text-xs text-slate-500">{t("tgt_inherited")}</p>}
      {data.sectors.map((s) => (
        <section key={s.code} className="card overflow-x-auto">
          <h2 className="mb-3">{pick(s.name, lang)} – {t("col_daily_target")}</h2>
          <table className="tbl">
            <thead>
              <tr>
                <th>{t("col_indicator")}</th>
                {data.districts.map((d) => <th key={d.id} className="num">{d.number}. {pick(d.name, lang)}</th>)}
              </tr>
            </thead>
            <tbody>
              {s.indicators.map((i) => (
                <tr key={i.id}>
                  <td>{pick(i.name, lang)} <span className="text-slate-500">({i.unit})</span></td>
                  {data.districts.map((d) => {
                    const k = `${d.id}:${i.id}`;
                    return (
                      <td key={d.id} className="num">
                        <input aria-label={`${i.code} ${pick(d.name, lang)}`} className="input w-32 text-right" inputMode="decimal"
                          value={cells[k] ?? ""} placeholder={data.inherited[d.id]?.[i.id] ?? ""}
                          onChange={(e) => setCells({ ...cells, [k]: e.target.value })} />
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      ))}
      <div className="flex justify-end">
        <button className="btn-primary" disabled={busy} onClick={save}>{t("acc_save")}</button>
      </div>
    </div>
  );
}
