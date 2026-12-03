"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { ErrorNote, PortalBadge, RequireAuth, RiskBadge, ScoreRing, SeverityPill, StatusBadge } from "@/components/ui";
import { useAuth, usePrefs } from "@/components/Providers";
import { api, inr, type ApplicationDetail, type AuditEntry } from "@/lib/api";

interface AuditResp {
  entries: AuditEntry[];
  chain: { valid: boolean; checked: number; broken_at: number | null };
}

const CHECK_ICON = { pass: "✅", warn: "🟦", fail: "❌" } as const;

function Detail() {
  const { t } = usePrefs();
  const { isOfficer } = useAuth();
  const params = useParams<{ id: string }>();
  const id = params.id;
  const [app, setApp] = useState<ApplicationDetail | null>(null);
  const [audit, setAudit] = useState<AuditResp | null>(null);
  const [remarks, setRemarks] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [uploadName, setUploadName] = useState("Audited Balance Sheet");

  const load = useCallback(async () => {
    try {
      setApp(await api<ApplicationDetail>(`/compliance/applications/${id}`));
      setAudit(await api<AuditResp>(`/compliance/applications/${id}/audit`));
    } catch (err) {
      setError((err as Error).message);
    }
  }, [id]);

  useEffect(() => {
    load();
  }, [load]);

  async function verdict(v: string) {
    setError(null);
    try {
      await api(`/compliance/applications/${id}/verdict`, { method: "PATCH", body: JSON.stringify({ verdict: v, remarks }) });
      setRemarks("");
      await load();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  async function upload(file: File | undefined) {
    if (!file) return;
    setError(null);
    const fd = new FormData();
    fd.append("file", file);
    fd.append("name", uploadName);
    fd.append("signed", "true");
    try {
      await api(`/compliance/applications/${id}/documents`, { method: "POST", body: fd });
      await load();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  if (!app) return <div className="p-8"><ErrorNote error={error} />{!error && "Loading…"}</div>;

  const compliance = app.findings.filter((f) => f.source === "compliance");
  const cross = app.findings.filter((f) => f.source === "collusion");

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center gap-3">
        <Link href="/dashboard" className="no-print text-sm text-brand-700 hover:underline dark:text-brand-100">← {t("nav_dashboard")}</Link>
      </div>

      <div className="card flex flex-wrap items-center gap-6">
        <ScoreRing score={app.score} />
        <div className="min-w-64 flex-1">
          <div className="flex items-center gap-2"><PortalBadge code={app.portal_code} /><span className="text-xs text-slate-500">{app.tender.tender_no}</span></div>
          <h1 className="mt-1 text-2xl font-extrabold">{app.company_name}</h1>
          <p className="text-sm text-slate-600 dark:text-slate-400">{app.tender.title}</p>
          <div className="mt-2 flex flex-wrap gap-3 text-xs text-slate-500">
            <span>PAN <b className="font-mono">{app.pan}</b></span>
            <span>GSTIN <b className="font-mono">{app.gstin}</b></span>
            <span>Quote <b>{inr(app.quoted_price)}</b></span>
            <span>EMD <b className="font-mono">{app.emd_instrument_no ?? "—"}</b></span>
          </div>
        </div>
        <div className="space-y-2 text-right">
          <RiskBadge risk={app.risk} />
          <div><StatusBadge status={app.status} /></div>
        </div>
      </div>

      <div className={`card border-l-4 ${app.risk === "HIGH" ? "border-l-red-600" : app.risk === "MEDIUM" ? "border-l-amber-500" : "border-l-green-600"}`}>
        <div className="label">{t("recommendation")}</div>
        <div className="text-lg font-bold">{app.recommendation}</div>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
          {cross.length > 0
            ? "This bidder is linked to other bidders across portals. Review the cluster before awarding."
            : compliance.every((f) => f.severity === "CURABLE") && compliance.length > 0
              ? "Only curable defects found. Ask the bidder to fix them; this is not grounds for disqualification on its own."
              : compliance.length === 0
                ? "All statutory checks passed."
                : "Review the failed checks below."}
        </p>
        {app.verdict_remarks && <p className="mt-2 text-sm">Officer remarks: <i>{app.verdict_remarks}</i></p>}
      </div>

      {cross.length > 0 && (
        <div className="card border border-red-300 bg-red-50 dark:border-red-800 dark:bg-red-950/40">
          <div className="mb-2 font-bold text-red-800 dark:text-red-300">⚠ {t("cross_portal")}</div>
          {cross.map((f) => (
            <div key={f.id} className="text-sm">
              <SeverityPill severity={f.severity} deduction={50} /> {f.title}
            </div>
          ))}
          <div className="mt-3 flex flex-wrap gap-2">
            {app.clusters.map((c) => (
              <Link key={c.id} href={`/hub/collusion?cluster=${c.id}`} className="btn-primary py-1 text-xs">View cluster #{c.id}</Link>
            ))}
          </div>
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="card lg:col-span-2">
          <h2 className="mb-3 font-bold">{t("checks")}</h2>
          <div className="divide-y divide-slate-200 dark:divide-slate-700">
            {app.checks.map((c, i) => (
              <div key={c.key} className="flex items-start gap-3 py-3">
                <span>{CHECK_ICON[c.status]}</span>
                <div className="flex-1">
                  <div className="font-semibold">{i + 1}. {c.name} <span className="text-xs font-normal text-slate-500">· {c.authority}</span></div>
                  <div className="text-sm text-slate-600 dark:text-slate-400">{c.message}</div>
                </div>
                {c.severity && <SeverityPill severity={c.severity} deduction={c.deduction} />}
              </div>
            ))}
          </div>
          <div className="mt-4 border-t border-slate-200 pt-4 dark:border-slate-700">
            <div className="label">Documents</div>
            <ul className="space-y-1 text-xs">
              {app.submitted_documents.map((d) => (
                <li key={d.name} className="flex gap-2">
                  <span className="w-44 font-medium">{d.name}</span>
                  <span className={d.signed ? "text-green-700" : "text-sky-700"}>{d.signed ? "signed" : "unsigned"}</span>
                  <span className="font-mono text-slate-500">{d.sha256.slice(0, 20)}…</span>
                </li>
              ))}
            </ul>
            <div className="no-print mt-3 flex flex-wrap items-center gap-2">
              <select className="input w-56 py-1" value={uploadName} onChange={(e) => setUploadName(e.target.value)}>
                {["PAN Card", "GST Certificate", "Audited Balance Sheet", "MII Declaration"].map((n) => <option key={n}>{n}</option>)}
              </select>
              <label className="btn-ghost cursor-pointer py-1 text-xs">
                {t("upload_document")}
                <input type="file" accept="application/pdf" className="hidden" onChange={(e) => upload(e.target.files?.[0])} />
              </label>
              <span className="text-xs text-slate-500">Uploading a signed PDF re-runs the checks.</span>
            </div>
          </div>
        </div>

        <div className="space-y-6">
          {isOfficer && (
            <div className="card no-print">
              <h2 className="mb-3 font-bold">{t("verdict")}</h2>
              <textarea className="input mb-3" rows={3} placeholder={t("remarks")} value={remarks} onChange={(e) => setRemarks(e.target.value)} />
              <div className="grid gap-2">
                <button className="btn bg-green-600 text-white hover:bg-green-700" onClick={() => verdict("Qualified")}>{t("qualify")}</button>
                <button className="btn bg-sky-600 text-white hover:bg-sky-700" onClick={() => verdict("Clarification Requested")}>{t("request_clarification")}</button>
                <button className="btn bg-red-600 text-white hover:bg-red-700" onClick={() => verdict("Disqualified")}>{t("disqualify")}</button>
              </div>
              <div className="mt-3"><ErrorNote error={error} /></div>
            </div>
          )}

          <div className="card">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="font-bold">{t("audit_trail")}</h2>
              {audit && (
                <span className={`rounded-full px-2 py-0.5 text-xs font-bold ${audit.chain.valid ? "bg-green-100 text-green-800" : "bg-red-100 text-red-800"}`}>
                  {audit.chain.valid ? `✓ ${t("chain_valid")}` : `✗ ${t("chain_broken")} #${audit.chain.broken_at}`}
                </span>
              )}
            </div>
            <ol className="space-y-3 border-l-2 border-brand-100 pl-4">
              {audit?.entries.map((e) => (
                <li key={e.id} className="text-xs">
                  <div className="font-semibold">{e.action}</div>
                  <div className="text-slate-500">{e.actor} · {new Date(e.created_at).toLocaleString()}</div>
                  <div className="font-mono text-[10px] text-slate-400">hash {e.record_hash.slice(0, 24)}…</div>
                  <div className="font-mono text-[10px] text-slate-400">prev {e.prev_hash.slice(0, 24)}…</div>
                </li>
              ))}
            </ol>
            <button className="btn-ghost no-print mt-4 w-full" onClick={() => window.print()}>{t("print_certificate")}</button>
          </div>
        </div>
      </div>

      <div className="print-only card">
        <h2 className="text-xl font-bold">Audit Certificate: PRO-cure</h2>
        <p className="text-sm">
          Application #{app.id} · {app.company_name} · {app.portal_code} {app.tender.tender_no} · Score {app.score} ({app.risk}) · {app.status}
        </p>
        <p className="text-xs">
          Latest record hash: <span className="font-mono">{audit?.entries.at(-1)?.record_hash}</span> · chain {audit?.chain.valid ? "verified" : "BROKEN"} over {audit?.chain.checked} records.
        </p>
      </div>
    </div>
  );
}

export default function DetailPage() {
  return (
    <RequireAuth>
      <Detail />
    </RequireAuth>
  );
}
