"use client";

import Link from "next/link";
import { Logo } from "./Brand";
import { usePrefs } from "./Providers";

export function Footer() {
  const { t } = usePrefs();
  const year = new Date().getFullYear();
  return (
    <footer className="no-print relative mt-20 overflow-hidden bg-brand-950 text-sm text-slate-400">
      <div className="tricolor-bar h-1" />
      <div className="grid-bg pointer-events-none absolute inset-0 opacity-40 [mask-image:linear-gradient(to_bottom,black,transparent)]" />
      <div className="relative mx-auto grid max-w-7xl gap-10 px-4 py-12 md:grid-cols-4">
        <div className="md:col-span-2">
          <div className="flex items-center gap-3">
            <Logo size={40} />
            <div>
              <div className="font-[family-name:var(--font-display)] text-xl font-bold text-white">
                PRO<span className="text-saffron">-</span>cure
              </div>
              <div className="font-mono text-[10px] uppercase tracking-[0.2em] text-cyber-400/80">Unified Procurement Compliance Grid</div>
            </div>
          </div>
          <p className="mt-4 max-w-md leading-relaxed">{t("tagline")}. Built to serve GeM, CPPP, IREPS, state e-procurement portals and PSU buyers through one shared, auditable service.</p>
        </div>
        <div>
          <div className="eyebrow mb-3 text-cyber-400">Services</div>
          <ul className="space-y-2">
            {[
              ["/verify", t("nav_verify")],
              ["/dashboard", t("nav_dashboard")],
              ["/hub", t("nav_hub")],
              ["/hub/collusion", t("nav_collusion")],
            ].map(([href, label]) => (
              <li key={href}>
                <Link href={href} className="transition hover:text-white">{label}</Link>
              </li>
            ))}
          </ul>
        </div>
        <div>
          <div className="eyebrow mb-3 text-cyber-400">Help</div>
          <ul className="space-y-2">
            <li><Link href="/support" className="transition hover:text-white">{t("nav_support")}</Link></li>
            <li><Link href="/support" className="transition hover:text-white">{t("raise_ticket")}</Link></li>
            <li><Link href="/notifications" className="transition hover:text-white">{t("nav_notifications")}</Link></li>
          </ul>
        </div>
      </div>
      <div className="relative border-t border-white/10">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-4 text-xs">
          <p className="max-w-3xl text-slate-500">{t("footer_note")}</p>
          <p className="font-mono text-slate-500">© {year} PRO-cure · v2.0</p>
        </div>
      </div>
    </footer>
  );
}
