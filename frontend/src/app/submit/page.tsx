"use client";
import { useCallback, useEffect, useMemo, useState } from "react";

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
  indicators: Indicator[]; backfill_days: number };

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
  const [file, setFile] = useState<File | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [result, setResult] = useState<{ receipt: any; warnings: string[] } | null>(null);
  const [msg, setMsg] = useState<{ kind: "error" | "info"; text: string } | null>(null);
  const [drafts, setDrafts] = useState<Draft[]>([]);
  const [uuid, setUuid] = useState(newUuid());
  const [busy, setBusy] = useState(false);

  const refreshDrafts = useCallback(() => listDrafts().then(setDrafts).catch(() => setDrafts([])), []);

  useEffect(() => {
    setForm(null);
    api<Form>(`/api/forms/?form_type=${formType}`).then(setForm).catch(() => setMsg({ kind: "error", text: t("error") }));
  }, [formType, t]);
  useEffect(() => { refreshDrafts(); }, [refreshDrafts]);

  const grouped = useMemo(() => {
    const g = new Map<string, { name: string; items: Indicator[] }>();
    for (const i of form?.indicators || []) {
      const k = i.sector.code;
      if (!g.has(k)) g.set(k, { name: pick({ so: i.sector.name_so, am: i.sector.name_am, en: i.sector.name_en }, lang), items: [] });
      g.get(k)!.items.push(i);
    }
    return [...g.values()];
  }, [form, lang]);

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
    setErrors(e);
    return Object.keys(e).length === 0;
  }

  const draft = (): Draft => ({ client_uuid: uuid, form_type: formType, report_date: date, values, comments, challenges,
    saved_at: new Date().toISOString() });

  async function send(d: Draft, attachment?: File | null) {
    const payload = { form_type: d.form_type, report_date: d.report_date, values: d.values, comments: d.comments,
      challenges: d.challenges, client_uuid: d.client_uuid };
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
          <h1>{t("nav_submit")}</h1>
          <p className="text-sm text-slate-600">{t("district")}: <b>{pick(user?.district?.name as any, lang)}</b></p>
        </div>
        <div className="flex gap-1 rounded-lg bg-slate-200 p-1" role="tablist">
          {FORMS.map(([code, key]) => (
            <button key={code} type="button" role="tab" aria-selected={formType === code}
              className={`rounded-md px-3 py-1.5 text-sm ${formType === code ? "bg-white font-semibold shadow" : "text-slate-600"}`}
              onClick={() => setFormType(code)}>{t(key)}</button>
          ))}
        </div>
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

      {!form ? <p className="text-slate-500">{t("loading")}</p> : grouped.map((g) => (
        <fieldset key={g.name} className="card">
          <legend className="px-1 text-base font-semibold text-brand-900">{g.name}</legend>
          <div className="grid gap-4 sm:grid-cols-2">
            {g.items.map((i) => (
              <div key={i.id}>
                <label className="label" htmlFor={`v${i.id}`}>
                  {pick({ so: i.name_so, am: i.name_am, en: i.name_en }, lang)}{" "}
                  <span className="font-normal text-slate-500">({i.unit})</span>
                  {i.required && <span className="ml-1 text-red-600" title={t("required")}>*</span>}
                </label>
                <input id={`v${i.id}`} className={`input ${errors[i.id] ? "border-red-500" : ""}`} inputMode="decimal"
                  value={values[i.id] ?? ""} aria-invalid={!!errors[i.id]}
                  onChange={(e) => setValues({ ...values, [i.id]: e.target.value.replace(",", ".") })} />
                {errors[i.id] && <p className="mt-1 text-xs text-red-700">{errors[i.id]}</p>}
              </div>
            ))}
          </div>
        </fieldset>
      ))}

      <div className="card grid gap-4 sm:grid-cols-2">
        <div>
          <label className="label" htmlFor="comments">{t("comments")}</label>
          <textarea id="comments" className="input" rows={3} maxLength={5000} value={comments} onChange={(e) => setComments(e.target.value)} />
        </div>
        <div>
          <label className="label" htmlFor="challenges">{t("challenges")}</label>
          <textarea id="challenges" className="input" rows={3} maxLength={5000} value={challenges} onChange={(e) => setChallenges(e.target.value)} />
        </div>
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
