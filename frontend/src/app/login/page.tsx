"use client";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { useSession } from "@/components/Session";
import { api, ApiError, setCsrf } from "@/lib/api";
import { LANGS, useI18n } from "@/lib/i18n";

type Step = { stage: "password" } | { stage: "mfa"; enrolled: boolean; methods: string[]; qr?: string; uri?: string };

export default function LoginPage() {
  const { t, lang, setLang } = useI18n();
  const { reload } = useSession();
  const router = useRouter();
  const [step, setStep] = useState<Step>({ stage: "password" });
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [token, setToken] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (sessionStorage.getItem("jca.expired")) {
      sessionStorage.removeItem("jca.expired");
      setMsg(t("session_expired"));
    }
  }, [t]);

  async function run(fn: () => Promise<void>) {
    setBusy(true);
    setMsg(null);
    try { await fn(); } catch (e) {
      setMsg(e instanceof ApiError ? (e.body?.code === "server_unreachable" ? t("server_unreachable") : e.body?.detail || t("error")) : t("error"));
    } finally { setBusy(false); }
  }

  const submitPassword = (e: React.FormEvent) => {
    e.preventDefault();
    run(async () => {
      const r = await api("/api/auth/login/", { body: { username, password } });
      setPassword("");
      let next: Step = { stage: "mfa", enrolled: r.totp_enrolled, methods: r.methods };
      if (!r.totp_enrolled) {
        const s = await api("/api/auth/mfa/setup/", { method: "POST" });
        next = { ...next, qr: s.qr_svg_data_uri, uri: s.otpauth_uri };
      }
      setStep(next);
    });
  };

  const submitToken = (e: React.FormEvent) => {
    e.preventDefault();
    run(async () => {
      const r = await api("/api/auth/mfa/verify/", { body: { token } });
      setCsrf(r.csrfToken);
      await reload();
      router.replace(r.user.role === "officer" ? "/submit" : "/dashboard");
    });
  };

  return (
    <div className="mx-auto mt-10 max-w-md">
      <div className="mb-6 text-center">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src="/logo.png" alt="Maamulka Magaalada Jigjiga" width={120} height={120} className="mx-auto mb-4 h-28 w-28 drop-shadow-md" />
        <h1 className="text-xl">{t("office")}</h1>
        <p className="text-sm text-slate-600">{t("app_name")}</p>
      </div>
      <div className="card">
        <div className="mb-4 flex justify-end gap-2">
          {LANGS.map((l) => (
            <button key={l.code} type="button" onClick={() => setLang(l.code)}
              className={`text-xs ${lang === l.code ? "font-bold text-brand-700" : "text-slate-500"}`}>{l.label}</button>
          ))}
        </div>
        {msg && <p role="alert" className="mb-4 rounded-md bg-red-50 p-3 text-sm text-red-800">{msg}</p>}
        {step.stage === "password" ? (
          <form onSubmit={submitPassword} className="space-y-4">
            <div>
              <label className="label" htmlFor="u">{t("username")}</label>
              <input id="u" className="input" autoComplete="username" value={username} required
                onChange={(e) => setUsername(e.target.value)} />
            </div>
            <div>
              <label className="label" htmlFor="p">{t("password")}</label>
              <input id="p" type="password" className="input" autoComplete="current-password" value={password}
                required minLength={12} onChange={(e) => setPassword(e.target.value)} />
            </div>
            <button className="btn-primary w-full" disabled={busy}>{t("login")}</button>
          </form>
        ) : (
          <form onSubmit={submitToken} className="space-y-4">
            <h2>{t("mfa_title")}</h2>
            {step.qr && (
              <div className="text-center">
                <p className="mb-2 text-sm text-slate-600">{t("mfa_enrol")}</p>
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={step.qr} alt="QR" className="mx-auto h-48 w-48" />
                <details className="mt-2 text-xs text-slate-500"><summary>otpauth URI</summary>
                  <code className="break-all">{step.uri}</code></details>
              </div>
            )}
            <div>
              <label className="label" htmlFor="otp">{t("mfa_code")}</label>
              <input id="otp" className="input text-center text-lg tracking-widest" inputMode="numeric"
                autoComplete="one-time-code" pattern="[0-9]{6,8}" maxLength={8} value={token} required autoFocus
                onChange={(e) => setToken(e.target.value.replace(/\D/g, ""))} />
            </div>
            <button className="btn-primary w-full" disabled={busy}>{t("verify")}</button>
            {step.methods.includes("email") && step.enrolled && (
              <button type="button" className="btn-secondary w-full" disabled={busy}
                onClick={() => run(async () => { await api("/api/auth/mfa/email/", { method: "POST" }); })}>
                {t("mfa_email")}
              </button>
            )}
          </form>
        )}
      </div>
    </div>
  );
}
