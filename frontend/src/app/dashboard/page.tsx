"use client";
import { useCallback, useEffect, useMemo, useState } from "react";

import { BandBadge, Bar, colorFor, compact, DistrictBars, heat, Ring, TrendChart } from "@/components/Charts";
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
  totals: { id: number; code: string; name: Named; unit: string; aggregation: string; total: string | null;
    sector: { id: number; code: string; name: Named }; districts: Record<string, string>; reports: number }[];
  reports_in_period: number; expected_reports: number; computed_at: string | null;
  bands: { min: number; code: string; color: string }[];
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
          <Hero data={data} />

          <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Kpi icon="🎯" label={t("performance")} value={Number(data.ranking.length ? avgOf(data.ranking, "performance") : 0)} />
            <Kpi icon="⏱" label={t("timeliness")} value={Number(data.kpis.avg_timeliness)} />
            <Kpi icon="✅" label={t("completeness")} value={Number(data.kpis.avg_completeness)} />
            <div className={`card flex items-center gap-4 ${data.kpis.below_threshold ? "border-red-200 bg-red-50/40" : ""}`}>
              <span className="grid h-12 w-12 place-items-center rounded-full bg-red-100 text-xl" aria-hidden>⚠</span>
              <div>
                <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">{t("below_60")}</p>
                <p className={`text-3xl font-bold tabular-nums ${data.kpis.below_threshold ? "text-red-700" : "text-slate-900"}`}>
                  {data.kpis.below_threshold}<span className="text-base font-medium text-slate-500"> / {data.kpis.districts}</span></p>
              </div>
            </div>
          </section>

          <section>
            <div className="mb-3 flex items-baseline justify-between gap-2">
              <h2>{t("dash_districts")}</h2>
              <span className="text-xs text-slate-500">{t("dash_click")}</span>
            </div>
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
              {data.ranking.map((r) => {
                const st = data.today.districts.find((d) => d.district.id === r.district.id);
                const s = st ? STATUS[st.status] : null;
                const medal = ["🥇", "🥈", "🥉"][r.rank - 1];
                return (
                  <button key={r.district.id} onClick={() => setDrill({ district: r.district })}
                    className="card relative overflow-hidden text-left transition hover:-translate-y-0.5 hover:shadow-md focus:outline-none focus:ring-2 focus:ring-brand-500">
                    <span className="absolute inset-x-0 top-0 h-1.5" style={{ background: colorFor(r.district.number) }} />
                    <div className="flex items-start justify-between">
                      <div>
                        <p className="text-xs font-semibold text-slate-500">#{r.rank} {medal}</p>
                        <p className="font-semibold text-brand-900">{pick(r.district.name, lang)}</p>
                      </div>
                      <span className="text-xs">{r.rank_change == null || r.rank_change === 0 ? <span className="text-slate-400">=</span>
                        : r.rank_change > 0 ? <span className="text-green-700">▲{r.rank_change}</span> : <span className="text-red-700">▼{-r.rank_change}</span>}</span>
                    </div>
                    <div className="my-3 flex justify-center">
                      <Ring value={Number(r.composite)} color={r.color} size={104} stroke={10} sub={BANDS[r.band]?.[lang]} />
                    </div>
                    <dl className="space-y-1.5 text-xs">
                      {([["performance", r.performance], ["timeliness", r.timeliness], ["completeness", r.completeness]] as [Key, string][]).map(([k, v]) => (
                        <div key={k}>
                          <div className="flex justify-between"><dt className="text-slate-500">{t(k)}</dt><dd className="font-medium tabular-nums">{Number(v).toFixed(0)}%</dd></div>
                          <Bar value={Number(v)} max={100} color={colorFor(r.district.number)} />
                        </div>
                      ))}
                    </dl>
                    {s && <p className={`badge mt-3 ${s.cls}`}><span aria-hidden>{s.icon}</span>{t(s.key)}</p>}
                  </button>
                );
              })}
            </div>
          </section>

          <section className="card">
            <h2>{t("dash_reported")}</h2>
            <p className="mb-4 text-sm text-slate-500">{t("dash_reported_sub")} · {data.period.label}</p>
            {data.totals.every((x) => x.total == null) ? (
              <p className="rounded-lg bg-slate-50 p-6 text-center text-slate-500">{t("dash_no_data")}</p>
            ) : (
              <div className="space-y-6">
                {groupBySector(data.totals).map((g) => (
                  <div key={g.code}>
                    <h3 className="mb-2 text-sm font-semibold uppercase tracking-wide text-brand-700">{pick(g.name, lang)}</h3>
                    <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
                      {g.items.map((i) => (
                        <div key={i.id} className="rounded-xl border border-slate-200 bg-gradient-to-br from-white to-slate-50 p-4">
                          <p className="text-sm text-slate-600">{pick(i.name, lang)}</p>
                          <p className="mb-3 mt-1 text-2xl font-bold tabular-nums text-brand-900" title={i.total ?? ""}>
                            {i.total == null ? "–" : compact(Number(i.total))}
                            <span className="ml-1 text-sm font-medium text-slate-500">{i.unit === "count" ? "" : i.unit}{i.aggregation === "AVG" ? ` (${t("dash_avg")})` : ""}</span>
                          </p>
                          <DistrictBars unit={i.unit} rows={districts.map((d) => ({ id: String(d.id), name: pick(d.name, lang),
                            color: colorFor(d.number), value: i.districts[d.id] != null ? Number(i.districts[d.id]) : null }))} />
                        </div>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>

          <section className="grid gap-6 lg:grid-cols-3">
            {trend && (
              <div className="card lg:col-span-2">
                <h2 className="mb-3">{t("trend")}</h2>
                <TrendChart labels={trend.labels} series={trend.series} tableLabel={t("table_view")} />
              </div>
            )}
            <div className="space-y-6">
              <div className="card">
                <h2 className="mb-3">{t("today_status")} <span className="text-sm font-normal text-slate-500">{data.today.date}</span></h2>
                <ul className="space-y-2">
                  {data.today.districts.map((d) => {
                    const s = STATUS[d.status];
                    return (
                      <li key={d.district.id} className="flex items-center justify-between text-sm">
                        <span className="flex items-center gap-2"><span className="h-2.5 w-2.5 rounded-full" style={{ background: colorFor(d.district.number) }} />{pick(d.district.name, lang)}</span>
                        <span className={`badge ${s.cls}`}><span aria-hidden>{s.icon}</span>{t(s.key)}</span>
                      </li>
                    );
                  })}
                </ul>
              </div>
              <div className="card">
                <h2 className="mb-3">{t("alerts")}</h2>
                {data.alerts.length === 0 ? <p className="text-sm text-slate-500">{t("none")}</p> : (
                  <ul className="max-h-72 space-y-1.5 overflow-y-auto text-sm">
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

          <section className="card">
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
          </section>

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

          {drill && <div ref={(el) => el?.scrollIntoView({ behavior: "smooth", block: "start" })}><Drilldown period={data.period.key} state={drill} setState={setDrill} /></div>}
        </>
      )}
    </div>
  );
}

function Filter({ label, children }: { label: string; children: React.ReactNode }) {
  return <label className="block text-xs text-slate-500"><span>{label}</span>{children}</label>;
}

function avgOf(rows: RankRow[], f: "performance" | "timeliness" | "completeness") {
  return (rows.reduce((a, r) => a + Number(r[f]), 0) / rows.length).toFixed(2);
}

function groupBySector(items: Dash["totals"]) {
  const g = new Map<string, { code: string; name: Named; items: Dash["totals"] }>();
  for (const i of items) {
    if (!g.has(i.sector.code)) g.set(i.sector.code, { code: i.sector.code, name: i.sector.name, items: [] });
    g.get(i.sector.code)!.items.push(i);
  }
  return [...g.values()];
}

function Hero({ data }: { data: Dash }) {
  const { t, lang } = useI18n();
  const avg = Number(data.kpis.avg_composite);
  const color = data.bands.find((b) => b.code === data.kpis.avg_band)?.color || "#257de0";
  const pctReports = data.expected_reports ? Math.min(100, (data.reports_in_period / data.expected_reports) * 100) : 0;
  return (
    <section className="overflow-hidden rounded-2xl bg-gradient-to-br from-brand-900 via-brand-700 to-brand-600 p-6 text-white shadow-lg">
      <div className="grid items-center gap-6 md:grid-cols-[auto_1fr_1fr]">
        <div className="flex flex-wrap items-center gap-5">
          <div className="rounded-full bg-white/10 p-2"><Ring value={avg} color={color} track="rgba(255,255,255,.18)" size={136} stroke={13} light sub={BANDS[data.kpis.avg_band]?.[lang]} /></div>
          <div>
            <p className="text-xs font-semibold uppercase tracking-wider text-blue-100">{t("avg_composite")}</p>
            <p className="text-2xl font-bold">{data.period.label}</p>
            <p className="text-sm text-blue-100">{data.period.start} – {data.period.end}</p>
            {data.computed_at && <p className="mt-1 text-xs text-blue-200">{t("dash_updated")}: {new Date(data.computed_at).toLocaleString("en-GB", { timeZone: "Africa/Addis_Ababa", dateStyle: "short", timeStyle: "short" })}</p>}
          </div>
        </div>
        <div className="space-y-4">
          <div>
            <div className="flex justify-between text-sm"><span className="text-blue-100">{t("dash_reports")}</span>
              <b className="tabular-nums">{data.reports_in_period} / {data.expected_reports}</b></div>
            <div className="mt-1 h-2.5 rounded-full bg-white/15"><div className="h-2.5 rounded-full bg-white" style={{ width: `${pctReports}%` }} /></div>
          </div>
          <div>
            <div className="flex justify-between text-sm"><span className="text-blue-100">{t("submitted_today")}</span>
              <b className="tabular-nums">{data.kpis.submitted_today} / {data.kpis.districts}</b></div>
            <div className="mt-1 flex gap-1.5">
              {data.today.districts.map((d) => (
                <span key={d.district.id} title={pick(d.district.name, lang)}
                  className={`h-2.5 flex-1 rounded-full ${["submitted", "late"].includes(d.status) ? "bg-emerald-300" : "bg-white/20"}`} />
              ))}
            </div>
          </div>
        </div>
        <div className="rounded-xl bg-white/10 p-4">
          <p className="text-xs font-semibold uppercase tracking-wider text-blue-100">🏆 {t("dash_best")}</p>
          {data.ranking[0] && Number(data.ranking[0].composite) > 0 ? (
            <>
              <p className="mt-1 text-2xl font-bold">{pick(data.ranking[0].district.name, lang)}</p>
              <p className="text-sm text-blue-100">{t("composite")}: <b className="text-white">{data.ranking[0].composite}%</b> · {BANDS[data.ranking[0].band]?.[lang]}</p>
            </>
          ) : <p className="mt-1 text-blue-100">–</p>}
        </div>
      </div>
    </section>
  );
}

function Kpi({ icon, label, value }: { icon: string; label: string; value: number }) {
  return (
    <div className="card flex items-center gap-4">
      <span className="grid h-12 w-12 place-items-center rounded-full bg-brand-50 text-xl" aria-hidden>{icon}</span>
      <div className="flex-1">
        <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">{label}</p>
        <p className="text-3xl font-bold tabular-nums text-brand-900">{value.toFixed(1)}%</p>
        <Bar value={value} max={100} />
      </div>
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
