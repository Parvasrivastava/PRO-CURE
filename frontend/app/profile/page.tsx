"use client";

import { useEffect, useState } from "react";
import { ErrorNote, PageTitle, RequireAuth } from "@/components/ui";
import { useAuth, usePrefs } from "@/components/Providers";
import { api } from "@/lib/api";

function ProfileForm() {
  const { t } = usePrefs();
  const { user, refresh } = useAuth();
  const [name, setName] = useState("");
  const [org, setOrg] = useState("");
  const [password, setPassword] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setName(user?.name ?? "");
    setOrg(user?.organization ?? "");
  }, [user]);

  return (
    <div className="card max-w-lg">
      <PageTitle title={t("profile")} sub={`${user?.email} · ${user?.role}`} />
      <form
        className="space-y-4"
        onSubmit={async (e) => {
          e.preventDefault();
          setMsg(null);
          setError(null);
          try {
            await api("/auth/me", {
              method: "PUT",
              body: JSON.stringify({ name, organization: org, ...(password ? { password } : {}) }),
            });
            setPassword("");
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
          <label className="label">{t("organization")}</label>
          <input className="input" value={org} onChange={(e) => setOrg(e.target.value)} />
        </div>
        <div>
          <label className="label">New {t("password")} (optional, min 8)</label>
          <input className="input" type="password" value={password} onChange={(e) => setPassword(e.target.value)} minLength={8} />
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
    <RequireAuth>
      <ProfileForm />
    </RequireAuth>
  );
}
