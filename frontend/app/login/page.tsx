"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { ErrorNote } from "@/components/ui";
import { useAuth, usePrefs } from "@/components/Providers";

export default function LoginPage() {
  const { t } = usePrefs();
  const { login } = useAuth();
  const router = useRouter();
  const [email, setEmail] = useState("officer@cpcl.demo");
  const [password, setPassword] = useState("Officer@123");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  return (
    <div className="card mx-auto max-w-md">
      <h1 className="mb-4 text-xl font-bold">{t("login")}</h1>
      <form
        className="space-y-4"
        onSubmit={async (e) => {
          e.preventDefault();
          setBusy(true);
          setError(null);
          try {
            await login(email, password);
            router.push("/dashboard");
          } catch (err) {
            setError((err as Error).message);
          } finally {
            setBusy(false);
          }
        }}
      >
        <div>
          <label className="label">{t("email")}</label>
          <input className="input" type="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
        </div>
        <div>
          <label className="label">{t("password")}</label>
          <input className="input" type="password" value={password} onChange={(e) => setPassword(e.target.value)} required />
        </div>
        <ErrorNote error={error} />
        <button className="btn-primary w-full" disabled={busy}>{t("login")}</button>
      </form>
      <div className="mt-4 rounded-lg bg-slate-100 p-3 text-xs dark:bg-slate-800">
        <div className="font-semibold">Demo accounts</div>
        <button className="mt-1 block text-brand-700 underline dark:text-brand-100" onClick={() => { setEmail("officer@cpcl.demo"); setPassword("Officer@123"); }}>
          Officer: officer@cpcl.demo / Officer@123
        </button>
        <button className="block text-brand-700 underline dark:text-brand-100" onClick={() => { setEmail("bidder@demo.in"); setPassword("Bidder@123"); }}>
          Bidder: bidder@demo.in / Bidder@123
        </button>
      </div>
      <p className="mt-4 text-sm">
        No account? <Link href="/signup" className="text-brand-700 underline dark:text-brand-100">{t("signup")}</Link>
      </p>
    </div>
  );
}
