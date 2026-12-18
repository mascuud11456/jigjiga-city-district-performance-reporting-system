"use client";
import { useEffect, useState } from "react";

import { DailySummary, IncidentRegister, ReportSections, type Incident, type ReportSector } from "@/components/DailyReport";
import { RequireRole } from "@/components/Session";
import { api } from "@/lib/api";
import { formatEthiopian, todayEAT } from "@/lib/ethcal";
import { pick, useI18n, type Lang } from "@/lib/i18n";

type District = { id: number; number: number; code: string; name: Record<Lang, string> };
type Receipt = { id: number; receipt_no: string; district: string; is_late: boolean; submitted_at: string; form_type: string };
type Detail = Receipt & {
  report_date: string; content_hash: string; comments: string; challenges: string; submitted_by: string; version: number;
  district_name: Record<Lang, string>; sectors: ReportSector[];
  values: { indicator_id: number; value: string | null; is_outlier: boolean }[];
  details: { remarks?: Record<string, string>; incidents?: Incident[]; prepared_by?: string };
  attachments: { id: number; name: string }[];
};

export default function DailyPage() {
  return <RequireRole roles={["mayor", "deputy_mayor", "admin"]}><DailyReports /></RequireRole>;
}

function DailyReports() {
  const { t, lang } = useI18n();
  const [date, setDate] = useState(todayEAT());
  const [districts, setDistricts] = useState<District[]>([]);
  const [rows, setRows] = useState<Receipt[] | null>(null);
  const [open, setOpen] = useState<Detail | null>(null);
  const [error, setError] = useState("");

  useEffect(() => { api<{ districts: District[] }>("/api/catalog/").then((c) => setDistricts(c.districts)).catch(() => {}); }, []);
  useEffect(() => {
    setRows(null);
    api<Receipt[]>(`/api/data/submissions/?form_type=DAILY&date_from=${date}&date_to=${date}`)
      .then(setRows).catch(() => setError(t("error")));
  }, [date, t]);

  async function view(id: number) {
    setError("");
    try { setOpen(await api<Detail>(`/api/data/submissions/${id}/`)); window.scrollTo(0, 0); }
    catch { setError(t("error")); }
  }

  if (open) return <ReportView d={open} onBack={() => setOpen(null)} />;

  return (
    <div className="space-y-6">
      <div>
        <h1>{t("nav_daily")}</h1>
        <p className="text-sm text-slate-600">{t("daily_intro")}</p>
      </div>
      {error && <p role="alert" className="rounded-md bg-red-50 p-3 text-sm text-red-800">{error}</p>}
      <div className="card flex flex-wrap items-end gap-4">
        <div>
          <label className="label" htmlFor="d">{t("report_date")}</label>
          <input id="d" type="date" className="input" value={date} max={todayEAT()} onChange={(e) => setDate(e.target.value)} />
        </div>
        <p className="pb-2 text-sm text-slate-600">{formatEthiopian(date, lang)}</p>
      </div>
      <div className="card overflow-x-auto">
        {!rows ? <p className="text-slate-500">{t("loading")}</p> : (
          <table className="tbl">
            <thead><tr><th>{t("district")}</th><th>{t("status")}</th><th>Rasiid / Receipt</th><th /></tr></thead>
            <tbody>
              {districts.map((d) => {
                const r = rows.find((x) => x.district === d.code);
                return (
                  <tr key={d.id}>
                    <td className="font-semibold">{d.number}. {pick(d.name, lang)}</td>
                    <td>{r ? <span className={r.is_late ? "text-amber-700" : "text-green-700"}>✔ {r.is_late ? t("late") : t("on_time")}</span>
                      : <span className="text-red-700">✖ {t("daily_not_submitted")}</span>}</td>
                    <td className="font-mono text-xs">{r?.receipt_no || "—"}</td>
                    <td>{r && <button className="btn-primary" onClick={() => view(r.id)}>{t("daily_view")}</button>}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}

function ReportView({ d, onBack }: { d: Detail; onBack: () => void }) {
  const { t, lang } = useI18n();
  const values = Object.fromEntries(d.values.map((v) => [String(v.indicator_id), v.value ?? ""]));
  const n = d.sectors.length;
  return (
    <div className="space-y-5">
      <div className="no-print flex justify-between gap-3">
        <button className="btn-secondary" onClick={onBack}>← {t("back")}</button>
        <button className="btn-primary" onClick={() => window.print()}>{t("print")}</button>
      </div>
      <div className="text-center">
        <p className="text-sm font-semibold uppercase tracking-wide text-slate-600">{t("office")}</p>
        <h1>{t("rep_title")}</h1>
        <p className="mt-1 text-slate-700">
          {t("district")}: <b>{pick(d.district_name, lang)}</b> · {t("report_date")}: <b>{d.report_date}</b> ({formatEthiopian(d.report_date, lang)})
        </p>
      </div>
      <ReportSections sectors={d.sectors} values={values} remarks={d.details.remarks || {}} />
      <IncidentRegister n={n + 1} incidents={d.details.incidents || []} />
      <DailySummary n={n + 2} sectors={d.sectors} values={values} critical={d.challenges} />
      <section className="card break-inside-avoid">
        <h2 className="mb-3">{n + 3}. {t("appr_title")}</h2>
        <table className="tbl">
          <thead><tr><th>{t("appr_prepared")}</th><th>{t("appr_name")}</th><th>{t("appr_signature")}</th></tr></thead>
          <tbody>
            <tr className="align-top">
              <td>{t("appr_prepared")}</td>
              <td>{d.details.prepared_by || d.submitted_by}<br /><span className="text-xs text-slate-500">({d.submitted_by})</span></td>
              <td className="text-xs">
                <p className="text-slate-600">{t("appr_esign")}</p>
                <p className="font-mono">{d.receipt_no}{d.version > 1 ? ` · v${d.version}` : ""}</p>
                <p className="break-all font-mono text-slate-500">{d.content_hash}</p>
                <p>{new Date(d.submitted_at).toLocaleString("en-GB", { timeZone: "Africa/Addis_Ababa" })} EAT · {d.is_late ? t("late") : t("on_time")}</p>
              </td>
            </tr>
          </tbody>
        </table>
        {d.comments && <p className="mt-3 whitespace-pre-wrap text-sm"><b>{t("extra_comments")}:</b> {d.comments}</p>}
        {d.attachments.length > 0 && <p className="mt-2 text-sm text-slate-600">📎 {d.attachments.map((a) => a.name).join(", ")}</p>}
      </section>
    </div>
  );
}
