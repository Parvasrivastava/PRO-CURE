"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { ErrorNote } from "@/components/ui";
import { useAuth, usePrefs, type LoginResult } from "@/components/Providers";
import type { User } from "@/lib/api";

// On a public deployment the Super Admin login is private; the others are offered to judges.
const PUBLIC = process.env.NEXT_PUBLIC_PUBLIC_DEMO === "1";
const ALL_DEMO: [string, string, string][] = [
  ["Officer (CPCL)", "officer@cpcl.demo", "Officer@123"],
  ["Auditor (CPCL)", "auditor@cpcl.demo", "Auditor@123"],
  ["Officer (Railway)", "officer@nr.demo", "Officer@123"],
  ["Super Admin", "admin@procure.demo", "SuperAdmin@123"],
];
const DEMO = PUBLIC ? ALL_DEMO.filter(([, mail]) => !mail.startsWith("admin@")) : ALL_DEMO;

type Setup = Extract<LoginResult, { status: "setup_required" }>;

export default function LoginPage() {
  const { t } = usePrefs();
  const { login, firstLogin } = useAuth();
  const router = useRouter();
  const [email, setEmail] = useState(DEMO[0][1]);
  const [password, setPassword] = useState(DEMO[0][2]);
  const [needsCode, setNeedsCode] = useState(false);
  const [setup, setSetup] = useState<Setup | null>(null);
  const [newPassword, setNewPassword] = useState("");
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const enter = (user: User) => router.push(user.role === "Super Admin" ? "/admin/users" : "/dashboard");

  function restart() {
    setNeedsCode(false);
    setSetup(null);
    setCode("");
    setNewPassword("");
    setError(null);
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      if (setup) {
        enter(await firstLogin(setup.setup_token, code, setup.must_change_password ? newPassword : undefined));
        return;
      }
      const r = await login(email, password, needsCode ? code : undefined);
      if (r.status === "ok") enter(r.user);
      else if (r.status === "totp_required") setNeedsCode(true);
      else {
        setSetup(r);
        setCode("");
      }
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="card mx-auto max-w-md">
      <h1 className="mb-1 text-xl font-bold">{setup ? "First sign-in: secure your account" : `Officer ${t("login").toLowerCase()}`}</h1>
      <p className="mb-4 text-xs text-slate-500">For agency officers and auditors only. Bidders do not sign in; their bids arrive through officers or portals.</p>
      <form className="space-y-4" onSubmit={submit}>
        {!setup && (
          <>
            <div>
              <label className="label" htmlFor="email">{t("email")}</label>
              <input id="email" className="input" type="email" autoComplete="username" value={email} onChange={(e) => { setEmail(e.target.value); setNeedsCode(false); }} required />
            </div>
            <div>
              <label className="label" htmlFor="password">{t("password")}</label>
              <input id="password" className="input" type="password" autoComplete="current-password" value={password} onChange={(e) => { setPassword(e.target.value); setNeedsCode(false); }} required />
            </div>
          </>
        )}
        {setup?.must_change_password && (
          <div>
            <label className="label" htmlFor="new-password">New password (10+ characters, upper, lower, digit, symbol)</label>
            <input id="new-password" className="input" type="password" autoComplete="new-password" value={newPassword} onChange={(e) => setNewPassword(e.target.value)} minLength={10} required />
          </div>
        )}
        {setup?.totp && (
          <div className="rounded-lg border border-slate-200 p-3 text-sm dark:border-slate-700">
            <div className="font-semibold">Add PRO-cure to your authenticator app</div>
            <p className="mt-1 text-xs text-slate-500">Open the link on the device that has the app, or add the key by hand (type: time-based).</p>
            <div className="mt-2 break-all rounded bg-slate-100 p-2 font-mono text-sm font-bold tracking-wider dark:bg-slate-800">{setup.totp.secret}</div>
            <a className="mt-2 block break-all font-mono text-[11px] text-brand-700 underline dark:text-brand-100" href={setup.totp.otpauth_uri}>{setup.totp.otpauth_uri}</a>
          </div>
        )}
        {(needsCode || setup?.totp_required) && (
          <div>
            <label className="label" htmlFor="totp">6-digit authenticator code</label>
            <input id="totp" className="input text-center font-mono text-xl tracking-[0.4em]" inputMode="numeric" autoComplete="one-time-code" maxLength={6} pattern="\d{6}" value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))} required autoFocus />
          </div>
        )}
        <ErrorNote error={error} />
        {PUBLIC && <p className="text-xs text-slate-500">The login is filled in: just press Login. The first time can take about a minute while the demo server wakes up; if it fails, press Login again.</p>}
        <button className="btn-primary w-full" disabled={busy}>{setup ? "Finish setup and sign in" : needsCode ? "Verify code" : t("login")}</button>
        {(needsCode || setup) && <button type="button" className="btn-ghost w-full" onClick={restart}>{t("back")}</button>}
      </form>
      {!setup && (
        <div className="mt-4 rounded-lg bg-slate-100 p-3 text-xs dark:bg-slate-800">
          <div className="font-semibold">Demo accounts (prototype data only)</div>
          {DEMO.map(([label, mail, pw]) => (
            <button key={mail} type="button" className="mt-1 block text-brand-700 underline dark:text-brand-100" onClick={() => { setEmail(mail); setPassword(pw); restart(); }}>
              {label}: {mail}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
