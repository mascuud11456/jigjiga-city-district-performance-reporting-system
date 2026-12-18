"use client";
/**
 * The official daily report, section by section, as on the City Administration's paper form.
 * Used both to fill it in (officer: pass onValue/onRemark) and to read it (leadership: read-only).
 */
import { pick, useI18n, type Key, type Lang } from "@/lib/i18n";

export type ReportIndicator = {
  id: number; code: string; unit: string; required: boolean; min_value: string | null; max_value: string | null;
  name_so: string; name_am: string; name_en: string; direction: string; row: string; col: string;
  target: string | null;
};
type Label = { code: string; so: string; am: string; en: string };
export type ReportSector = {
  code: string; name_so: string; name_am: string; name_en: string;
  layout: "LIST" | "TARGET_TOTAL" | "TARGET_REMARKS" | "MATRIX";
  layout_meta: { rows?: Label[]; columns?: Label[] };
  indicators: ReportIndicator[];
};
export type Incident = { when: string; type: string; location: string; description: string; action: string;
  institution: string; status: string };
export const EMPTY_INCIDENT: Incident = { when: "", type: "", location: "", description: "", action: "",
  institution: "", status: "OPEN" };

type Values = Record<string, string>;

const num = (v: string | null | undefined) => {
  if (v === null || v === undefined || String(v).trim() === "") return null;
  const n = Number(v);
  return Number.isFinite(n) ? n : null;
};
export const fmt = (n: number | null, digits = 2) =>
  n === null ? "—" : n.toLocaleString("en-US", { maximumFractionDigits: digits });
const nameOf = (i: { name_so: string; name_am: string; name_en: string }, lang: Lang) =>
  pick({ so: i.name_so, am: i.name_am, en: i.name_en }, lang);
export const remarkKey = (s: ReportSector, i?: ReportIndicator, row?: string) =>
  s.layout === "MATRIX" ? `${s.code}:${row}` : i!.code;

type Props = {
  sectors: ReportSector[];
  values: Values;
  remarks: Record<string, string>;
  onValue?: (id: number, v: string) => void;
  onRemark?: (key: string, v: string) => void;
  errors?: Record<string, string>;
};

export function ReportSections(props: Props) {
  return <>{props.sectors.map((s, n) => <Section key={s.code} n={n + 1} sector={s} {...props} />)}</>;
}

function Section({ n, sector, ...p }: Props & { n: number; sector: ReportSector }) {
  const { lang } = useI18n();
  return (
    <section className="card break-inside-avoid">
      <h2 className="mb-3">{n}. {nameOf(sector, lang)}</h2>
      <div className="overflow-x-auto">
        {sector.layout === "MATRIX" ? <Matrix sector={sector} {...p} />
          : sector.layout === "LIST" ? <List sector={sector} {...p} />
            : <TargetTable sector={sector} {...p} />}
      </div>
    </section>
  );
}

function Cell({ ind, values, onValue, errors }: { ind: ReportIndicator } & Pick<Props, "values" | "onValue" | "errors">) {
  const v = values[ind.id] ?? "";
  if (!onValue) return <span className="tabular-nums">{fmt(num(v))}</span>;
  const err = errors?.[ind.id];
  return (
    <>
      <input aria-label={ind.code} className={`input w-32 text-right ${err ? "border-red-500" : ""}`} inputMode="decimal"
        value={v} aria-invalid={!!err} placeholder={ind.required ? "" : "0"}
        onChange={(e) => onValue(ind.id, e.target.value.replace(",", "."))} />
      {err && <p className="mt-1 text-xs text-red-700">{err}</p>}
    </>
  );
}

function Remark({ k, remarks, onRemark }: { k: string } & Pick<Props, "remarks" | "onRemark">) {
  if (!onRemark) return <span className="text-slate-700">{remarks[k] || ""}</span>;
  return <input aria-label={`remark ${k}`} className="input min-w-48" maxLength={500} value={remarks[k] ?? ""}
    onChange={(e) => onRemark(k, e.target.value)} />;
}

function TargetTable({ sector, values, remarks, onValue, onRemark, errors }: Omit<Props, "sectors"> & { sector: ReportSector }) {
  const { t, lang } = useI18n();
  const withTotal = sector.layout === "TARGET_TOTAL";
  const unit = sector.indicators[0]?.unit;
  let tTarget = 0, tActual = 0, anyTarget = false;
  return (
    <table className="tbl">
      <thead>
        <tr>
          <th>{t("col_no")}</th>
          <th>{t(withTotal ? "col_source" : "col_indicator")}</th>
          <th className="num">{t("col_daily_target")}{withTotal && unit ? ` (${unit})` : ""}</th>
          <th className="num">{t("col_actual")}{withTotal && unit ? ` (${unit})` : ""}</th>
          {withTotal ? <><th className="num">{t("col_variance")}</th><th className="num">{t("col_achievement")}</th></>
            : <th>{t("col_remarks")}</th>}
        </tr>
      </thead>
      <tbody>
        {sector.indicators.map((i, k) => {
          const target = num(i.target), actual = num(values[i.id]);
          if (target !== null) { tTarget += target; anyTarget = true; }
          tActual += actual ?? 0;
          const variance = target !== null && actual !== null ? actual - target : null;
          const pct = target && actual !== null ? (actual / target) * 100 : null;
          return (
            <tr key={i.id}>
              <td>{k + 1}</td>
              <td>{nameOf(i, lang)}{i.required && onValue && <span className="ml-1 text-red-600" title={t("required")}>*</span>}</td>
              <td className="num">{fmt(target)}</td>
              <td className="num"><Cell ind={i} values={values} onValue={onValue} errors={errors} /></td>
              {withTotal ? (
                <>
                  <td className={`num ${variance !== null && variance < 0 ? "text-red-700" : ""}`}>{fmt(variance)}</td>
                  <td className="num">{pct === null ? "—" : `${fmt(pct, 1)}%`}</td>
                </>
              ) : <td><Remark k={remarkKey(sector, i)} remarks={remarks} onRemark={onRemark} /></td>}
            </tr>
          );
        })}
      </tbody>
      {withTotal && (
        <tfoot>
          <tr className="font-semibold">
            <td />
            <td>{t("total")}</td>
            <td className="num">{anyTarget ? fmt(tTarget) : "—"}</td>
            <td className="num">{fmt(tActual)}</td>
            <td className={`num ${anyTarget && tActual - tTarget < 0 ? "text-red-700" : ""}`}>{anyTarget ? fmt(tActual - tTarget) : "—"}</td>
            <td className="num">{anyTarget && tTarget ? `${fmt((tActual / tTarget) * 100, 1)}%` : "—"}</td>
          </tr>
        </tfoot>
      )}
    </table>
  );
}

function Matrix({ sector, values, remarks, onValue, onRemark, errors }: Omit<Props, "sectors"> & { sector: ReportSector }) {
  const { t, lang } = useI18n();
  const rows = sector.layout_meta.rows || [];
  const cols = sector.layout_meta.columns || [];
  const cell = (r: string, c: string) => sector.indicators.find((i) => i.row === r && i.col === c);
  const val = (r: string, c: string) => { const i = cell(r, c); return i ? num(values[i.id]) ?? 0 : 0; };
  const pending = (r: string) => Math.max(0, val(r, "REP") - val(r, "RES"));
  return (
    <table className="tbl">
      <thead>
        <tr>
          <th>{t("col_no")}</th><th>{t("col_case_type")}</th>
          {cols.map((c) => <th key={c.code} className="num">{pick(c, lang)}</th>)}
          <th className="num">{t("col_pending")}</th><th>{t("col_remarks")}</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((r, k) => (
          <tr key={r.code}>
            <td>{k + 1}</td>
            <td>{pick(r, lang)}</td>
            {cols.map((c) => {
              const i = cell(r.code, c.code);
              return <td key={c.code} className="num">{i ? <Cell ind={i} values={values} onValue={onValue} errors={errors} /> : "—"}</td>;
            })}
            <td className="num font-medium">{fmt(pending(r.code))}</td>
            <td><Remark k={remarkKey(sector, undefined, r.code)} remarks={remarks} onRemark={onRemark} /></td>
          </tr>
        ))}
      </tbody>
      <tfoot>
        <tr className="font-semibold">
          <td /><td>{t("total")}</td>
          {cols.map((c) => <td key={c.code} className="num">{fmt(rows.reduce((a, r) => a + val(r.code, c.code), 0))}</td>)}
          <td className="num">{fmt(rows.reduce((a, r) => a + pending(r.code), 0))}</td><td />
        </tr>
      </tfoot>
    </table>
  );
}

function List({ sector, values, onValue, errors }: Omit<Props, "sectors"> & { sector: ReportSector }) {
  const { t, lang } = useI18n();
  return (
    <table className="tbl">
      <thead><tr><th>{t("col_indicator")}</th><th className="num">{t("col_actual")}</th></tr></thead>
      <tbody>
        {sector.indicators.map((i) => (
          <tr key={i.id}>
            <td>{nameOf(i, lang)} <span className="text-slate-500">({i.unit})</span></td>
            <td className="num"><Cell ind={i} values={values} onValue={onValue} errors={errors} /></td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

// --- 4. Incident register ------------------------------------------------------

const INC_FIELDS: [keyof Incident, Key][] = [["when", "inc_when"], ["type", "inc_type"], ["location", "inc_location"],
  ["description", "inc_description"], ["action", "inc_action"], ["institution", "inc_institution"]];
const STATUSES = ["OPEN", "IN_PROGRESS", "RESOLVED"] as const;

export function IncidentRegister({ n, incidents, onChange, errors }: {
  n: number; incidents: Incident[]; onChange?: (rows: Incident[]) => void; errors?: Record<string, string>;
}) {
  const { t } = useI18n();
  const set = (k: number, f: keyof Incident, v: string) =>
    onChange!(incidents.map((row, j) => (j === k ? { ...row, [f]: v } : row)));
  return (
    <section className="card break-inside-avoid">
      <h2 className="mb-3">{n}. {t("inc_title")}</h2>
      {incidents.length === 0 && !onChange ? <p className="text-sm text-slate-500">{t("inc_none")}</p> : (
        <div className="overflow-x-auto">
          <table className="tbl">
            <thead>
              <tr>
                {INC_FIELDS.map(([f, key]) => <th key={f}>{t(key)}</th>)}
                <th>{t("inc_status")}</th>{onChange && <th />}
              </tr>
            </thead>
            <tbody>
              {incidents.map((row, k) => (
                <tr key={k} className="align-top">
                  {INC_FIELDS.map(([f, key]) => (
                    <td key={f}>
                      {onChange ? (
                        f === "description" || f === "action"
                          ? <textarea aria-label={t(key)} className="input min-w-48" rows={2} maxLength={1000}
                              value={row[f]} onChange={(e) => set(k, f, e.target.value)} />
                          : <input aria-label={t(key)} className={`input ${f === "when" ? "w-44" : "min-w-36"} ${errors?.[`incidents.${k}.${f}`] ? "border-red-500" : ""}`}
                              type={f === "when" ? "datetime-local" : "text"} maxLength={200}
                              value={row[f]} onChange={(e) => set(k, f, e.target.value)} />
                      ) : <span className="whitespace-pre-wrap">{f === "when" ? row[f].replace("T", " ") : row[f]}</span>}
                    </td>
                  ))}
                  <td>
                    {onChange ? (
                      <select aria-label={t("inc_status")} className="input w-36" value={row.status}
                        onChange={(e) => set(k, "status", e.target.value)}>
                        {STATUSES.map((s) => <option key={s} value={s}>{t(`inc_${s}` as Key)}</option>)}
                      </select>
                    ) : <span className={row.status === "RESOLVED" ? "text-green-700" : "text-amber-700"}>{t(`inc_${row.status}` as Key)}</span>}
                  </td>
                  {onChange && (
                    <td><button type="button" className="btn-secondary" onClick={() => onChange(incidents.filter((_, j) => j !== k))}>{t("inc_remove")}</button></td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {onChange && (
        <button type="button" className="btn-secondary mt-3" disabled={incidents.length >= 50}
          onClick={() => onChange([...incidents, { ...EMPTY_INCIDENT }])}>{t("inc_add")}</button>
      )}
    </section>
  );
}

// --- 5. Daily summary ------------------------------------------------------------

export function summarize(sectors: ReportSector[], values: Values) {
  const all = sectors.flatMap((s) => s.indicators.map((i) => ({ s, i })));
  const v = (code: string) => { const x = all.find((a) => a.i.code === code); return x ? num(values[x.i.id]) : null; };
  const rev = sectors.filter((s) => s.layout === "TARGET_TOTAL").flatMap((s) => s.indicators);
  const revenue = rev.length ? rev.reduce((a, i) => a + (num(values[i.id]) ?? 0), 0) : null;
  const revTarget = rev.reduce((a, i) => a + (num(i.target) ?? 0), 0);
  const matrix = sectors.filter((s) => s.layout === "MATRIX").flatMap((s) => s.indicators);
  const colSum = (c: string) => matrix.filter((i) => i.col === c).reduce((a, i) => a + (num(values[i.id]) ?? 0), 0);
  const rows = [...new Set(matrix.map((i) => i.row))];
  const rowVal = (r: string, c: string) => { const i = matrix.find((m) => m.row === r && m.col === c); return i ? num(values[i.id]) ?? 0 : 0; };
  return {
    revenue,
    revenuePct: revenue !== null && revTarget > 0 ? (revenue / revTarget) * 100 : null,
    secTotal: v("SEC-INC-REP"),
    secResolved: v("SEC-INC-RES"),
    emgTotal: matrix.length ? colSum("REP") : null,
    emgResolved: matrix.length ? colSum("RES") : null,
    emgPending: matrix.length ? rows.reduce((a, r) => a + Math.max(0, rowVal(r, "REP") - rowVal(r, "RES")), 0) : null,
  };
}

export function DailySummary({ n, sectors, values, critical, onCritical }: {
  n: number; sectors: ReportSector[]; values: Values; critical: string; onCritical?: (v: string) => void;
}) {
  const { t } = useI18n();
  const s = summarize(sectors, values);
  const rows: [Key, string][] = [
    ["sum_revenue", fmt(s.revenue)],
    ["sum_rev_pct", s.revenuePct === null ? "—" : `${fmt(s.revenuePct, 1)}%`],
    ["sum_sec_total", fmt(s.secTotal)],
    ["sum_sec_resolved", fmt(s.secResolved)],
    ["sum_emg_total", fmt(s.emgTotal)],
    ["sum_emg_resolved", fmt(s.emgResolved)],
    ["sum_emg_pending", fmt(s.emgPending)],
  ];
  return (
    <section className="card break-inside-avoid">
      <h2 className="mb-3">{n}. {t("sum_title")}</h2>
      <table className="tbl">
        <thead><tr><th>{t("col_no")}</th><th>{t("sum_kpi")}</th><th className="num">{t("sum_result")}</th></tr></thead>
        <tbody>
          {rows.map(([k, v], j) => <tr key={k}><td>{j + 1}</td><td>{t(k)}</td><td className="num font-semibold">{v}</td></tr>)}
          <tr className="align-top">
            <td>{rows.length + 1}</td>
            <td colSpan={2}>
              {onCritical ? (
                <>
                  <label className="label" htmlFor="critical">{t("sum_critical")}</label>
                  <textarea id="critical" className="input" rows={3} maxLength={5000} value={critical}
                    onChange={(e) => onCritical(e.target.value)} />
                </>
              ) : (
                <>
                  <p className="font-medium">{t("sum_critical")}</p>
                  <p className="mt-1 whitespace-pre-wrap text-slate-800">{critical || "—"}</p>
                </>
              )}
            </td>
          </tr>
        </tbody>
      </table>
    </section>
  );
}
