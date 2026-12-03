"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { ErrorNote, PageTitle, PortalBadge } from "@/components/ui";
import { useAuth, usePrefs } from "@/components/Providers";
import { api, type HubStats } from "@/lib/api";

export default function HubPage() {
  const { t } = usePrefs();
  const { isOfficer, user } = useAuth();
  const [stats, setStats] = useState<HubStats | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => api<HubStats>("/hub/stats").then(setStats).catch((e: Error) => setError(e.message)), []);
  useEffect(() => {
    load();
  }, [load]);

  async function scan() {
    setBusy(true);
    setError(null);
    try {
      await api("/hub/collusion/scan", { method: "POST" });
      await load();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <PageTitle
        title={t("nav_hub")}
        sub="Every connected portal sends bids here. The hub sees all of them at once, which is how cross-portal cartels get caught."
        right={
          user ? (
            <button className="btn-primary" disabled={busy || !isOfficer} onClick={scan} title={isOfficer ? "" : t("officer_only")}>
              {busy ? t("scanning") : `🔍 ${t("run_scan")}`}
            </button>
          ) : (
            <Link href="/login" className="btn-primary">{t("login")}</Link>
          )
        }
      />
      <ErrorNote error={error} />

      {stats?.last_scan && (
        <div className="card mb-6 flex flex-wrap items-center gap-6 border-l-4 border-l-red-600">
          <div>
            <div className="label">{t("last_scan")}</div>
            <div className="text-sm">{new Date(stats.last_scan.at).toLocaleString()}</div>
          </div>
          <div><b className="text-2xl">{stats.last_scan.applications_scanned}</b> <span className="text-sm text-slate-500">bids scanned</span></div>
          <div><b className="text-2xl text-red-600">{stats.last_scan.clusters}</b> <span className="text-sm text-slate-500">cluster(s)</span></div>
          <div><b className="text-2xl">{stats.last_scan.flagged_applications}</b> <span className="text-sm text-slate-500">bids {t("flagged")}</span></div>
          <div className="flex gap-1">{stats.last_scan.portals_involved.map((p) => <PortalBadge key={p} code={p} />)}</div>
          <Link href="/hub/collusion" className="btn-ghost ml-auto">{t("nav_collusion")} →</Link>
        </div>
      )}

      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
        {stats?.portals.map((p) => {
          const total = Math.max(1, p.applications);
          return (
            <div key={p.code} className="card">
              <div className="flex items-center justify-between">
                <PortalBadge code={p.code} />
                {p.flagged > 0 && <span className="rounded bg-red-600 px-2 py-0.5 text-xs font-bold text-white">{p.flagged} {t("flagged")}</span>}
              </div>
              <div className="mt-2 font-bold">{p.name}</div>
              <div className="text-xs text-slate-500">{p.operator}</div>
              <div className="mt-3 flex gap-4 text-sm">
                <span><b>{p.tenders}</b> {t("tenders")}</span>
                <span><b>{p.applications}</b> {t("applications")}</span>
              </div>
              <div className="mt-3 flex h-3 overflow-hidden rounded bg-slate-100 dark:bg-slate-800" title="LOW / MEDIUM / HIGH">
                <div className="bg-green-600" style={{ width: `${(p.risk.LOW / total) * 100}%` }} />
                <div className="bg-amber-500" style={{ width: `${(p.risk.MEDIUM / total) * 100}%` }} />
                <div className="bg-red-600" style={{ width: `${(p.risk.HIGH / total) * 100}%` }} />
              </div>
              <div className="mt-1 text-[11px] text-slate-500">LOW {p.risk.LOW} · MEDIUM {p.risk.MEDIUM} · HIGH {p.risk.HIGH}</div>
              <Link href={`/dashboard?portal=${p.code}`} className="mt-3 inline-block text-xs text-brand-700 hover:underline dark:text-brand-100">View bids →</Link>
            </div>
          );
        })}
      </div>

      <div className="card mt-6 text-sm">
        <div className="label">Portal API</div>
        <p className="mb-2">Portals push bids with their own key:</p>
        <pre className="overflow-x-auto rounded bg-slate-900 p-3 text-xs text-slate-100">{`Invoke-RestMethod -Method Post http://localhost:8000/api/v1/hub/ingest \`
  -Headers @{ "X-Portal-Key" = "hry-demo-key" } -ContentType "application/json" \`
  -Body '{"tender_id":6,"company_name":"Test Co","pan":"AAACT1234R","gstin":"06AAACT1234R1Z5","declared_local_content_pct":55}'`}</pre>
      </div>
    </div>
  );
}
