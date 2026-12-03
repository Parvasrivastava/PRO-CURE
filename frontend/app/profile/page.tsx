"use client";

import { useEffect, useState } from "react";
import { ErrorNote, PageTitle, RequireAuth } from "@/components/ui";
import { useAuth, usePrefs } from "@/components/Providers";
import { api } from "@/lib/api";

function ProfileForm() {
  const { t } = usePrefs();
  const { user, refresh } = useAuth();
  const [name, setName] = useState("");
  const [current, setCurrent] = useState("");
  const [password, setPassword] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setName(user?.name ?? "");
  }, [user]);

  return (
    <div className="card max-w-lg">
      <PageTitle title={t("profile")} sub={`${user?.email} · ${user?.role} · ${user?.agency?.name}`} />
      <form
        className="space-y-4"
        onSubmit={async (e) => {
          e.preventDefault();
          setMsg(null);
          setError(null);
          try {
            await api("/auth/me", {
              method: "PUT",
              body: JSON.stringify({ name, ...(password ? { password, current_password: current } : {}) }),
            });
            setPassword("");
            setCurrent("");
            await refresh();
            setMsg("Saved.");
          } catch (err) {
            setError((err as Error).message);
          }
        }}
      >
        <div>
          <label className="label">{t("name")}</label>
          <input className="input" value={name} onChange={(e) => setName(e.target.value)} />
        </div>
        <div>
          <label className="label">Current {t("password")} (only to change it)</label>
          <input className="input" type="password" autoComplete="current-password" value={current} onChange={(e) => setCurrent(e.target.value)} />
        </div>
        <div>
          <label className="label">New {t("password")} (10+ characters, upper, lower, digit, symbol)</label>
          <input className="input" type="password" autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} minLength={10} />
        </div>
        <ErrorNote error={error} />
        {msg && <p className="text-sm text-green-700">{msg}</p>}
        <button className="btn-primary">{t("save")}</button>
      </form>
    </div>
  );
}

export default function ProfilePage() {
  return (
    <RequireAuth roles={["Super Admin", "Procurement Officer", "Auditor"]}>
      <ProfileForm />
    </RequireAuth>
  );
}
