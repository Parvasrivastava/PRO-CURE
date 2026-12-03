"use client";

import Link from "next/link";
import type { ReactNode } from "react";
import type { Risk, Role, Severity } from "@/lib/api";
import { useAuth, usePrefs } from "./Providers";

/** Score colours use the SAME thresholds as the backend risk bands: >=75 LOW, 50-74 MEDIUM, <50 HIGH. */
export function scoreColor(score: number) {
  if (score >= 75) return { stroke: "#16a34a", text: "text-green-700 dark:text-green-400" };
  if (score >= 50) return { stroke: "#d97706", text: "text-amber-700 dark:text-amber-400" };
  return { stroke: "#dc2626", text: "text-red-700 dark:text-red-400" };
}

const RISK_STYLE: Record<Risk, string> = {
  LOW: "bg-green-50 text-green-800 ring-green-600/25 dark:bg-green-400/10 dark:text-green-300 dark:ring-green-400/30",
  MEDIUM: "bg-amber-50 text-amber-800 ring-amber-600/25 dark:bg-amber-400/10 dark:text-amber-300 dark:ring-amber-400/30",
  HIGH: "bg-red-50 text-red-800 ring-red-600/25 dark:bg-red-500/10 dark:text-red-300 dark:ring-red-400/40 dark:shadow-[0_0_12px_-2px_rgba(248,113,113,0.5)]",
};

export function RiskBadge({ risk }: { risk: Risk }) {
  return <span className={`rounded-md px-2 py-0.5 font-mono text-[11px] font-bold tracking-wider ring-1 ring-inset ${RISK_STYLE[risk]}`}>{risk}</span>;
}

const SEV_STYLE: Record<Severity, string> = {
  INFO: "bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300",
  CURABLE: "bg-sky-100 text-sky-800 dark:bg-sky-900/40 dark:text-sky-300",
  MAJOR: "bg-amber-100 text-amber-800 dark:bg-amber-900/40 dark:text-amber-300",
  CRITICAL: "bg-red-100 text-red-800 dark:bg-red-900/40 dark:text-red-300",
};

export function SeverityPill({ severity, deduction }: { severity: Severity; deduction?: number }) {
  return (
    <span className={`rounded-md px-2 py-0.5 font-mono text-[10px] font-bold tracking-wider ${SEV_STYLE[severity]}`}>
      {severity}
      {deduction ? ` −${deduction}` : ""}
    </span>
  );
}

export const PORTAL_COLORS: Record<string, string> = {
  GEM: "#1f4fb8",
  CPPP: "#7c3aed",
  IREPS: "#0f766e",
  HRY: "#b45309",
  CPCL: "#be185d",
  ODISHA: "#4d7c0f",
};

export function PortalBadge({ code }: { code: string }) {
  const c = PORTAL_COLORS[code] ?? "#475569";
  return (
    <span
      className="rounded px-1.5 py-0.5 font-mono text-[10px] font-bold tracking-wider text-white shadow-sm"
      style={{ backgroundColor: c, boxShadow: `0 0 0 1px ${c}, 0 2px 8px -2px ${c}` }}
      title={code}
    >
      {code}
    </span>
  );
}

export function StatusBadge({ status }: { status: string }) {
  const style =
    status === "Qualified"
      ? "text-green-700 dark:text-green-400"
      : status === "Disqualified"
        ? "text-red-700 dark:text-red-400"
        : status === "Clarification Requested"
          ? "text-sky-700 dark:text-sky-400"
          : "text-slate-600 dark:text-slate-300";
  return <span className={`text-xs font-semibold ${style}`}>{status}</span>;
}

export function ScoreRing({ score, size = 120 }: { score: number; size?: number }) {
  const r = (size - 14) / 2;
  const c = 2 * Math.PI * r;
  const { stroke, text } = scoreColor(score);
  return (
    <div className="relative inline-flex items-center justify-center" style={{ width: size, height: size }}>
      <svg width={size} height={size} className="-rotate-90">
        <circle cx={size / 2} cy={size / 2} r={r} stroke="currentColor" className="text-slate-200 dark:text-slate-700" strokeWidth="10" fill="none" />
        <circle
          cx={size / 2}
          cy={size / 2}
          r={r}
          stroke={stroke}
          strokeWidth="10"
          fill="none"
          strokeLinecap="round"
          strokeDasharray={c}
          strokeDashoffset={c * (1 - score / 100)}
          style={{ filter: `drop-shadow(0 0 6px ${stroke}88)`, transition: "stroke-dashoffset 0.8s ease" }}
        />
      </svg>
      <span className={`absolute font-mono text-3xl font-bold tabular-nums ${text}`} style={{ textShadow: `0 0 18px ${stroke}55` }}>{score}</span>
    </div>
  );
}

export function PageTitle({ title, sub, right }: { title: string; sub?: string; right?: ReactNode }) {
  return (
    <div className="mb-8 flex flex-wrap items-end justify-between gap-3 border-b border-slate-200 pb-5 dark:border-cyan-300/10">
      <div className="relative pl-4">
        <span className="absolute inset-y-1 left-0 w-1 rounded-full bg-gradient-to-b from-saffron via-white to-india-green ring-1 ring-slate-200 dark:ring-0" />
        <h1 className="text-3xl font-bold text-brand-900 dark:text-white">{title}</h1>
        {sub && <p className="mt-1 max-w-3xl text-sm text-slate-600 dark:text-slate-400">{sub}</p>}
      </div>
      {right}
    </div>
  );
}

export function RequireAuth({ children, roles = ["Procurement Officer", "Auditor"] }: { children: ReactNode; roles?: Role[] }) {
  const { user, ready } = useAuth();
  const { t } = usePrefs();
  if (!ready) return <p className="p-8 text-slate-500">Loading…</p>;
  if (!user)
    return (
      <div className="card mx-auto mt-10 max-w-md text-center">
        <p className="mb-4">{t("login_required")}</p>
        <Link href="/login" className="btn-primary">
          {t("login")}
        </Link>
      </div>
    );
  if (!roles.includes(user.role)) return <div className="card mx-auto mt-10 max-w-md text-center">{t("officer_only")}</div>;
  return <>{children}</>;
}

export function AiBadge({ mode, model }: { mode: string | null | undefined; model?: string }) {
  if (!mode) return null;
  return mode === "gemini" ? (
    <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-100 px-2 py-0.5 text-[11px] font-bold text-emerald-800 dark:bg-emerald-500/15 dark:text-emerald-300" title={model}>
      <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" /> Gemini AI
    </span>
  ) : (
    <span className="inline-flex items-center gap-1.5 rounded-full bg-slate-200 px-2 py-0.5 text-[11px] font-bold text-slate-700 dark:bg-slate-700 dark:text-slate-200" title="Deterministic offline fallback">
      <span className="h-1.5 w-1.5 rounded-full bg-amber-500" /> AI offline (mock)
    </span>
  );
}

export function ErrorNote({ error }: { error: string | null }) {
  if (!error) return null;
  return <p role="alert" className="rounded-lg border-l-4 border-red-500 bg-red-50 p-3 text-sm text-red-700 dark:bg-red-500/10 dark:text-red-300">{error}</p>;
}
