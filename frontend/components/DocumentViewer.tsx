"use client";

import { useEffect, useState } from "react";
import { api, apiFetch, type VaultDocument } from "@/lib/api";
import { useAuth } from "./Providers";
import { AiBadge, ErrorNote } from "./ui";

const FIELD_LABELS: Record<string, string> = {
  pan: "PAN", gstin: "GSTIN", company_name: "Company name", signatory_name: "Signatory", is_signed: "Signed",
  local_content_pct: "Local content %", issue_date: "Issue date", issuer: "Issuer",
};

function AiFields({ doc }: { doc: VaultDocument }) {
  const ai = doc.ai_fields;
  if (!ai) return <p className="text-sm text-slate-500">No AI extraction for this document.</p>;
  return (
    <div>
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <span className="label mb-0">AI-extracted fields</span>
        <AiBadge mode={ai.mode} model={ai.model} />
      </div>
      {ai.error && <p className="mb-2 text-xs text-amber-700 dark:text-amber-300">Gemini was unavailable, so the offline reader was used.</p>}
      <table className="w-full text-sm">
        <tbody className="divide-y divide-slate-200 dark:divide-slate-700">
          {Object.entries(ai.fields).map(([key, f]) => {
            const low = f.value !== null && f.confidence < 0.7;
            return (
              <tr key={key}>
                <th className="py-1 pr-2 text-left text-xs font-medium text-slate-500">{FIELD_LABELS[key] ?? key}</th>
                <td className="py-1 pr-2 break-all">{f.value === null ? <span className="text-slate-400">not found</span> : String(f.value)}</td>
                <td className={`py-1 text-right font-mono text-xs ${low ? "font-bold text-amber-600" : "text-slate-500"}`}>
                  {f.value === null ? "—" : f.confidence.toFixed(2)}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

/** Decrypted PDF (through a short-lived signed link) next to what the AI read from it. */
export function DocumentViewer({ doc, onChanged }: { doc: VaultDocument; onChanged?: () => void }) {
  const { isOfficer } = useAuth();
  const [url, setUrl] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    setUrl(null);
    setError(null);
  }, [doc.id]);

  async function view() {
    setError(null);
    try {
      setUrl((await api<{ url: string }>(`/documents/${doc.id}/link`, { method: "POST" })).url);
    } catch (err) {
      setError((err as Error).message);
    }
  }

  async function download() {
    setError(null);
    try {
      const blob = await (await apiFetch(`/documents/${doc.id}?download=true`)).blob();
      const href = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = href;
      a.download = doc.filename;
      a.click();
      URL.revokeObjectURL(href);
    } catch (err) {
      setError((err as Error).message);
    }
  }

  async function reread() {
    setBusy(true);
    setError(null);
    try {
      await api(`/documents/${doc.id}/extract`, { method: "POST" });
      onChanged?.();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="rounded-lg border border-slate-200 p-3 dark:border-slate-700">
      <div className="flex flex-wrap items-center gap-2">
        <div className="min-w-0 flex-1">
          <div className="font-semibold">{doc.name} {doc.status !== "active" && <span className="text-xs text-amber-600">({doc.status})</span>}</div>
          <div className="truncate font-mono text-[11px] text-slate-500">{doc.filename} · sha256 {doc.sha256.slice(0, 20)}…</div>
        </div>
        <button className="btn-ghost py-1 text-xs" onClick={url ? () => setUrl(null) : view}>{url ? "Close" : "View PDF"}</button>
        <button className="btn-ghost py-1 text-xs" onClick={download}>Download</button>
        {isOfficer && doc.status === "active" && <button className="btn-ghost py-1 text-xs" disabled={busy} onClick={reread}>{busy ? "Reading…" : "Re-run AI"}</button>}
      </div>
      <ErrorNote error={error} />
      <div className={`mt-3 grid gap-3 ${url ? "lg:grid-cols-[1.4fr_1fr]" : ""}`}>
        {url && <iframe title={`${doc.name} PDF`} src={url} className="h-[28rem] w-full rounded border border-slate-200 bg-white dark:border-slate-700" />}
        <AiFields doc={doc} />
      </div>
    </div>
  );
}
