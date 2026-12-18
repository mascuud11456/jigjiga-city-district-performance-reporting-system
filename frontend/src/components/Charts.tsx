"use client";
/*
 * Dashboard charts in plain SVG.
 * - Colour follows the district (by district number), never its rank, so a filter
 *   never repaints the survivors. Fixed categorical order, validated for colour-vision
 *   deficiency on adjacent pairs.
 * - Identity is never colour-alone: legend + direct end labels, hover tooltip, and a
 *   table view toggle.
 */
import { useMemo, useState } from "react";

import { BANDS, type Lang } from "@/lib/i18n";

/** Band badge: colour plus the band's name, so the band is never conveyed by colour alone. */
export function BandBadge({ band, color, lang }: { band: string; color: string; lang: Lang }) {
  return <span className="badge text-white" style={{ background: color }}>{BANDS[band]?.[lang] ?? band}</span>;
}

export const SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"];
export const colorFor = (districtNumber: number) => SERIES[(districtNumber - 1) % SERIES.length];

type Series = { id: string; name: string; color: string; values: (number | null)[] };

export function TrendChart({ labels, series, height = 260, yMax = 120, tableLabel }: {
  labels: string[]; series: Series[]; height?: number; yMax?: number; tableLabel: string;
}) {
  const [hover, setHover] = useState<number | null>(null);
  const [table, setTable] = useState(false);
  const W = 760, H = height, L = 36, R = 120, T = 12, B = 34;
  const x = (i: number) => L + (labels.length <= 1 ? 0 : (i * (W - L - R)) / (labels.length - 1));
  const y = (v: number) => T + (1 - Math.min(v, yMax) / yMax) * (H - T - B);
  const ends = useMemo(() => {
    const e = series.map((s) => {
      const lastIdx = s.values.map((v, i) => (v == null ? -1 : i)).reduce((a, b) => Math.max(a, b), -1);
      return { s, yy: lastIdx >= 0 ? y(s.values[lastIdx]!) : null };
    }).filter((e) => e.yy !== null) as { s: Series; yy: number }[];
    e.sort((a, b) => a.yy - b.yy);
    for (let i = 1; i < e.length; i++) if (e[i].yy - e[i - 1].yy < 13) e[i].yy = e[i - 1].yy + 13;
    return e;
  }, [series]); // eslint-disable-line react-hooks/exhaustive-deps

  if (table) {
    return (
      <div>
        <button className="mb-2 text-xs text-brand-700 underline" onClick={() => setTable(false)}>📈</button>
        <div className="overflow-x-auto"><table className="tbl">
          <thead><tr><th /> {labels.map((l) => <th key={l} className="num">{l}</th>)}</tr></thead>
          <tbody>{series.map((s) => (
            <tr key={s.id}><td>{s.name}</td>{s.values.map((v, i) => <td key={i} className="num">{v == null ? "–" : v.toFixed(2)}</td>)}</tr>
          ))}</tbody>
        </table></div>
      </div>
    );
  }
  return (
    <div>
      <div className="mb-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-700">
        {series.map((s) => (
          <span key={s.id} className="inline-flex items-center gap-1.5">
            <span className="inline-block h-0.5 w-4 rounded" style={{ background: s.color, height: 3 }} />{s.name}
          </span>
        ))}
        <button className="ml-auto text-brand-700 underline" onClick={() => setTable(true)}>{tableLabel}</button>
      </div>
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label="trend"
        onMouseLeave={() => setHover(null)}>
        {[0, 25, 50, 75, 100].map((g) => (
          <g key={g}>
            <line x1={L} x2={W - R} y1={y(g)} y2={y(g)} stroke="#e6e6e6" />
            <text x={L - 6} y={y(g) + 3} fontSize="10" textAnchor="end" fill="#666">{g}</text>
          </g>
        ))}
        {labels.map((l, i) => (
          <text key={l} x={x(i)} y={H - 12} fontSize="10" textAnchor={labels.length > 1 && i === 0 ? "start" : "middle"} fill="#666">{l.length > 16 ? l.slice(0, 15) + "…" : l}</text>
        ))}
        {hover !== null && <line x1={x(hover)} x2={x(hover)} y1={T} y2={H - B} stroke="#999" strokeDasharray="3 3" />}
        {series.map((s) => {
          const pts = s.values.map((v, i) => (v == null ? null : `${x(i)},${y(v)}`)).filter(Boolean);
          return (
            <g key={s.id}>
              <polyline points={pts.join(" ")} fill="none" stroke={s.color} strokeWidth={2} strokeLinejoin="round" />
              {s.values.map((v, i) => v == null ? null : (
                <circle key={i} cx={x(i)} cy={y(v)} r={hover === i ? 5 : 3.5} fill={s.color} stroke="#fff" strokeWidth={2} />
              ))}
            </g>
          );
        })}
        {ends.map(({ s, yy }) => (
          <text key={s.id} x={W - R + 8} y={yy + 3} fontSize="10" fill="#191919">{s.name.length > 18 ? s.name.slice(0, 17) + "…" : s.name}</text>
        ))}
        {labels.map((_, i) => (
          <rect key={i} x={x(i) - (W - L - R) / Math.max(labels.length - 1, 1) / 2} y={T} height={H - T - B}
            width={(W - L - R) / Math.max(labels.length - 1, 1)} fill="transparent" onMouseEnter={() => setHover(i)} />
        ))}
      </svg>
      {hover !== null && (
        <div className="mt-1 rounded-md border border-slate-200 bg-white p-2 text-xs shadow-sm">
          <b>{labels[hover]}</b>
          <div className="mt-1 grid grid-cols-2 gap-x-4 sm:grid-cols-3">
            {[...series].sort((a, b) => (b.values[hover] ?? -1) - (a.values[hover] ?? -1)).map((s) => (
              <span key={s.id} className="flex items-center gap-1.5">
                <span className="inline-block h-2 w-2 rounded-full" style={{ background: s.color }} />
                {s.name}: <b className="tabular-nums">{s.values[hover]?.toFixed(2) ?? "–"}</b>
              </span>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

/** Sequential single-hue (blue) scale for achievement % in a heat table; value always printed. */
const BLUES = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac"];
export function heat(v: number | null) {
  if (v == null) return { background: "#f5f5f5", color: "#666" };
  const idx = Math.max(0, Math.min(BLUES.length - 1, Math.floor((v / 120) * BLUES.length)));
  return { background: BLUES[idx], color: idx >= 3 ? "#fff" : "#191919" };
}

export function Bar({ value, max = 120, color = "#257de0" }: { value: number; max?: number; color?: string }) {
  return (
    <div className="h-2 w-full rounded bg-slate-100" aria-hidden>
      <div className="h-2 rounded" style={{ width: `${Math.min(100, (value / max) * 100)}%`, background: color }} />
    </div>
  );
}

/** Ring gauge for one score (0–100). The number and band name are printed, so colour is never alone. */
export function Ring({ value, color, size = 120, stroke = 12, track = "#e2e8f0", label, sub, light }: {
  value: number; color: string; size?: number; stroke?: number; track?: string; label?: string; sub?: string; light?: boolean;
}) {
  const r = (size - stroke) / 2, c = 2 * Math.PI * r;
  const pct = Math.max(0, Math.min(100, value));
  return (
    <div className="relative inline-grid place-items-center" style={{ width: size, height: size }}>
      <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} className="-rotate-90" aria-hidden>
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke={track} strokeWidth={stroke} />
        {pct > 0 && <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke={color} strokeWidth={stroke} strokeLinecap="round"
          strokeDasharray={`${(pct / 100) * c} ${c}`} style={{ transition: "stroke-dasharray .6s ease" }} />}
      </svg>
      <div className="absolute text-center leading-tight">
        <div className={`font-bold tabular-nums ${light ? "text-white" : "text-slate-900"}`} style={{ fontSize: size / 4.6 }}>
          {label ?? `${value.toFixed(1)}%`}</div>
        {sub && <div className={`text-[11px] ${light ? "text-blue-100" : "text-slate-500"}`}>{sub}</div>}
      </div>
    </div>
  );
}

/** Compact number for big totals (1.2M); the full value goes in the title attribute. */
export const compact = (n: number) =>
  Math.abs(n) >= 10000 ? new Intl.NumberFormat("en", { notation: "compact", maximumFractionDigits: 1 }).format(n)
    : n.toLocaleString("en-US", { maximumFractionDigits: 2 });

/** Horizontal bars, one per district, direct-labelled with the name and value (no legend needed). */
export function DistrictBars({ rows, unit }: { rows: { id: string; name: string; color: string; value: number | null }[]; unit?: string }) {
  const max = Math.max(1, ...rows.map((r) => r.value ?? 0));
  return (
    <ul className="space-y-1.5">
      {rows.map((r) => (
        <li key={r.id} className="grid grid-cols-[6.5rem_1fr_auto] items-center gap-2 text-xs"
          title={`${r.name}: ${r.value == null ? "–" : r.value.toLocaleString("en-US")} ${unit ?? ""}`}>
          <span className="truncate text-slate-600">{r.name}</span>
          <span className="h-2 rounded-full bg-slate-100">
            {r.value != null && r.value > 0 && (
              <span className="block h-2 rounded-full" style={{ width: `${Math.max(2, (r.value / max) * 100)}%`, background: r.color }} />
            )}
          </span>
          <span className="w-14 text-right font-medium tabular-nums text-slate-800">{r.value == null ? "–" : compact(r.value)}</span>
        </li>
      ))}
    </ul>
  );
}
