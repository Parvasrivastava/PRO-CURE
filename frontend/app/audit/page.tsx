"use client";

import { useEffect, useState } from "react";
import { ErrorNote, PageTitle, RequireAuth } from "@/components/ui";
import { usePrefs } from "@/components/Providers";
import { api, type AuditEntry } from "@/lib/api";

interface AuditResp {
  entries: AuditEntry[];
  chain: { valid: boolean; checked: number; broken_at: number | null };
}

function Log() {
  const { t } = usePrefs();
  const [data, setData] = useState<AuditResp | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<AuditResp>("/audit?limit=300").then(setData).catch((e: Error) => setError(e.message));
  }, []);

  return (
    <div>
      <PageTitle
        title={t("nav_audit")}
        sub="Sign-ins, lockouts, document views, AI extractions, reviews and verdicts, each chained to the one before it."
        right={data && (
          <span className={`rounded-full px-3 py-1 text-sm font-bold ${data.chain.valid ? "bg-green-100 text-green-800" : "bg-red-100 text-red-800"}`}>
            {data.chain.valid ? `✓ ${t("chain_valid")} (${data.chain.checked})` : `✗ ${t("chain_broken")} #${data.chain.broken_at}`}
          </span>
        )}
      />
      <ErrorNote error={error} />
      <div className="card overflow-x-auto p-0">
        <table className="w-full text-sm">
          <thead className="bg-slate-100 text-xs uppercase dark:bg-slate-800">
            <tr>{["#", "Time", "Action", "Subject", "Actor", "Hash"].map((h) => <th key={h} className="px-3 py-2 text-left">{h}</th>)}</tr>
          </thead>
          <tbody className="divide-y divide-slate-200 dark:divide-slate-700">
            {data?.entries.map((e) => (
              <tr key={e.id} className="align-top">
                <td className="px-3 py-2 text-slate-500">{e.id}</td>
                <td className="px-3 py-2 text-xs">{new Date(e.created_at).toLocaleString()}</td>
                <td className="px-3 py-2 font-semibold">{e.action}</td>
                <td className="px-3 py-2 text-xs">{e.entity_type} {e.entity_id}</td>
                <td className="px-3 py-2 text-xs">{e.actor}</td>
                <td className="px-3 py-2 font-mono text-[11px] text-slate-500">{e.record_hash.slice(0, 16)}…</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export default function AuditPage() {
  return (
    <RequireAuth roles={["Auditor", "Super Admin", "Procurement Officer"]}>
      <Log />
    </RequireAuth>
  );
}
