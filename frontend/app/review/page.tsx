"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { DocumentViewer } from "@/components/DocumentViewer";
import { FindingReview } from "@/components/FindingReview";
import { VerdictPanel } from "@/components/VerdictPanel";
import { ErrorNote, PageTitle, PortalBadge, RequireAuth, RiskBadge, StatusBadge, scoreColor } from "@/components/ui";
import { useAuth, usePrefs } from "@/components/Providers";
import { api, type ApplicationDetail, type ReviewItem } from "@/lib/api";

function Queue() {
  const { t } = usePrefs();
  const { isOfficer } = useAuth();
  const [items, setItems] = useState<ReviewItem[] | null>(null);
  const [selected, setSelected] = useState<number | null>(null);
  const [app, setApp] = useState<ApplicationDetail | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadQueue = useCallback(async () => {
    try {
      const q = await api<ReviewItem[]>("/review");
      setItems(q);
      return q;
    } catch (err) {
      setError((err as Error).message);
      return [];
    }
  }, []);

  useEffect(() => {
    const wanted = Number(new URLSearchParams(window.location.search).get("app")) || null;
    loadQueue().then((q) => setSelected(wanted ?? q[0]?.id ?? null));
  }, [loadQueue]);

  const loadApp = useCallback(async (id: number) => {
    try {
      setApp(await api<ApplicationDetail>(`/compliance/applications/${id}`));
    } catch (err) {
      setError((err as Error).message);
    }
  }, []);

  useEffect(() => {
    setApp(null);
    if (selected) loadApp(selected);
  }, [selected, loadApp]);

  const changed = () => {
    if (selected) loadApp(selected);
    loadQueue();
  };

  return (
    <div>
      <PageTitle title="Officer review queue" sub="Bids with a failed check, a critical finding or a low-confidence AI field. The AI only extracts and flags; you decide, and every decision goes into the audit chain." />
      <ErrorNote error={error} />
      {items && items.length === 0 && <div className="card text-center text-slate-500">Nothing is waiting for review.</div>}
      {items && items.length > 0 && (
        <div className="grid items-start gap-6 lg:grid-cols-[18rem_1fr]">
          <ul className="max-h-80 space-y-2 overflow-y-auto p-0.5 lg:max-h-[75vh] lg:pr-1">
            {items.map((a) => (
              <li key={a.id}>
                <button onClick={() => setSelected(a.id)} className={`card w-full p-3 text-left ${a.id === selected ? "ring-2 ring-brand-500" : ""}`}>
                  <div className="flex items-center justify-between gap-2">
                    <PortalBadge code={a.portal_code} />
                    <span className={`font-mono font-bold ${scoreColor(a.score).text}`}>{a.score}</span>
                  </div>
                  <div className="mt-1 text-sm font-semibold">{a.company_name}</div>
                  <div className="mt-1 flex flex-wrap gap-1">
                    {a.reasons.map((r) => <span key={r} className="rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-semibold text-amber-800 dark:bg-amber-900/40 dark:text-amber-300">{r}</span>)}
                  </div>
                  <div className="mt-1 text-[11px] text-slate-500">{a.open_findings} of {a.total_findings} findings open · {a.status}</div>
                </button>
              </li>
            ))}
          </ul>

          {!app ? <div className="card text-slate-500">Loading…</div> : (
            <div className="min-w-0 space-y-4">
              <div className="card flex flex-wrap items-center gap-3">
                <PortalBadge code={app.portal_code} />
                <div className="min-w-0 flex-1">
                  <Link href={`/dashboard/${app.id}`} className="font-bold hover:underline">{app.company_name}</Link>
                  <div className="text-xs text-slate-500">{app.tender.tender_no} · declared PAN {app.pan} · GSTIN {app.gstin} · local content {app.declared_local_content_pct ?? "—"}%</div>
                </div>
                <span className={`font-mono text-2xl font-bold ${scoreColor(app.score).text}`}>{app.score}</span>
                <RiskBadge risk={app.risk} />
                <StatusBadge status={app.status} />
              </div>

              <div className="card space-y-3">
                <h2 className="font-bold">Documents</h2>
                {app.documents.filter((d) => d.status !== "superseded").map((d) => <DocumentViewer key={d.id} doc={d} onChanged={changed} />)}
                {app.documents.length === 0 && <p className="text-sm text-slate-500">No PDF files for this bid; its documents were recorded as portal references.</p>}
              </div>

              <div className="card space-y-3">
                <h2 className="font-bold">{t("findings")}</h2>
                {app.findings.map((f) => <FindingReview key={f.id} finding={f} onChanged={changed} />)}
              </div>

              {isOfficer && <VerdictPanel appId={app.id} onChanged={changed} />}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

export default function ReviewPage() {
  return (
    <RequireAuth>
      <Queue />
    </RequireAuth>
  );
}
