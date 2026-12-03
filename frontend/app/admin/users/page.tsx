"use client";

import { useCallback, useEffect, useState } from "react";
import { ErrorNote, PageTitle, PortalBadge, RequireAuth } from "@/components/ui";
import { usePrefs } from "@/components/Providers";
import { api, type Agency, type User } from "@/lib/api";

type AdminUser = User & { is_active: boolean; totp_enabled: boolean; must_change_password: boolean; locked: boolean };
const PORTALS = ["GEM", "CPPP", "IREPS", "HRY", "ODISHA", "CPCL"];
const AGENCY_TYPES = ["Ministry", "PSU", "Railway zone", "State dept"];

function Admin() {
  const { t } = usePrefs();
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [agencies, setAgencies] = useState<Agency[]>([]);
  const [form, setForm] = useState({ name: "", email: "", role: "Procurement Officer", agency_id: "" });
  const [agency, setAgency] = useState({ name: "", type: "PSU", portal_codes: [] as string[] });
  const [temp, setTemp] = useState<{ email: string; password: string } | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setUsers(await api<AdminUser[]>("/admin/users"));
      setAgencies(await api<Agency[]>("/admin/agencies"));
    } catch (err) {
      setError((err as Error).message);
    }
  }, []);
  useEffect(() => {
    load();
  }, [load]);

  async function run(fn: () => Promise<void>) {
    setError(null);
    try {
      await fn();
      await load();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  const patch = (u: AdminUser, body: Record<string, unknown>) =>
    run(async () => {
      const r = await api<{ temporary_password: string | null }>(`/admin/users/${u.id}`, { method: "PATCH", body: JSON.stringify(body) });
      if (r.temporary_password) setTemp({ email: u.email, password: r.temporary_password });
    });

  return (
    <div className="space-y-6">
      <PageTitle title={t("nav_users")} sub="Only the Super Admin creates accounts. New users get a temporary password and must set a new one and an authenticator at first sign-in." />
      <ErrorNote error={error} />
      {temp && (
        <div className="card border-l-4 border-l-saffron">
          <div className="font-bold">Temporary password for {temp.email}</div>
          <div className="mt-1 select-all font-mono text-lg">{temp.password}</div>
          <p className="mt-1 text-xs text-slate-500">Shown only once. Hand it over through a secure channel.</p>
          <button className="btn-ghost mt-2 py-1 text-xs" onClick={() => setTemp(null)}>Dismiss</button>
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        <form
          className="card space-y-3"
          onSubmit={(e) => {
            e.preventDefault();
            run(async () => {
              const r = await api<{ user: AdminUser; temporary_password: string }>("/admin/users", { method: "POST", body: JSON.stringify({ ...form, agency_id: Number(form.agency_id) }) });
              setTemp({ email: r.user.email, password: r.temporary_password });
              setForm((f) => ({ ...f, name: "", email: "" }));
            });
          }}
        >
          <h2 className="font-bold">New officer or auditor</h2>
          <input className="input" aria-label={t("name")} placeholder={t("name")} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required minLength={2} />
          <input className="input" aria-label={t("email")} type="email" placeholder={t("email")} value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} required />
          <select className="input" aria-label={t("role")} value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })}>
            <option>Procurement Officer</option>
            <option>Auditor</option>
          </select>
          <select className="input" aria-label="Agency" value={form.agency_id} onChange={(e) => setForm({ ...form, agency_id: e.target.value })} required>
            <option value="">Agency…</option>
            {agencies.filter((a) => a.portal_codes.length).map((a) => <option key={a.id} value={a.id}>{a.name} ({a.type})</option>)}
          </select>
          <button className="btn-primary">Create account</button>
        </form>

        <form
          className="card space-y-3"
          onSubmit={(e) => {
            e.preventDefault();
            run(async () => {
              await api("/admin/agencies", { method: "POST", body: JSON.stringify(agency) });
              setAgency({ name: "", type: "PSU", portal_codes: [] });
            });
          }}
        >
          <h2 className="font-bold">New agency</h2>
          <input className="input" aria-label="Agency name" placeholder="Agency name" value={agency.name} onChange={(e) => setAgency({ ...agency, name: e.target.value })} required minLength={3} />
          <select className="input" aria-label="Agency type" value={agency.type} onChange={(e) => setAgency({ ...agency, type: e.target.value })}>
            {AGENCY_TYPES.map((x) => <option key={x}>{x}</option>)}
          </select>
          <div className="flex flex-wrap gap-3 text-sm">
            {PORTALS.map((p) => (
              <label key={p} className="flex items-center gap-1">
                <input type="checkbox" checked={agency.portal_codes.includes(p)} onChange={(e) => setAgency({ ...agency, portal_codes: e.target.checked ? [...agency.portal_codes, p] : agency.portal_codes.filter((x) => x !== p) })} />
                {p}
              </label>
            ))}
          </div>
          <button className="btn-primary" disabled={!agency.portal_codes.length}>Add agency</button>
          <ul className="space-y-1 text-sm">
            {agencies.map((a) => (
              <li key={a.id} className="flex flex-wrap items-center gap-2">{a.name} <span className="text-xs text-slate-500">{a.type}</span> {a.portal_codes.map((p) => <PortalBadge key={p} code={p} />)}</li>
            ))}
          </ul>
        </form>
      </div>

      <div className="card overflow-x-auto p-0">
        <table className="w-full text-sm">
          <thead className="bg-slate-100 text-xs uppercase dark:bg-slate-800">
            <tr>{["User", "Role", "Agency", "State", "Actions"].map((h) => <th key={h} className="px-3 py-2 text-left">{h}</th>)}</tr>
          </thead>
          <tbody className="divide-y divide-slate-200 dark:divide-slate-700">
            {users.map((u) => (
              <tr key={u.id}>
                <td className="px-3 py-2"><div className="font-semibold">{u.name}</div><div className="text-xs text-slate-500">{u.email}</div></td>
                <td className="px-3 py-2 text-xs">{u.role}</td>
                <td className="px-3 py-2 text-xs">{u.agency?.name}</td>
                <td className="px-3 py-2 text-xs">
                  {!u.is_active ? "disabled" : u.locked ? <b className="text-red-600">locked</b> : u.must_change_password || !u.totp_enabled ? "awaiting first sign-in" : "active · 2FA"}
                </td>
                <td className="px-3 py-2">
                  <div className="flex flex-wrap gap-1">
                    {u.locked && <button className="btn-ghost py-1 text-xs" onClick={() => patch(u, { unlock: true })}>Unlock</button>}
                    {u.role !== "Super Admin" && (
                      <>
                        <button className="btn-ghost py-1 text-xs" onClick={() => patch(u, { reset_password: true })}>Reset password</button>
                        <button className="btn-ghost py-1 text-xs" onClick={() => patch(u, { reset_totp: true })}>Reset 2FA</button>
                        <button className="btn-ghost py-1 text-xs" onClick={() => patch(u, { is_active: !u.is_active })}>{u.is_active ? "Disable" : "Enable"}</button>
                      </>
                    )}
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export default function AdminUsersPage() {
  return (
    <RequireAuth roles={["Super Admin"]}>
      <Admin />
    </RequireAuth>
  );
}
