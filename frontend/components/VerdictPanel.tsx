"use client";

import { useState } from "react";
import { api } from "@/lib/api";
import { usePrefs } from "./Providers";
import { ErrorNote } from "./ui";

export function VerdictPanel({ appId, onChanged }: { appId: number; onChanged: () => void }) {
  const { t } = usePrefs();
  const [remarks, setRemarks] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function verdict(v: string) {
    setError(null);
    try {
      await api(`/compliance/applications/${appId}/verdict`, { method: "PATCH", body: JSON.stringify({ verdict: v, remarks }) });
      setRemarks("");
      onChanged();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  return (
    <div className="card no-print">
      <h2 className="mb-3 font-bold">{t("verdict")}</h2>
      <textarea className="input mb-3" rows={3} placeholder={t("remarks")} aria-label={t("remarks")} value={remarks} onChange={(e) => setRemarks(e.target.value)} />
      <div className="grid gap-2">
        <button className="btn bg-green-600 text-white hover:bg-green-700" onClick={() => verdict("Qualified")}>{t("qualify")}</button>
        <button className="btn bg-sky-600 text-white hover:bg-sky-700" onClick={() => verdict("Clarification Requested")}>{t("request_clarification")}</button>
        <button className="btn bg-red-600 text-white hover:bg-red-700" onClick={() => verdict("Disqualified")}>{t("disqualify")}</button>
      </div>
      <div className="mt-3"><ErrorNote error={error} /></div>
    </div>
  );
}
