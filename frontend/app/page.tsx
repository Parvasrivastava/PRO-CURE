"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Icon, type IconName } from "@/components/Brand";
import { PORTAL_COLORS, PortalBadge, RiskBadge, StatusBadge } from "@/components/ui";
import { useAuth, usePrefs } from "@/components/Providers";
import { api, type Application, type HubStats } from "@/lib/api";

const CHECKS: [IconName, string, string][] = [
  ["ban", "Debarment / blacklist", "GeM Central / CVC"],
  ["id", "PAN validity", "Income Tax Dept"],
  ["receipt", "GSTIN linked to PAN", "GSTN"],
  ["factory", "Udyam MSME", "Ministry of MSME"],
  ["flag", "Make in India local content", "DPIIT / MCA21"],
  ["rocket", "Startup India", "DPIIT"],
  ["users", "EPFO / ESIC", "EPFO / ESIC"],
  ["doc", "Documents & signatures", "DigiLocker"],
];

const SLIDES: [string, string][] = [
  ["6→1", "Portals · PRO-cure"],
  ["8", "Statutory checks"],
  ["SHA", "256-bit audit chain"],
];

/** The orange "medallion" in the hero, rotating through three facts. */
function Medallion() {
  const [i, setI] = useState(0);
  useEffect(() => {
    const id = setInterval(() => setI((n) => (n + 1) % SLIDES.length), 3500);
    return () => clearInterval(id);
  }, []);
  const [big, small] = SLIDES[i];
  return (
    <div className="flex flex-col items-center">
      <div className="relative">
        <div className="absolute -inset-3 rounded-full bg-saffron/25 blur-2xl" />
        <div className="relative flex h-48 w-48 flex-col items-center justify-center rounded-full bg-[radial-gradient(circle_at_35%_30%,#ffc078,#ff9933_45%,#e07a10)] text-white shadow-[0_0_0_6px_rgba(255,255,255,0.12),0_20px_50px_-10px_rgba(255,153,51,0.7)]">
          <span className="font-[family-name:var(--font-display)] text-6xl font-bold leading-none drop-shadow">{big}</span>
          <span className="mt-2 text-xs font-bold uppercase tracking-wide">{small}</span>
        </div>
        <span className="absolute -right-1 top-2 flex h-12 w-12 items-center justify-center rounded-full bg-brand-800 text-sm font-extrabold text-saffron ring-4 ring-brand-950">
          AI
        </span>
      </div>
      <div className="mt-5 flex gap-2" role="tablist" aria-label="Highlights">
        {SLIDES.map((s, n) => (
          <button
            key={s[0]}
            role="tab"
            aria-selected={n === i}
            aria-label={s[1]}
            onClick={() => setI(n)}
            className={`h-2 rounded-full transition-all ${n === i ? "w-7 bg-brand-500" : "w-2 bg-slate-500 hover:bg-slate-300"}`}
          />
        ))}
      </div>
    </div>
  );
}

/** Animated console that ticks through the 8 checks in a loop. */
function VerificationConsole() {
  const [step, setStep] = useState(0);
  useEffect(() => {
    const id = setInterval(() => setStep((s) => (s + 1) % (CHECKS.length + 3)), 650);
    return () => clearInterval(id);
  }, []);
  const done = Math.min(step, CHECKS.length);
  const score = Math.round((done / CHECKS.length) * 100);

  return (
    <div className="relative overflow-hidden rounded-2xl bg-brand-950 p-5 text-white ring-1 ring-white/10">
      <div className="scanline pointer-events-none absolute inset-x-0 top-0 h-24 bg-gradient-to-b from-transparent via-saffron/10 to-transparent" />
      <div className="flex items-center justify-between font-mono text-[11px] text-slate-300">
        <span className="flex items-center gap-2">
          <span className="h-2 w-2 rounded-full bg-red-400" />
          <span className="h-2 w-2 rounded-full bg-amber-300" />
          <span className="h-2 w-2 rounded-full bg-green-400" />
          <span className="ml-2">verify://bid/GEM-2026-0412</span>
        </span>
        <span className={done < CHECKS.length ? "text-saffron" : "text-green-400"}>{done < CHECKS.length ? "SCANNING" : "COMPLETE"}</span>
      </div>
      <ul className="mt-4 space-y-1">
        {CHECKS.map(([icon, name, auth], i) => {
          const state = i < done ? "ok" : i === done ? "run" : "wait";
          return (
            <li key={name} className={`flex items-center gap-3 rounded-lg px-3 py-1.5 text-sm ${state === "run" ? "bg-saffron/10 text-white" : state === "ok" ? "text-slate-200" : "text-slate-500"}`}>
              <Icon name={icon} size={16} className={state === "ok" ? "text-green-400" : state === "run" ? "text-saffron" : ""} />
              <span className="flex-1">{name}</span>
              <span className="hidden font-mono text-[10px] text-slate-400 sm:inline">{auth}</span>
              <span className={`w-12 text-right font-mono text-[10px] font-bold ${state === "ok" ? "text-green-400" : state === "run" ? "text-saffron" : "text-slate-600"}`}>
                {state === "ok" ? "PASS" : state === "run" ? "···" : "QUEUE"}
              </span>
            </li>
          );
        })}
      </ul>
      <div className="mt-4 flex items-center gap-3 border-t border-white/10 pt-4">
        <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-white/10">
          <div className="h-full rounded-full bg-gradient-to-r from-saffron to-green-400 transition-all duration-500" style={{ width: `${score}%` }} />
        </div>
        <span className="w-24 text-right font-mono text-xs">SCORE <b className="text-saffron">{score}</b></span>
      </div>
    </div>
  );
}

/** Diagonal coloured stripes on the right of the hero. */
function Stripes() {
  const colors = ["#ff9933", "#e11d48", "#f59e0b", "#22c55e", "#3b82f6", "#a855f7"];
  return (
    <svg className="pointer-events-none absolute inset-y-0 right-0 h-full w-[55%] opacity-70" viewBox="0 0 600 500" preserveAspectRatio="none" aria-hidden="true">
      {Array.from({ length: 4 }).map((_, g) =>
        colors.map((c, k) => {
          const o = g * 120 + k * 9;
          return <line key={`${g}-${k}`} x1={o - 60} y1={500} x2={o + 560} y2={-40} stroke={c} strokeWidth="2.5" strokeOpacity="0.55" />;
        }),
      )}
    </svg>
  );
}

export default function Home() {
  const { t } = usePrefs();
  const { user } = useAuth();
  const [stats, setStats] = useState<HubStats | null>(null);
  const [recent, setRecent] = useState<Application[]>([]);

  useEffect(() => {
    if (!user || user.role === "Super Admin") {
      setStats(null);
      setRecent([]);
      return;
    }
    api<HubStats>("/hub/stats").then(setStats).catch(() => setStats(null));
    api<Application[]>("/compliance/applications").then((a) => setRecent(a.slice(0, 6))).catch(() => {});
  }, [user]);

  // Live numbers need a login; signed-out visitors see fixed facts about the service.
  const heroTiles: [string | number, string, string, string][] = [
    [stats?.totals.applications ?? 8, stats ? "Applications" : "Statutory checks", "text-brand-200", "bg-brand-800/50 ring-brand-400/20"],
    [stats?.portals.length ?? 6, "Portals linked", "text-green-400", "bg-green-900/25 ring-green-400/20"],
    [stats?.totals.clarifications ?? "2FA", stats ? "Clarifications" : "Officer-only access", "text-saffron", "bg-amber-900/25 ring-amber-400/20"],
    [stats?.totals.high_risk ?? "AES", stats ? "High Risk" : "256-bit document vault", "text-red-400", "bg-red-900/25 ring-red-400/20"],
  ];

  const impact: [IconName, string | number, string, string][] = stats
    ? [
        ["doc", stats.totals.applications, t("stat_bids"), "text-brand-600 dark:text-brand-300"],
        ["shield", stats.totals.high_risk, t("stat_high"), "text-red-600 dark:text-red-400"],
        ["network", stats.totals.clusters, t("stat_clusters"), "text-saffron"],
        ["spark", stats.totals.avg_score, t("stat_avg"), "text-india-green dark:text-green-400"],
      ]
    : [];

  return (
    <div className="space-y-16">
      {/* ===== Hero (full width) ===== */}
      <section className="relative left-1/2 -mt-8 w-screen -translate-x-1/2 overflow-hidden bg-[linear-gradient(120deg,#0b1430_0%,#14192b_45%,#2a1d12_100%)] text-white">
        <Stripes />
        <div className="relative mx-auto grid max-w-7xl items-center gap-10 px-4 py-14 lg:grid-cols-[1.25fr_auto_1fr]">
          <div className="rise">
            <span className="inline-flex items-center gap-2 rounded-full bg-brand-600 px-3 py-1 text-xs font-bold ring-1 ring-brand-300/40">
              <span className="live-dot h-1.5 w-1.5 rounded-full bg-green-400" /> LIVE · AI Compliance v2.0
            </span>
            <h1 className="font-deva mt-5 text-5xl font-black leading-[1.25] md:text-6xl">
              पारदर्शी ख़रीद,
              <br />
              सशक्त भारत
            </h1>
            <p className="mt-5 text-xl font-semibold text-brand-200">AI-Powered Bid Compliance Verification</p>
            <p className="mt-3 max-w-xl leading-relaxed text-slate-300">{t("hero_sub")}</p>
            <div className="mt-7 flex flex-wrap gap-3">
              <Link href="/hub" className="btn-saffron px-5 py-2.5">Multi-Portal Hub <Icon name="arrow" size={16} /></Link>
              <Link href="/hub/collusion" className="btn bg-red-600 px-5 py-2.5 text-white hover:bg-red-500">Collusion Graph</Link>
            </div>
            <div className="mt-3 flex flex-wrap gap-3">
              <Link href="/verify" className="btn bg-brand-700 px-5 py-2.5 text-white hover:bg-brand-600">Verify Bid Now</Link>
              <Link href="/dashboard" className="btn border border-white/15 bg-black/60 px-5 py-2.5 text-white hover:border-white/40">View Dashboard</Link>
            </div>
          </div>

          <div className="rise justify-self-center [animation-delay:120ms]">
            <Medallion />
          </div>

          <div className="rise [animation-delay:200ms]">
            <div className="text-right">
              <div className="font-[family-name:var(--font-display)] text-5xl font-bold tracking-tight md:text-6xl">
                <span className="text-brand-200">PRO</span>
                <span className="text-saffron">-</span>
                <span className="text-[#4ade80]">CURE</span>
              </div>
              <div className="font-deva mt-1 text-lg font-bold">पारदर्शी ख़रीद · एक साझा हब</div>
              <div className="text-sm italic text-slate-400">One compliance &amp; collusion hub for all portals</div>
            </div>
            <div className="mt-6 grid grid-cols-2 gap-3">
              {heroTiles.map(([v, l, color, bg]) => (
                <div key={l} className={`rounded-lg px-4 py-5 text-center ring-1 backdrop-blur ${bg}`}>
                  <div className={`font-[family-name:var(--font-display)] text-3xl font-bold tabular-nums ${color}`}>{v}</div>
                  <div className="mt-1 text-sm text-slate-300">{l}</div>
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Hashtag band */}
        <div className="relative border-t border-white/10 bg-brand-950/90">
          <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-center gap-x-4 gap-y-1 px-4 py-4">
            <span className="hashtag font-[family-name:var(--font-display)] text-2xl font-bold">#TransparentProcurement</span>
            <span className="text-sm text-slate-300">PRO-cure Hub · GeM · CPPP · IREPS · Haryana · Odisha · CPCL</span>
          </div>
        </div>
        <div className="tricolor-bar h-1" />
      </section>

      {/* ===== Impact ===== */}
      {stats && (
        <section>
          <h2 className="section-title">PRO-cure Platform Impact</h2>
          <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
            {impact.map(([icon, value, label, color]) => (
              <div key={label} className="card text-center">
                <Icon name={icon} size={26} className={`mx-auto ${color}`} />
                <div className={`mt-2 font-[family-name:var(--font-display)] text-4xl font-bold tabular-nums ${color}`}>{value}</div>
                <div className="mt-1 text-sm text-slate-500 dark:text-slate-400">{label}</div>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* ===== Portals ===== */}
      {stats && (
        <section>
          <h2 className="section-title">Connected Procurement Portals</h2>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {stats.portals.map((p) => (
              <Link key={p.code} href={`/dashboard?portal=${p.code}`} className="card card-hover block overflow-hidden p-4">
                <div className="absolute inset-x-0 top-0 h-1" style={{ backgroundColor: PORTAL_COLORS[p.code] ?? "#475569" }} />
                <div className="flex items-center justify-between">
                  <PortalBadge code={p.code} />
                  <span className="flex items-center gap-1 text-[10px] font-bold text-green-600 dark:text-green-400">
                    <span className="h-1.5 w-1.5 rounded-full bg-green-500" /> ONLINE
                  </span>
                </div>
                <div className="mt-3 text-sm font-semibold">{p.name}</div>
                <div className="text-xs text-slate-500">{p.operator}</div>
                <div className="mt-3 flex flex-wrap items-center justify-between gap-x-3 border-t border-slate-100 pt-2 text-[11px] dark:border-slate-800">
                  <span>{p.applications} {t("applications")}</span>
                  <span className="font-semibold text-red-600 dark:text-red-400">{p.flagged} {t("flagged")}</span>
                </div>
              </Link>
            ))}
          </div>
        </section>
      )}

      {/* ===== Checks ===== */}
      <section>
        <h2 className="section-title">{t("checks_title")}</h2>
        <div className="grid items-start gap-6 lg:grid-cols-[1.4fr_1fr]">
          <div className="grid gap-4 sm:grid-cols-2">
            {CHECKS.map(([icon, name, auth], i) => (
              <div key={name} className="card card-hover group flex items-center gap-4 p-4">
                <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-saffron/10 text-saffron ring-1 ring-saffron/30 transition group-hover:bg-saffron group-hover:text-white">
                  <Icon name={icon} size={20} />
                </span>
                <div className="min-w-0">
                  <div className="font-semibold">{i + 1}. {name}</div>
                  <div className="text-xs text-slate-500">{auth}</div>
                </div>
              </div>
            ))}
          </div>
          <div>
            <VerificationConsole />
            <p className="mt-3 text-center text-xs text-slate-500">Every bid runs through all 8 checks in seconds and is written to a tamper-evident audit log.</p>
          </div>
        </div>

        <div className="mt-6 flex flex-wrap items-center gap-5 rounded-xl border-l-4 border-red-600 bg-white p-6 shadow-sm dark:bg-slate-900">
          <span className="flex h-12 w-12 items-center justify-center rounded-full bg-red-50 text-red-600 dark:bg-red-500/10 dark:text-red-400">
            <Icon name="network" size={26} />
          </span>
          <div className="min-w-0 flex-1">
            <div className="font-[family-name:var(--font-display)] text-lg font-bold">+ Cross-portal collusion detection</div>
            <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
              Shared IP or device, consecutive EMD instruments, common directors, identical quotes and bid rotation, detected across every portal at once.
            </p>
          </div>
          <Link href="/hub/collusion" className="btn bg-red-600 text-white hover:bg-red-500">
            View clusters <Icon name="arrow" size={16} />
          </Link>
        </div>
      </section>

      {/* ===== Recent ===== */}
      {user && recent.length > 0 && (
        <section>
          <h2 className="section-title">{t("recent")}</h2>
          <div className="card divide-y divide-slate-100 overflow-hidden p-0 dark:divide-slate-800">
            {recent.map((a) => (
              <Link key={a.id} href={`/dashboard/${a.id}`} className="flex items-center gap-3 px-5 py-3 transition hover:bg-amber-50/60 dark:hover:bg-white/5">
                <PortalBadge code={a.portal_code} />
                <span className="flex-1 font-medium">{a.company_name}</span>
                <span className="hidden font-mono text-xs text-slate-500 md:block">{a.tender_no}</span>
                <StatusBadge status={a.status} />
                <span className="w-8 text-right font-bold tabular-nums">{a.score}</span>
                <RiskBadge risk={a.risk} />
              </Link>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
