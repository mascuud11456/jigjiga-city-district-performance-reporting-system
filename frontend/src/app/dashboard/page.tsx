"use client";
import { useCallback, useEffect, useMemo, useState } from "react";

import { BandBadge, Bar, colorFor, heat, TrendChart } from "@/components/Charts";
import { RequireRole } from "@/components/Session";
import { api, ApiError, downloadSigned } from "@/lib/api";
import { BANDS, pick, useI18n, type Key } from "@/lib/i18n";

type Named = { so: string; am: string; en: string };
type District = { id: number; number: number; code: string; name: Named };
type RankRow = { rank: number; rank_change: number | null; district: District; performance: string; timeliness: string;
  completeness: string; composite: string; composite_change: string | null; band: string; color: string };
type Dash = {
  period: { key: string; type: string; calendar: string; label: string; start: string; end: string };
  kpis: { avg_composite: string; avg_timeliness: string; avg_completeness: string; avg_band: string; districts: number;
    below_threshold: number; submitted_today: number; best: District | null };
  today: { date: string; deadline: string; districts: { district: District; status: string; receipt_no: string | null }[] };
  ranking: RankRow[];
  sectors: { sector: { id: number; code: string; name: Named }; districts: Record<string, string> }[];
  trend: { period: string; label: string; values: Record<string, string> }[];
  alerts: { level: string; type: string; district?: District; value?: string | number }[];
};

const TYPES: [string, Key][] = [["DAY", "day"], ["WEEK", "week"], ["MONTH", "month"], ["QUARTER", "quarter"], ["YEAR", "year"]];
const KIND_FOR: Record<string, string> = { DAY: "DAILY", WEEK: "WEEKLY", MONTH: "MONTHLY", QUARTER: "QUARTERLY", YEAR: "YEARLY" };
const STATUS: Record<string, { icon: string; cls: string; key: Key }> = {
  submitted: { icon: "✔", cls: "bg-green-100 text-green-900", key: "st_submitted" },
  late: { icon: "⏱", cls: "bg-amber-100 text-amber-900", key: "st_late" },
  missing: { icon: "✖", cls: "bg-red-100 text-red-900", key: "st_missing" },
  pending: { icon: "…", cls: "bg-slate-100 text-slate-700", key: "st_pending" },
  not_expected: { icon: "–", cls: "bg-slate-100 text-slate-500", key: "st_not_expected" },
};

export default function DashboardPage() {
  return <RequireRole roles={["mayor", "deputy_mayor", "admin"]}><Dashboard /></RequireRole>;
}

function Dashboard() {
  const { t, lang } = useI18n();
  const [ptype, setPtype] = useState("MONTH");
  const [calendar, setCalendar] = useState("EC");
  const [periods, setPeriods] = useState<{ key: string; label: string }[]>([]);
  const [period, setPeriod] = useState("");
  const [sector, setSector] = useState("");
  const [district, setDistrict] = useState("");
  const [data, setData] = useState<Dash | null>(null);
  const [err, setErr] = useState("");
  const [drill, setDrill] = useState<{ district: District; sector?: number; indicator?: number } | null>(null);
  const [exporting, setExporting] = useState("");

  useEffect(() => {
    const cal = ptype === "DAY" || ptype === "WEEK" ? "GC" : calendar;
    api<{ key: string; label: string }[]>(`/api/periods/?type=${ptype}&calendar=${cal}&n=13`).then((p) => {
      setPeriods(p);
      setPeriod(p[0]?.key || "");
    });
  }, [ptype, calendar]);

  const load = useCallback((refresh = false) => {
    if (!period) return;
    setErr("");
    const q = new URLSearchParams({ period, ...(sector && { sector }), ...(district && { district }), ...(refresh && { refresh: "1" }) });
    api<Dash>(`/api/dashboard/?${q}`).then(setData).catch((e) => setErr(e instanceof ApiError ? e.body?.detail : t("error")));
  }, [period, sector, district, t]);
  useEffect(() => load(), [load]);

  const districts = useMemo(() => (data?.today.districts || []).map((d) => d.district), [data]);
  const trend = useMemo(() => {
    if (!data) return null;
    const shown = district ? districts.filter((d) => String(d.id) === district) : districts;
    return {
      labels: data.trend.map((p) => p.label),
      series: shown.map((d) => ({ id: String(d.id), name: pick(d.name, lang), color: colorFor(d.number),
        values: data.trend.map((p) => (p.values[d.id] != null ? Number(p.values[d.id]) : null)) })),
    };
  }, [data, districts, district, lang]);

  async function exportReport(fmt: string) {
    if (!data) return;
    setExporting(fmt);
    try {
      const kind = KIND_FOR[data.period.type];
      const rep = await api("/api/reports/", { body: { kind, period: data.period.key, language: lang } });
      const link = await api(`/api/reports/${rep.id}/export/`, { body: { format: fmt } });
      await downloadSigned(link.url);
    } catch (e) {
      setErr(e instanceof ApiError ? e.body?.detail : t("error"));
    } finally { setExporting(""); }
  }
  const formats = data && ["DAY", "WEEK"].includes(data.period.type) ? ["pdf"] : ["pdf", "docx", "pptx"];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end gap-3">
        <h1 className="mr-auto">{t("nav_dashboard")}</h1>
        <Filter label={t("period")}>
          <select className="input" value={ptype} onChange={(e) => setPtype(e.target.value)}>
            {TYPES.map(([v, k]) => <option key={v} value={v}>{t(k)}</option>)}
          </select>
        </Filter>
        {!["DAY", "WEEK"].includes(ptype) && (
          <Filter label={t("calendar")}>
            <select className="input" value={calendar} onChange={(e) => setCalendar(e.target.value)}>
              <option value="EC">{t("cal_ec")}</option><option value="GC">{t("cal_gc")}</option>
            </select>
          </Filter>
        )}
        <Filter label={"\u00a0"}>
          <select className="input" value={period} onChange={(e) => setPeriod(e.target.value)}>
            {periods.map((p) => <option key={p.key} value={p.key}>{p.label}</option>)}
          </select>
        </Filter>
        <Filter label={t("sector")}>
          <select className="input" value={sector} onChange={(e) => setSector(e.target.value)}>
            <option value="">{t("all")}</option>
            {data?.sectors.map((s) => <option key={s.sector.id} value={s.sector.id}>{pick(s.sector.name, lang)}</option>)}
          </select>
        </Filter>
        <Filter label={t("district")}>
          <select className="input" value={district} onChange={(e) => setDistrict(e.target.value)}>
            <option value="">{t("all")}</option>
            {districts.map((d) => <option key={d.id} value={d.id}>{pick(d.name, lang)}</option>)}
          </select>
        </Filter>
        <button className="btn-secondary" onClick={() => load(true)}>↻ {t("refresh")}</button>
        <div className="flex gap-1">
          {formats.map((f) => (
            <button key={f} className="btn-primary" disabled={!!exporting} onClick={() => exportReport(f)}>
              {exporting === f ? "…" : `⬇ ${f.toUpperCase()}`}
            </button>
          ))}
        </div>
      </div>
      {err && <p role="alert" className="rounded bg-red-50 p-3 text-sm text-red-800">{err}</p>}
      {!data ? <p className="text-slate-500">{t("loading")}</p> : (
        <>
          <p className="text-sm text-slate-600">{data.period.label} · {data.period.start} – {data.period.end}</p>

          <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
            <Kpi label={t("avg_composite")} value={`${data.kpis.avg_composite}%`} sub={BANDS[data.kpis.avg_band]?.[lang]} />
            <Kpi label={t("timeliness")} value={`${data.kpis.avg_timeliness}%`} />
            <Kpi label={t("completeness")} value={`${data.kpis.avg_completeness}%`} />
            <Kpi label={t("submitted_today")} value={`${data.kpis.submitted_today} / ${data.kpis.districts}`} />
            <Kpi label={t("below_60")} value={String(data.kpis.below_threshold)} warn={data.kpis.below_threshold > 0} />
          </section>

          <section className="grid gap-6 lg:grid-cols-3">
            <div className="card lg:col-span-3">
              <h2 className="mb-3">{t("ranking")}</h2>
              <div className="overflow-x-auto">
                <table className="tbl">
                  <thead><tr><th>{t("rank")}</th><th>{t("district")}</th><th className="num">{t("performance")}</th>
                    <th className="num">{t("timeliness")}</th><th className="num">{t("completeness")}</th>
                    <th className="num">{t("composite")}</th><th>{t("band")}</th><th>{t("change")}</th></tr></thead>
                  <tbody>
                    {data.ranking.map((r) => (
                      <tr key={r.district.id} className="cursor-pointer hover:bg-slate-50" onClick={() => setDrill({ district: r.district })}>
                        <td className="font-semibold">{r.rank}</td>
                        <td className="min-w-[13rem]"><span className="mr-2 inline-block h-2.5 w-2.5 rounded-full" style={{ background: colorFor(r.district.number) }} />
                          {pick(r.district.name, lang)}</td>
                        <td className="num">{r.performance}</td><td className="num">{r.timeliness}</td>
                        <td className="num">{r.completeness}</td>
                        <td className="num"><div className="font-semibold">{r.composite}</div><Bar value={Number(r.composite)} color={r.color} /></td>
                        <td><BandBadge band={r.band} color={r.color} lang={lang} /></td>
                        <td>{r.rank_change == null ? "–" : r.rank_change > 0 ? <span className="text-green-700">▲ {r.rank_change}</span>
                          : r.rank_change < 0 ? <span className="text-red-700">▼ {-r.rank_change}</span> : "="}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
            <div className="grid gap-6 md:grid-cols-2 lg:col-span-3">
              <div className="card">
                <h2 className="mb-3">{t("today_status")} <span className="text-sm font-normal text-slate-500">{data.today.date}</span></h2>
                <ul className="space-y-2">
                  {data.today.districts.map((d) => {
                    const s = STATUS[d.status];
                    return (
                      <li key={d.district.id} className="flex items-center justify-between text-sm">
                        <span>{pick(d.district.name, lang)}</span>
                        <span className={`badge ${s.cls}`}><span aria-hidden>{s.icon}</span>{t(s.key)}</span>
                      </li>
                    );
                  })}
                </ul>
              </div>
              <div className="card">
                <h2 className="mb-3">{t("alerts")}</h2>
                {data.alerts.length === 0 ? <p className="text-sm text-slate-500">{t("none")}</p> : (
                  <ul className="space-y-1.5 text-sm">
                    {data.alerts.map((a, i) => (
                      <li key={i} className={`rounded px-2 py-1 ${a.level === "danger" ? "bg-red-50 text-red-900" : a.level === "warning" ? "bg-amber-50 text-amber-900" : "bg-blue-50 text-blue-900"}`}>
                        {a.level === "danger" ? "⛔" : a.level === "warning" ? "⚠" : "ℹ"} {a.district ? pick(a.district.name, lang) + ": " : ""}
                        {a.type === "low_score" ? `${t("composite")} ${a.value}%` : a.type === "missing" ? t("st_missing")
                          : a.type === "late" ? t("st_late") : a.type === "open_corrections" ? `${t("nav_corrections")}: ${a.value}` : `Outliers: ${a.value}`}
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </div>
          </section>

          {trend && (
            <section className="card">
              <h2 className="mb-3">{t("trend")}</h2>
              <TrendChart labels={trend.labels} series={trend.series} tableLabel={t("table_view")} />
            </section>
          )}

          <section className="card overflow-x-auto">
            <h2 className="mb-3">{t("sector_cmp")}</h2>
            <table className="tbl">
              <thead><tr><th>{t("sector")}</th>{districts.map((d) => <th key={d.id} className="num">{d.code}</th>)}</tr></thead>
              <tbody>
                {data.sectors.map((s) => (
                  <tr key={s.sector.id}>
                    <td>{pick(s.sector.name, lang)}</td>
                    {districts.map((d) => {
                      const v = s.districts[d.id] != null ? Number(s.districts[d.id]) : null;
                      return (
                        <td key={d.id} className="num cursor-pointer" style={heat(v)}
                          onClick={() => setDrill({ district: d, sector: s.sector.id })}>{v == null ? "–" : v.toFixed(1)}</td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </section>

          {drill && <Drilldown period={data.period.key} state={drill} setState={setDrill} />}
        </>
      )}
    </div>
  );
}

function Filter({ label, children }: { label: string; children: React.ReactNode }) {
  return <label className="block text-xs text-slate-500"><span>{label}</span>{children}</label>;
}

function Kpi({ label, value, sub, warn }: { label: string; value: string; sub?: string; warn?: boolean }) {
  return (
    <div className={`card ${warn ? "border-red-200" : ""}`}>
      <p className="text-xs uppercase tracking-wide text-slate-500">{label}</p>
      <p className={`mt-1 text-3xl font-bold tabular-nums ${warn ? "text-red-700" : "text-brand-900"}`}>{value}</p>
      {sub && <p className="text-sm text-slate-600">{sub}</p>}
    </div>
  );
}

function Drilldown({ period, state, setState }: {
  period: string; state: { district: District; sector?: number; indicator?: number };
  setState: (s: { district: District; sector?: number; indicator?: number } | null) => void;
}) {
  const { t, lang } = useI18n();
  const [d, setD] = useState<any>(null);
  useEffect(() => {
    const q = new URLSearchParams({ period, district: String(state.district.id),
      ...(state.sector && { sector: String(state.sector) }), ...(state.indicator && { indicator: String(state.indicator) }) });
    setD(null);
    api(`/api/dashboard/drilldown/?${q}`).then(setD);
  }, [period, state]);
  return (
    <section className="card">
      <div className="mb-3 flex items-center gap-2 text-sm">
        <h2 className="mr-2">{t("drilldown")}:</h2>
        <button className="text-brand-700 underline" onClick={() => setState({ district: state.district })}>{pick(state.district.name, lang)}</button>
        {state.sector && <><span>›</span><button className="text-brand-700 underline" onClick={() => setState({ district: state.district, sector: state.sector })}>{t("sector")}</button></>}
        {state.indicator && <><span>›</span><span>{t("indicator")}</span></>}
        <button className="ml-auto btn-secondary" onClick={() => setState(null)}>✕</button>
      </div>
      {!d ? <p className="text-slate-500">{t("loading")}</p> : d.entries ? (
        <table className="tbl">
          <thead><tr><th>{t("report_date")}</th><th className="num">{t("actual")}</th><th>{t("receipt")}</th><th /></tr></thead>
          <tbody>{d.entries.map((e: any) => (
            <tr key={e.receipt_no + e.date}><td>{e.date}</td><td className="num">{Number(e.value).toLocaleString()}</td>
              <td className="font-mono text-xs">{e.receipt_no}</td>
              <td>{e.is_outlier && <span className="badge bg-amber-100 text-amber-900">⚠ outlier</span>}
                {e.is_late && <span className="badge ml-1 bg-slate-100">⏱ {t("late")}</span>}</td></tr>
          ))}</tbody>
        </table>
      ) : d.indicators ? (
        <table className="tbl">
          <thead><tr><th>{t("indicator")}</th><th className="num">{t("target")}</th><th className="num">{t("actual")}</th><th className="num">{t("achievement")}</th></tr></thead>
          <tbody>{d.indicators.map((i: any) => (
            <tr key={i.indicator_id} className="cursor-pointer hover:bg-slate-50"
              onClick={() => setState({ ...state, indicator: i.indicator_id })}>
              <td>{pick(i.name, lang)} <span className="text-slate-400">({i.unit})</span></td>
              <td className="num">{i.target != null ? Number(i.target).toLocaleString() : "–"}</td>
              <td className="num">{i.actual != null ? Number(i.actual).toLocaleString() : "–"}</td>
              <td className="num" style={heat(i.achievement != null ? Number(i.achievement) : null)}>{i.achievement ?? "–"}</td>
            </tr>
          ))}</tbody>
        </table>
      ) : (
        <table className="tbl">
          <thead><tr><th>{t("sector")}</th><th className="num">{t("achievement")}</th><th /></tr></thead>
          <tbody>{(d.sectors || []).map((s: any) => (
            <tr key={s.id} className="cursor-pointer hover:bg-slate-50" onClick={() => setState({ district: state.district, sector: s.id })}>
              <td>{pick(s.name, lang)}</td><td className="num">{s.achievement}</td><td className="w-1/3"><Bar value={Number(s.achievement)} /></td>
            </tr>
          ))}</tbody>
        </table>
      )}
    </section>
  );
}
