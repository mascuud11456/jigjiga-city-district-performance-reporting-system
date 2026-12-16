"use client";
import { useCallback, useEffect, useState } from "react";

import { RequireRole } from "@/components/Session";
import { api, ApiError } from "@/lib/api";
import { formatEthiopian } from "@/lib/ethcal";
import { pick, useI18n } from "@/lib/i18n";

type Receipt = { id: number; receipt_no: string; form_type: string; report_date: string; version: number;
  is_current: boolean; status: string; submitted_at: string; is_late: boolean; content_hash: string };
type Correction = { id: number; submission: number; receipt_no: string; status: string; reason: string;
  requested_at: string; decision_note: string; new_receipt_no: string | null };

export default function ReceiptsPage() {
  return <RequireRole roles={["officer"]}><Receipts /></RequireRole>;
}

function Receipts() {
  const { t, lang } = useI18n();
  const [rows, setRows] = useState<Receipt[]>([]);
  const [corr, setCorr] = useState<Correction[]>([]);
  const [asking, setAsking] = useState<Receipt | null>(null);
  const [fixing, setFixing] = useState<Correction | null>(null);
  const [msg, setMsg] = useState<string | null>(null);

  const load = useCallback(() => {
    api<Receipt[]>("/api/submissions/mine/").then(setRows).catch(() => {});
    api<Correction[]>("/api/corrections/mine/").then(setCorr).catch(() => {});
  }, []);
  useEffect(load, [load]);

  return (
    <div className="space-y-6">
      <h1>{t("nav_receipts")}</h1>
      {msg && <p className="rounded bg-blue-50 p-3 text-sm">{msg}</p>}
      <div className="card overflow-x-auto p-0">
        <table className="tbl">
          <thead><tr><th>{t("receipt")}</th><th>{t("report_date")}</th><th>{t("status")}</th><th>{t("version")}</th><th /></tr></thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id} className={r.is_current ? "" : "text-slate-400"}>
                <td className="font-mono">{r.receipt_no}</td>
                <td>{r.report_date}<br /><span className="text-xs text-slate-500">{formatEthiopian(r.report_date, lang)}</span></td>
                <td>{r.is_late ? <span className="badge bg-amber-100 text-amber-900">⏱ {t("late")}</span>
                  : <span className="badge bg-green-100 text-green-900">✔ {t("on_time")}</span>}
                  {!r.is_current && <span className="ml-1 text-xs">({r.status})</span>}</td>
                <td>v{r.version}</td>
                <td className="text-right">{r.is_current && (
                  <button className="btn-secondary" onClick={() => setAsking(r)}>{t("request_correction")}</button>)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <h2>{t("nav_corrections")}</h2>
      <div className="card overflow-x-auto p-0">
        <table className="tbl">
          <thead><tr><th>{t("receipt")}</th><th>{t("reason")}</th><th>{t("status")}</th><th /></tr></thead>
          <tbody>
            {corr.length === 0 && <tr><td colSpan={4} className="text-slate-500">{t("none")}</td></tr>}
            {corr.map((c) => (
              <tr key={c.id}>
                <td className="font-mono">{c.receipt_no}{c.new_receipt_no && <> → {c.new_receipt_no}</>}</td>
                <td className="max-w-sm">{c.reason}{c.decision_note && <p className="text-xs text-slate-500">{c.decision_note}</p>}</td>
                <td>{c.status}</td>
                <td className="text-right">{c.status === "REOPENED" && (
                  <button className="btn-primary" onClick={() => setFixing(c)}>{t("enter_corrected")}</button>)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {asking && (
        <Modal onClose={() => setAsking(null)}>
          <CorrectionRequest receipt={asking} onDone={(m) => { setAsking(null); setMsg(m); load(); }} />
        </Modal>
      )}
      {fixing && (
        <Modal onClose={() => setFixing(null)}>
          <ProposeValues corr={fixing} formType={rows.find((r) => r.id === fixing.submission)?.form_type || "DAILY"}
            onDone={(m) => { setFixing(null); setMsg(m); load(); }} />
        </Modal>
      )}
    </div>
  );
}

function Modal({ children, onClose }: { children: React.ReactNode; onClose: () => void }) {
  return (
    <div className="fixed inset-0 z-40 grid place-items-center bg-black/40 p-4" onClick={onClose}>
      <div className="card max-h-[90vh] w-full max-w-lg overflow-y-auto" onClick={(e) => e.stopPropagation()}>{children}</div>
    </div>
  );
}

function CorrectionRequest({ receipt, onDone }: { receipt: Receipt; onDone: (m: string) => void }) {
  const { t } = useI18n();
  const [reason, setReason] = useState("");
  const [err, setErr] = useState("");
  return (
    <form className="space-y-3" onSubmit={async (e) => {
      e.preventDefault();
      try { await api(`/api/submissions/${receipt.id}/corrections/`, { body: { reason } }); onDone("✔"); }
      catch (x) { setErr(x instanceof ApiError ? x.body?.detail : t("error")); }
    }}>
      <h2>{t("request_correction")} – {receipt.receipt_no}</h2>
      <label className="label" htmlFor="reason">{t("reason")}</label>
      <textarea id="reason" className="input" rows={4} minLength={10} required value={reason} onChange={(e) => setReason(e.target.value)} />
      {err && <p className="text-sm text-red-700">{err}</p>}
      <button className="btn-primary">{t("send")}</button>
    </form>
  );
}

function ProposeValues({ corr, formType, onDone }: { corr: Correction; formType: string; onDone: (m: string) => void }) {
  const { t, lang } = useI18n();
  const [inds, setInds] = useState<any[]>([]);
  const [values, setValues] = useState<Record<string, string>>({});
  const [err, setErr] = useState("");
  useEffect(() => { api(`/api/forms/?form_type=${formType}`).then((f) => setInds(f.indicators)); }, [formType]);
  return (
    <form className="space-y-3" onSubmit={async (e) => {
      e.preventDefault();
      try { await api(`/api/corrections/${corr.id}/propose/`, { body: { values } }); onDone("✔"); }
      catch (x) { setErr(x instanceof ApiError ? JSON.stringify(x.body?.errors || x.body?.detail) : t("error")); }
    }}>
      <h2>{t("enter_corrected")} – {corr.receipt_no}</h2>
      {inds.map((i) => (
        <div key={i.id}>
          <label className="label" htmlFor={`c${i.id}`}>{pick({ so: i.name_so, am: i.name_am, en: i.name_en }, lang)} ({i.unit}){i.required && " *"}</label>
          <input id={`c${i.id}`} className="input" inputMode="decimal" value={values[i.id] ?? ""}
            onChange={(e) => setValues({ ...values, [i.id]: e.target.value })} />
        </div>
      ))}
      {err && <p className="text-sm text-red-700">{err}</p>}
      <button className="btn-primary">{t("send")}</button>
    </form>
  );
}
