"use client";
import { useCallback, useEffect, useState } from "react";

import { RequireRole, useSession } from "@/components/Session";
import { api, ApiError } from "@/lib/api";
import { useI18n } from "@/lib/i18n";

type Corr = { id: number; receipt_no: string; district: number; status: string; reason: string; requested_at: string;
  proposed_values: Record<string, string | null>; decision_note: string; new_receipt_no: string | null };

export default function CorrectionsPage() {
  return <RequireRole roles={["mayor", "deputy_mayor", "admin"]}><Corrections /></RequireRole>;
}

function Corrections() {
  const { t } = useI18n();
  const { user } = useSession();
  const [rows, setRows] = useState<Corr[]>([]);
  const [err, setErr] = useState("");
  const load = useCallback(() => { api<Corr[]>("/api/corrections/").then(setRows).catch(() => {}); }, []);
  useEffect(load, [load]);

  async function act(path: string, body?: any) {
    setErr("");
    try { await api(path, { method: "POST", body }); load(); }
    catch (x) { setErr(x instanceof ApiError ? x.body?.detail : t("error")); }
  }

  return (
    <div className="space-y-4">
      <h1>{t("nav_corrections")}</h1>
      <p className="text-sm text-slate-600">REQUESTED → REOPENED ({t("nav_admin")}) → PENDING_APPROVAL → APPROVED / REJECTED</p>
      {err && <p className="rounded bg-red-50 p-3 text-sm text-red-800">{err}</p>}
      <div className="card overflow-x-auto p-0">
        <table className="tbl">
          <thead><tr><th>{t("receipt")}</th><th>{t("reason")}</th><th>{t("status")}</th><th>{t("enter_corrected")}</th><th /></tr></thead>
          <tbody>
            {rows.length === 0 && <tr><td colSpan={5} className="text-slate-500">{t("none")}</td></tr>}
            {rows.map((c) => (
              <tr key={c.id}>
                <td className="font-mono text-xs">{c.receipt_no}{c.new_receipt_no && <> → {c.new_receipt_no}</>}</td>
                <td className="max-w-xs">{c.reason}</td>
                <td>{c.status}</td>
                <td className="text-xs">{Object.keys(c.proposed_values).length ? <code>{JSON.stringify(c.proposed_values)}</code> : "–"}</td>
                <td className="space-x-1 whitespace-nowrap">
                  {user?.role === "admin" && c.status === "REQUESTED" && (
                    <button className="btn-secondary" onClick={() => act(`/api/corrections/${c.id}/reopen/`)}>{t("reopen")}</button>)}
                  {user?.can_approve && c.status === "PENDING_APPROVAL" && (<>
                    <button className="btn-primary" onClick={() => act(`/api/corrections/${c.id}/decide/`, { approve: true })}>{t("approve")}</button>
                    <button className="btn-danger" onClick={() => {
                      const note = prompt(t("reason")) || "";
                      act(`/api/corrections/${c.id}/decide/`, { approve: false, note });
                    }}>{t("reject")}</button>
                  </>)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
