"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { PageTitle, PortalBadge, RequireAuth, RiskBadge, StatusBadge, scoreColor } from "@/components/ui";
import { usePrefs } from "@/components/Providers";
import { api, inr, type Application, type Portal, type Risk } from "@/lib/api";

type SortKey = "id" | "company_name" | "score" | "portal_code";

function Dashboard() {
  const { t } = usePrefs();
  const [apps, setApps] = useState<Application[]>([]);
  const [portals, setPortals] = useState<Portal[]>([]);
  const [portal, setPortal] = useState("");
  const [risk, setRisk] = useState("");
  const [status, setStatus] = useState("");
  const [q, setQ] = useState("");
  const [sort, setSort] = useState<{ key: SortKey; dir: 1 | -1 }>({ key: "id", dir: -1 });

  useEffect(() => {
    // Read filters from the URL once (avoids a Suspense boundary for useSearchParams).
    const p = new URLSearchParams(window.location.search);
    setRisk(p.get("risk") ?? "");
    setStatus(p.get("status") ?? "");
    setQ(p.get("q") ?? "");
    setPortal(p.get("portal") ?? "");
    api<Portal[]>("/portals").then(setPortals).catch(() => {});
    api<Application[]>("/compliance/applications").then(setApps).catch(() => {});
  }, []);

  const rows = useMemo(() => {
    const needle = q.toLowerCase();
    return apps
      .filter((a) => (!portal || a.portal_code === portal) && (!risk || a.risk === risk) && (!status || a.status === status))
      .filter((a) => !needle || [a.company_name, a.pan, a.tender_no ?? ""].some((s) => s.toLowerCase().includes(needle)))
      .sort((a, b) => {
        const x = a[sort.key], y = b[sort.key];
        const c = typeof x === "number" && typeof y === "number" ? x - y : String(x).localeCompare(String(y));
        return c * sort.dir;
      });
  }, [apps, portal, risk, status, q, sort]);

  const riskCounts = (["LOW", "MEDIUM", "HIGH"] as Risk[]).map((r) => [r, rows.filter((a) => a.risk === r).length] as const);
  const bins = [0, 25, 50, 75].map((lo) => [lo, rows.filter((a) => a.score >= lo && (lo === 75 ? a.score <= 100 : a.score < lo + 25)).length] as const);
  const maxBin = Math.max(1, ...bins.map(([, n]) => n));

  function exportCsv() {
    const head = ["id", "portal", "tender_no", "company", "pan", "score", "risk", "status", "recommendation", "linked_cluster"];
    const lines = rows.map((a) =>
      [a.id, a.portal_code, a.tender_no, a.company_name, a.pan, a.score, a.risk, a.status, a.recommendation, a.in_cluster ? "yes" : "no"]
        .map((v) => `"${String(v ?? "").replace(/"/g, '""')}"`)
        .join(","),
    );
    const blob = new Blob([[head.join(","), ...lines].join("\n")], { type: "text/csv" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "compliance-evaluations.csv";
    link.click();
    URL.revokeObjectURL(url);
  }

  const th = (key: SortKey, label: string) => (
    <th className="cursor-pointer px-3 py-2 text-left" onClick={() => setSort((s) => ({ key, dir: s.key === key ? (s.dir === 1 ? -1 : 1) : 1 }))}>
      {label} {sort.key === key ? (sort.dir === 1 ? "▲" : "▼") : ""}
    </th>
  );

  return (
    <div>
      <PageTitle title={t("nav_dashboard")} sub={`${rows.length} of ${apps.length} evaluations`} right={<button className="btn-ghost" onClick={exportCsv}>{t("export_csv")}</button>} />

      <div className="mb-6 grid gap-4 md:grid-cols-3">
        <div className="card md:col-span-1">
          <div className="label">{t("filters")}</div>
          <div className="space-y-2">
            <input className="input" placeholder={t("search_placeholder")} value={q} onChange={(e) => setQ(e.target.value)} />
            <select className="input" value={portal} onChange={(e) => setPortal(e.target.value)}>
              <option value="">{t("portal")}: {t("all")}</option>
              {portals.map((p) => <option key={p.code} value={p.code}>{p.code}: {p.name}</option>)}
            </select>
            <select className="input" value={risk} onChange={(e) => setRisk(e.target.value)}>
              <option value="">{t("risk")}: {t("all")}</option>
              <option>LOW</option><option>MEDIUM</option><option>HIGH</option>
            </select>
            <select className="input" value={status} onChange={(e) => setStatus(e.target.value)}>
              <option value="">{t("status")}: {t("all")}</option>
              <option>Pending</option><option>Clarification Requested</option><option>Qualified</option><option>Disqualified</option>
            </select>
          </div>
        </div>
        <div className="card">
          <div className="label">{t("risk_distribution")}</div>
          <div className="space-y-3 pt-2">
            {riskCounts.map(([r, n]) => (
              <div key={r} className="flex items-center gap-2 text-sm">
                <span className="w-16"><RiskBadge risk={r} /></span>
                <div className="h-3 flex-1 rounded bg-slate-100 dark:bg-slate-800">
                  <div className={`h-3 rounded ${r === "LOW" ? "bg-green-600" : r === "MEDIUM" ? "bg-amber-500" : "bg-red-600"}`} style={{ width: `${rows.length ? (n / rows.length) * 100 : 0}%` }} />
                </div>
                <span className="w-6 text-right font-semibold">{n}</span>
              </div>
            ))}
          </div>
        </div>
        <div className="card">
          <div className="label">{t("score_distribution")}</div>
          <svg viewBox="0 0 220 110" className="w-full">
            {bins.map(([lo, n], i) => {
              const h = (n / maxBin) * 70;
              return (
                <g key={lo}>
                  <rect x={10 + i * 52} y={80 - h} width={40} height={h} rx={3} fill={scoreColor(lo === 0 ? 10 : lo === 25 ? 30 : lo).stroke} />
                  <text x={30 + i * 52} y={76 - h} textAnchor="middle" fontSize="10" fill="currentColor">{n}</text>
                  <text x={30 + i * 52} y={96} textAnchor="middle" fontSize="9" fill="currentColor" opacity={0.6}>{lo}–{lo === 75 ? 100 : lo + 24}</text>
                </g>
              );
            })}
          </svg>
        </div>
      </div>

      <div className="card overflow-x-auto p-0">
        <table className="w-full text-sm">
          <thead className="bg-slate-100 text-xs uppercase text-slate-600 dark:bg-slate-800 dark:text-slate-300">
            <tr>
              {th("id", "#")}
              {th("portal_code", t("portal"))}
              {th("company_name", t("company"))}
              <th className="px-3 py-2 text-left">{t("tender")}</th>
              <th className="px-3 py-2 text-right">Quote</th>
              {th("score", t("score"))}
              <th className="px-3 py-2 text-left">{t("risk")}</th>
              <th className="px-3 py-2 text-left">{t("status")}</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200 dark:divide-slate-700">
            {rows.map((a) => (
              <tr key={a.id} className="hover:bg-slate-50 dark:hover:bg-slate-800/60">
                <td className="px-3 py-2 text-slate-500">{a.id}</td>
                <td className="px-3 py-2"><PortalBadge code={a.portal_code} /></td>
                <td className="px-3 py-2">
                  <Link href={`/dashboard/${a.id}`} className="font-semibold text-brand-700 hover:underline dark:text-brand-100">{a.company_name}</Link>
                  {a.in_cluster && <span className="ml-2 rounded bg-red-600 px-1.5 py-0.5 text-[10px] font-bold text-white">{t("linked")}</span>}
                  <div className="font-mono text-[11px] text-slate-500">{a.pan}</div>
                </td>
                <td className="px-3 py-2 text-xs">{a.tender_no}</td>
                <td className="px-3 py-2 text-right text-xs">{inr(a.quoted_price)}</td>
                <td className={`px-3 py-2 font-bold ${scoreColor(a.score).text}`}>{a.score}</td>
                <td className="px-3 py-2"><RiskBadge risk={a.risk} /></td>
                <td className="px-3 py-2"><StatusBadge status={a.status} /></td>
              </tr>
            ))}
          </tbody>
        </table>
        {rows.length === 0 && <p className="p-6 text-center text-sm text-slate-500">No evaluations match these filters.</p>}
      </div>
    </div>
  );
}

export default function DashboardPage() {
  return (
    <RequireAuth>
      <Dashboard />
    </RequireAuth>
  );
}
