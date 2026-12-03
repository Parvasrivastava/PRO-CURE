"use client";

import { useEffect, useState } from "react";
import { ErrorNote, PageTitle } from "@/components/ui";
import { useAuth, usePrefs } from "@/components/Providers";
import { api } from "@/lib/api";

interface Ticket {
  id: number;
  subject: string;
  category: string;
  status: string;
  created_at: string;
}

export default function SupportPage() {
  const { t } = usePrefs();
  const { user } = useAuth();
  const [form, setForm] = useState({ subject: "", category: "Technical", description: "", email: "" });
  const [tickets, setTickets] = useState<Ticket[]>([]);
  const [done, setDone] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (user) {
      setForm((f) => ({ ...f, email: user.email }));
      api<Ticket[]>("/support/tickets").then(setTickets).catch(() => {});
    }
  }, [user, done]);

  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <div className="card">
        <PageTitle title={t("raise_ticket")} />
        <form
          className="space-y-3"
          onSubmit={async (e) => {
            e.preventDefault();
            setError(null);
            try {
              const r = await api<Ticket>("/support/tickets", { method: "POST", body: JSON.stringify(form) });
              setDone(r.id);
              setForm((f) => ({ ...f, subject: "", description: "" }));
            } catch (err) {
              setError((err as Error).message);
            }
          }}
        >
          <div>
            <label className="label">{t("subject")}</label>
            <input className="input" value={form.subject} onChange={(e) => setForm({ ...form, subject: e.target.value })} required minLength={3} />
          </div>
          <div>
            <label className="label">{t("category")}</label>
            <select className="input" value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })}>
              <option>Technical</option><option>Verification dispute</option><option>Portal integration</option><option>Other</option>
            </select>
          </div>
          <div>
            <label className="label">{t("description")}</label>
            <textarea className="input" rows={4} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} required minLength={5} />
          </div>
          <div>
            <label className="label">{t("email")}</label>
            <input className="input" type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} required />
          </div>
          <ErrorNote error={error} />
          {done && <p className="text-sm text-green-700">Ticket #{done} created.</p>}
          <button className="btn-primary">{t("submit_ticket")}</button>
        </form>
      </div>
      {user && (
        <div className="card">
          <h2 className="mb-3 font-bold">Tickets</h2>
          <ul className="divide-y divide-slate-200 text-sm dark:divide-slate-700">
            {tickets.map((x) => (
              <li key={x.id} className="flex justify-between py-2">
                <span>#{x.id} {x.subject} <span className="text-xs text-slate-500">({x.category})</span></span>
                <span className="text-xs font-semibold">{x.status}</span>
              </li>
            ))}
            {tickets.length === 0 && <li className="py-2 text-slate-500">No tickets yet.</li>}
          </ul>
        </div>
      )}
    </div>
  );
}
