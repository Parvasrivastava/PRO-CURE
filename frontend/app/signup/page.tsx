"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { ErrorNote } from "@/components/ui";
import { useAuth, usePrefs } from "@/components/Providers";

export default function SignupPage() {
  const { t } = usePrefs();
  const { signup } = useAuth();
  const router = useRouter();
  const [form, setForm] = useState({ name: "", email: "", password: "", role: "Bidder", organization: "" });
  const [error, setError] = useState<string | null>(null);
  const set = (k: keyof typeof form) => (e: { target: { value: string } }) => setForm({ ...form, [k]: e.target.value });

  return (
    <div className="card mx-auto max-w-md">
      <h1 className="mb-4 text-xl font-bold">{t("signup")}</h1>
      <form
        className="space-y-4"
        onSubmit={async (e) => {
          e.preventDefault();
          setError(null);
          try {
            await signup(form);
            router.push("/dashboard");
          } catch (err) {
            setError((err as Error).message);
          }
        }}
      >
        <div>
          <label className="label">{t("name")}</label>
          <input className="input" value={form.name} onChange={set("name")} required minLength={2} />
        </div>
        <div>
          <label className="label">{t("email")}</label>
          <input className="input" type="email" value={form.email} onChange={set("email")} required />
        </div>
        <div>
          <label className="label">{t("password")} (min 8)</label>
          <input className="input" type="password" value={form.password} onChange={set("password")} required minLength={8} />
        </div>
        <div>
          <label className="label">{t("role")}</label>
          <select className="input" value={form.role} onChange={set("role")}>
            <option>Bidder</option>
            <option>Procurement Officer</option>
          </select>
        </div>
        <div>
          <label className="label">{t("organization")}</label>
          <input className="input" value={form.organization} onChange={set("organization")} />
        </div>
        <ErrorNote error={error} />
        <button className="btn-primary w-full">{t("signup")}</button>
      </form>
    </div>
  );
}
