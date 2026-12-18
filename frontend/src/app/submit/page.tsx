"use client";
import { useCallback, useEffect, useMemo, useState } from "react";

import { DailySummary, IncidentRegister, ReportSections, type Incident, type ReportSector } from "@/components/DailyReport";
import { RequireRole, useSession } from "@/components/Session";
import { api, ApiError } from "@/lib/api";
import { formatEthiopian, todayEAT } from "@/lib/ethcal";
import { pick, useI18n, type Key } from "@/lib/i18n";
import { deleteDraft, listDrafts, newUuid, saveDraft, type Draft } from "@/lib/offline";

type Indicator = {
  id: number; code: string; unit: string; required: boolean; min_value: string | null; max_value: string | null;
  name_so: string; name_am: string; name_en: string;
  sector: { code: string; name_so: string; name_am: string; name_en: string };
};
type Form = { form_type: string; slot: string; deadline: string; already_submitted: boolean; receipt_no: string | null;
  indicators: Indicator[]; backfill_days: number; sectors: ReportSector[]; available_forms: string[]; prepared_by: string };

const FORMS: [string, Key][] = [["DAILY", "form_daily"], ["WEEKLY", "form_weekly"], ["MONTHLY", "form_monthly"]];

export default function SubmitPage() {
  return <RequireRole roles={["officer"]}><SubmitForm /></RequireRole>;
}

function SubmitForm() {
  const { t, lang } = useI18n();
  const { user } = useSession();
  const [formType, setFormType] = useState("DAILY");
  const [form, setForm] = useState<Form | null>(null);
  const [date, setDate] = useState(todayEAT());
  const [values, setValues] = useState<Record<string, string>>({});
  const [comments, setComments] = useState("");
  const [challenges, setChallenges] = useState("");
  const [remarks, setRemarks] = useState<Record<string, string>>({});
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [preparedBy, setPreparedBy] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [result, setResult] = useState<{ receipt: any; warnings: string[] } | null>(null);
  const [msg, setMsg] = useState<{ kind: "error" | "info"; text: string } | null>(null);
  const [drafts, setDrafts] = useState<Draft[]>([]);
  const [uuid, setUuid] = useState(newUuid());
  const [busy, setBusy] = useState(false);

  const refreshDrafts = useCallback(() => listDrafts().then(setDrafts).catch(() => setDrafts([])), []);

  useEffect(() => { setForm(null); }, [formType]);
  useEffect(() => {
    // Re-read when the date changes: the "Daily target" column depends on the day.
    api<Form>(`/api/forms/?form_type=${formType}&date=${date}`).then((f) => {
      setForm(f);
      setPreparedBy((p) => p || f.prepared_by || "");
    }).catch(() => setMsg({ kind: "error", text: t("error") }));
  }, [formType, date, t]);
  useEffect(() => { refreshDrafts(); }, [refreshDrafts]);

  const minDate = useMemo(() => {
    const d = new Date(todayEAT());
    d.setDate(d.getDate() - (form?.backfill_days ?? 7));
    return d.toISOString().slice(0, 10);
  }, [form]);

  function validate() {
    const e: Record<string, string> = {};
    for (const i of form?.indicators || []) {
      const v = values[i.id]?.trim();
      if (!v) { if (i.required) e[i.id] = t("required"); continue; }
      const n = Number(v);
      if (Number.isNaN(n)) e[i.id] = "#";
      else if ((i.min_value !== null && n < Number(i.min_value)) || (i.max_value !== null && n > Number(i.max_value)))
        e[i.id] = `${i.min_value ?? "-∞"} – ${i.max_value ?? "∞"}`;
    }
    incidents.forEach((row, k) => {
      const used = Object.entries(row).some(([f, v]) => f !== "status" && v.trim());
      if (used && !row.type.trim()) e[`incidents.${k}.type`] = t("required");
    });
    setErrors(e);
    if (Object.keys(e).length) setMsg({ kind: "error", text: `${t("required")}: ${Object.keys(e).length}` });
    return Object.keys(e).length === 0;
  }

  const draft = (): Draft => {
    // Emergency counts left empty mean "none today".
    const filled = { ...values };
    for (const s of form?.sectors || []) {
      if (s.layout !== "MATRIX") continue;
      for (const i of s.indicators) if (!i.required && !filled[i.id]?.trim()) filled[i.id] = "0";
    }
    return { client_uuid: uuid, form_type: formType, report_date: date, values: filled, comments, challenges,
      details: { remarks, incidents, prepared_by: preparedBy }, saved_at: new Date().toISOString() };
  };

  async function send(d: Draft, attachment?: File | null) {
    const payload = { form_type: d.form_type, report_date: d.report_date, values: d.values, comments: d.comments,
      challenges: d.challenges, details: d.details, client_uuid: d.client_uuid };
    if (attachment) {
      const fd = new FormData();
      fd.append("payload", JSON.stringify(payload));
      fd.append("attachment", attachment);
      return api("/api/submissions/", { form: fd });
    }
    return api("/api/submissions/", { body: payload });
  }

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setMsg(null);
    if (!validate() || !confirm(t("confirm_submit"))) return;
    setBusy(true);
    const d = draft();
    try {
      const r = await send(d, file);
      await deleteDraft(d.client_uuid).catch(() => {});
      setResult(r);
      setValues({}); setComments(""); setChallenges(""); setFile(null); setUuid(newUuid());
      setRemarks({}); setIncidents([]);
      refreshDrafts();
    } catch (err) {
      if (err instanceof ApiError) {
        setErrors(err.body?.errors || {});
        setMsg({ kind: "error", text: err.body?.detail || t("error") });
      } else {
        await saveDraft(d);  // network failure → keep it encrypted on the device
        refreshDrafts();
        setMsg({ kind: "info", text: t("offline") });
      }
    } finally { setBusy(false); }
  }

  async function syncAll() {
    for (const d of drafts) {
      try { await send(d); await deleteDraft(d.client_uuid); } catch (err) {
        if (err instanceof ApiError && err.status === 409) await deleteDraft(d.client_uuid);
        else if (!(err instanceof ApiError)) break; // still offline
      }
    }
    refreshDrafts();
  }

  useEffect(() => {
    const on = () => { if (drafts.length) syncAll(); };
    window.addEventListener("online", on);
    return () => window.removeEventListener("online", on);
  });

  if (result) {
    const r = result.receipt;
    return (
      <div className="card mx-auto max-w-xl text-center">
        <p className="mb-2 text-4xl" aria-hidden>✔</p>
        <h1 className="mb-2">{t("receipt_ok")}</h1>
        <p className="font-mono text-xl text-brand-700">{r.receipt_no}</p>
        <dl className="mt-4 grid grid-cols-2 gap-2 text-left text-sm">
          <dt className="text-slate-500">{t("report_date")}</dt><dd>{r.report_date} · {formatEthiopian(r.report_date, lang)}</dd>
          <dt className="text-slate-500">{t("status")}</dt><dd>{r.is_late ? t("late") : t("on_time")}</dd>
          <dt className="text-slate-500">SHA-256</dt><dd className="break-all font-mono text-xs">{r.content_hash}</dd>
        </dl>
        {result.warnings.map((w) => <p key={w} className="mt-3 rounded bg-amber-50 p-2 text-sm text-amber-900">⚠ {w}</p>)}
        <button className="btn-primary mt-6" onClick={() => setResult(null)}>OK</button>
      </div>
    );
  }

  return (
    <form onSubmit={onSubmit} className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">{t("office")}</p>
          <h1>{formType === "DAILY" ? t("rep_title") : t("nav_submit")}</h1>
          <p className="text-sm text-slate-600">{t("district")}: <b>{pick(user?.district?.name as any, lang)}</b></p>
        </div>
        {(form?.available_forms?.length ?? 0) > 1 && <div className="flex gap-1 rounded-lg bg-slate-200 p-1" role="tablist">
          {FORMS.filter(([code]) => form!.available_forms.includes(code)).map(([code, key]) => (
            <button key={code} type="button" role="tab" aria-selected={formType === code}
              className={`rounded-md px-3 py-1.5 text-sm ${formType === code ? "bg-white font-semibold shadow" : "text-slate-600"}`}
              onClick={() => setFormType(code)}>{t(key)}</button>
          ))}
        </div>}
      </div>

      {drafts.length > 0 && (
        <div className="flex items-center justify-between rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm">
          <span>{t("pending_sync")}: <b>{drafts.length}</b></span>
          <button type="button" className="btn-secondary" onClick={syncAll}>{t("sync_now")}</button>
        </div>
      )}
      {msg && <p role="alert" className={`rounded-md p-3 text-sm ${msg.kind === "error" ? "bg-red-50 text-red-800" : "bg-blue-50 text-blue-900"}`}>{msg.text}</p>}

      <div className="card grid gap-4 sm:grid-cols-3">
        <div>
          <label className="label" htmlFor="date">{t("report_date")}</label>
          <input id="date" type="date" className="input" value={date} min={minDate} max={todayEAT()}
            onChange={(e) => setDate(e.target.value)} required />
          <p className="mt-1 text-xs text-slate-500">{formatEthiopian(date, lang)}</p>
        </div>
        <div>
          <span className="label">{t("deadline")}</span>
          <p className="text-sm">{form ? new Date(form.deadline).toLocaleString("en-GB", { timeZone: "Africa/Addis_Ababa" }) + " EAT" : "…"}</p>
        </div>
        <div>
          <span className="label">{t("status")}</span>
          {form?.already_submitted && date === todayEAT()
            ? <p className="text-sm text-green-700">✔ {t("already_submitted")} ({form.receipt_no})</p>
            : <p className="text-sm text-slate-600">—</p>}
        </div>
      </div>

      {!form ? <p className="text-slate-500">{t("loading")}</p> : (
        <>
          <ReportSections sectors={form.sectors} values={values} remarks={remarks} errors={errors}
            onValue={(id, v) => setValues((x) => ({ ...x, [id]: v }))}
            onRemark={(k, v) => setRemarks((x) => ({ ...x, [k]: v }))} />
          {formType === "DAILY" && (
            <>
              <IncidentRegister n={form.sectors.length + 1} incidents={incidents} onChange={setIncidents} errors={errors} />
              <DailySummary n={form.sectors.length + 2} sectors={form.sectors} values={values}
                critical={challenges} onCritical={setChallenges} />
            </>
          )}
          <section className="card">
            <h2 className="mb-3">{formType === "DAILY" ? `${form.sectors.length + 3}. ` : ""}{t("appr_title")}</h2>
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label className="label" htmlFor="prepared">{t("appr_prepared")} – {t("appr_name")}</label>
                <input id="prepared" className="input" maxLength={120} value={preparedBy} onChange={(e) => setPreparedBy(e.target.value)} />
              </div>
              <div>
                <span className="label">{t("appr_signature")}</span>
                <p className="text-sm text-slate-600">{t("appr_esign_pending")}</p>
              </div>
            </div>
          </section>
        </>
      )}

      <div className="card grid gap-4 sm:grid-cols-2">
        <div className={formType === "DAILY" ? "sm:col-span-2" : ""}>
          <label className="label" htmlFor="comments">{t(formType === "DAILY" ? "extra_comments" : "comments")}</label>
          <textarea id="comments" className="input" rows={3} maxLength={5000} value={comments} onChange={(e) => setComments(e.target.value)} />
        </div>
        {formType !== "DAILY" && (
          <div>
            <label className="label" htmlFor="challenges">{t("challenges")}</label>
            <textarea id="challenges" className="input" rows={3} maxLength={5000} value={challenges} onChange={(e) => setChallenges(e.target.value)} />
          </div>
        )}
        <div className="sm:col-span-2">
          <label className="label" htmlFor="file">{t("attachment")}</label>
          <input id="file" type="file" accept="application/pdf,image/jpeg,image/png" className="text-sm"
            onChange={(e) => {
              const f = e.target.files?.[0] || null;
              if (f && f.size > 5 * 1024 * 1024) { setMsg({ kind: "error", text: "> 5 MB" }); e.target.value = ""; return; }
              setFile(f);
            }} />
        </div>
      </div>

      <div className="flex justify-end gap-3">
        <button type="button" className="btn-secondary" onClick={async () => { await saveDraft(draft()); refreshDrafts(); }}>
          {t("save_draft")}
        </button>
        <button className="btn-primary" disabled={busy || !form}>{t("submit")}</button>
      </div>
    </form>
  );
}
