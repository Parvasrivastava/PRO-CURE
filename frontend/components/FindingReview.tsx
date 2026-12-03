"use client";

import { useState } from "react";
import { api, type Finding } from "@/lib/api";
import { useAuth } from "./Providers";
import { ErrorNote, SeverityPill } from "./ui";

const SOURCE = { compliance: "Rule engine", ai: "AI document check", collusion: "Collusion scan" } as const;

/** One finding with the officer's Accept / Override / Reject decision. */
export function FindingReview({ finding: f, onChanged }: { finding: Finding; onChanged: () => void }) {
  const { isOfficer } = useAuth();
  const [remarks, setRemarks] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const ev = f.evidence as { extracted?: unknown; declared?: unknown; confidence?: number; ai_mode?: string };

  async function act(action: "accept" | "override" | "reject") {
    setBusy(true);
    setError(null);
    try {
      await api(`/findings/${f.id}/review`, { method: "POST", body: JSON.stringify({ action, remarks }) });
      setRemarks("");
      onChanged();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className={`rounded-lg border border-slate-200 p-3 dark:border-slate-700 ${f.review_status === "overridden" ? "opacity-70" : ""}`}>
      <div className="flex flex-wrap items-center gap-2">
        <SeverityPill severity={f.severity} />
        <span className="text-[11px] uppercase tracking-wider text-slate-500">{SOURCE[f.source]}</span>
        {f.review_status !== "open" && <span className="rounded bg-slate-200 px-2 py-0.5 text-[11px] font-bold uppercase dark:bg-slate-700">{f.review_status}</span>}
      </div>
      <div className={`mt-1 text-sm font-medium ${f.review_status === "overridden" ? "line-through" : ""}`}>{f.title}</div>
      {f.source === "ai" && ev.extracted !== undefined && (
        <div className="mt-1 font-mono text-[11px] text-slate-500">
          read: {String(ev.extracted)} · declared: {String(ev.declared)} · confidence {ev.confidence?.toFixed(2)} · {ev.ai_mode}
        </div>
      )}
      {f.reviewed_by && (
        <div className="mt-1 text-xs text-slate-600 dark:text-slate-400">
          {f.review_status} by {f.reviewed_by}{f.review_remarks ? `: “${f.review_remarks}”` : ""}
        </div>
      )}
      {isOfficer && (
        <div className="no-print mt-2 flex flex-wrap items-center gap-2">
          <input className="input min-w-48 flex-1 py-1 text-xs" aria-label="Remarks" placeholder="Remarks (required to override)" value={remarks} onChange={(e) => setRemarks(e.target.value)} />
          <button className="btn-ghost py-1 text-xs" disabled={busy} onClick={() => act("accept")} title="The finding stands">Accept</button>
          <button className="btn bg-amber-600 py-1 text-xs text-white hover:bg-amber-700" disabled={busy || remarks.trim().length < 5} onClick={() => act("override")} title="Dismiss the finding and remove its deduction">Override</button>
          <button className="btn bg-red-600 py-1 text-xs text-white hover:bg-red-700" disabled={busy} onClick={() => act("reject")} title="Confirm the finding and reject the supporting document">Reject</button>
        </div>
      )}
      <ErrorNote error={error} />
    </div>
  );
}
