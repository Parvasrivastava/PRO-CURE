"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api, type AiStatus, type Notification, type Role } from "@/lib/api";
import { Icon, Logo } from "./Brand";
import { useAuth, usePrefs } from "./Providers";
import { AiBadge } from "./ui";

export function Header() {
  const { t, lang, setLang, dark, setDark, font, setFont } = usePrefs();
  const { user, logout } = useAuth();
  const router = useRouter();
  const path = usePathname();
  const [q, setQ] = useState("");
  const [notices, setNotices] = useState<Notification[]>([]);

  const [ai, setAi] = useState<AiStatus | null>(null);

  useEffect(() => {
    if (!user) {
      setNotices([]);
      setAi(null);
      return;
    }
    api<Notification[]>("/notifications").then(setNotices).catch(() => setNotices([]));
    api<AiStatus>("/ai/status").then(setAi).catch(() => setAi(null));
  }, [user]);

  const unread = notices.filter((n) => !n.is_read).length;
  const isActive = (href: string) =>
    href === "/" ? path === "/" : path === href || (href !== "/hub" && path.startsWith(href + "/"));

  const both: Role[] = ["Procurement Officer", "Auditor"];
  const menu: [string, string, Role[]][] = [
    ["/hub", t("nav_hub"), both],
    ["/hub/collusion", t("nav_collusion"), both],
    ["/verify", t("nav_verify"), ["Procurement Officer"]],
    ["/review", t("nav_review"), both],
    ["/dashboard", t("nav_dashboard"), both],
    ["/admin/users", t("nav_users"), ["Super Admin"]],
    ["/audit", t("nav_audit"), ["Auditor", "Super Admin"]],
    ["/support", t("nav_support"), ["Super Admin", ...both]],
  ];
  // Primary (uppercase) menu: only what the signed-in role can open
  const primary = menu.filter(([, , roles]) => user && roles.includes(user.role));
  // Secondary quick links
  const quick: [string, string][] = user
    ? [["/", t("nav_home")], ...primary.slice(0, 4).map(([h, l]) => [h, l] as [string, string]), ["/notifications", t("nav_notifications")]]
    : [["/", t("nav_home")], ["/login", t("login")]];

  return (
    <header className="no-print">
      {/* Accessibility / utility bar */}
      <div className="border-b border-white/5 bg-[#0a1230] text-[12px] text-slate-300">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-2 px-4 py-1.5">
          <div className="flex flex-wrap items-center gap-4">
            <button
              className="flex items-center gap-1.5 rounded border border-white/25 px-2 py-0.5 text-white hover:border-saffron"
              onClick={() => setLang(lang === "en" ? "hi" : "en")}
              aria-label="Switch language"
            >
              <Icon name="globe" size={13} /> {lang === "en" ? "English" : "हिन्दी"} <span className="opacity-60">⇄</span>
            </button>
            <button onClick={() => setDark(!dark)} className="flex items-center gap-1.5 hover:text-white">
              <span className={`h-3 w-3 rounded-full border ${dark ? "border-saffron bg-saffron" : "border-slate-400 bg-slate-500"}`} />
              {t("dark_mode")}
            </button>
            <div className="flex items-center gap-1.5" role="group" aria-label="Font size">
              <span className="hidden sm:inline">Font Size:</span>
              {(["sm", "md", "lg"] as const).map((f, i) => (
                <button
                  key={f}
                  onClick={() => setFont(f)}
                  aria-pressed={font === f}
                  className={`px-1 font-bold ${font === f ? "text-saffron" : "hover:text-white"} ${["text-[11px]", "text-[13px]", "text-[15px]"][i]}`}
                >
                  {["A-", "A", "A+"][i]}
                </button>
              ))}
            </div>
            <a href="#main" className="hidden text-slate-400 hover:text-white md:inline">Skip to Main Content</a>
          </div>
          <div className="flex items-center gap-4">
            <Link href={user ? "/support" : "/login"} className="flex items-center gap-1.5 hover:text-white">
              <span className="inline-block h-2 w-3 rounded-sm bg-saffron" /> {t("raise_ticket")}
            </Link>
            <Link href="/notifications" className="hidden hover:text-white sm:inline">Alerts &amp; Help</Link>
          </div>
        </div>
      </div>

      {/* Identity + primary menu */}
      <div className="bg-gradient-to-r from-brand-950 via-brand-900 to-brand-950 text-white">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-x-4 gap-y-3 px-4 py-3">
          <Link href="/" className="flex items-center gap-3">
            <span className="rounded-full bg-white/5 p-0.5 ring-1 ring-white/15">
              <Logo size={46} />
            </span>
            <span className="leading-tight">
              <span className="block font-[family-name:var(--font-display)] text-2xl font-bold tracking-wide">
                <span className="text-brand-200">PRO</span>
                <span className="text-saffron">-</span>
                <span className="text-[#4ade80]">CURE</span>
              </span>
              <span className="block text-[12px] font-medium text-slate-200">Cross-Portal Compliance Hub</span>
              <span className="block text-[10px] text-slate-400">Efficiency · Transparency · Integrity</span>
            </span>
          </Link>

          <nav aria-label="Primary" className="flex flex-wrap items-center gap-x-1">
            {primary.map(([href, label]) => (
              <Link
                key={href}
                href={href}
                aria-current={isActive(href) ? "page" : undefined}
                className={`relative rounded px-2 py-2 text-[12px] font-bold uppercase tracking-wide transition hover:text-saffron ${
                  isActive(href) ? "text-saffron" : "text-slate-100"
                }`}
              >
                {label}
                {isActive(href) && <span className="absolute inset-x-2 -bottom-0.5 h-0.5 rounded bg-saffron" />}
              </Link>
            ))}
          </nav>

          <div className="ml-auto flex flex-wrap items-center gap-2.5">
            {user && user.role !== "Super Admin" && <form
              role="search"
              className="relative"
              onSubmit={(e) => {
                e.preventDefault();
                router.push(`/dashboard?q=${encodeURIComponent(q)}`);
              }}
            >
              <input
                className="w-36 rounded-full border border-white/25 bg-white/5 py-2 pl-4 pr-10 text-sm text-white placeholder:text-slate-400 outline-none transition focus:border-saffron focus:bg-white/10"
                value={q}
                onChange={(e) => setQ(e.target.value)}
                placeholder={t("search_placeholder")}
                aria-label={t("search_placeholder")}
              />
              <button className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-300 hover:text-saffron" aria-label="Search">
                <Icon name="search" size={17} />
              </button>
            </form>}
            {user ? (
              <>
                <Link href="/profile" title={user.agency?.name} className="flex items-center gap-2 text-sm hover:text-saffron">
                  <span className="flex h-8 w-8 items-center justify-center rounded-full bg-saffron font-bold text-brand-950">
                    {user.name.charAt(0)}
                  </span>
                  <span className="hidden leading-tight xl:block">
                    <span className="block font-semibold">{user.name.split(" ")[0]}</span>
                    <span className="block text-[10px] uppercase tracking-wider text-slate-400">{user.role}</span>
                  </span>
                </Link>
                <button
                  className="btn border border-white/30 py-1.5 text-white hover:border-saffron hover:text-saffron"
                  onClick={async () => { await logout(); router.push("/login"); }}
                >
                  {t("logout")}
                </button>
              </>
            ) : (
              <>
                <Link href="/login" className="btn-saffron py-1.5">{t("login")}</Link>
              </>
            )}
          </div>
        </div>
      </div>

      {/* Quick links bar */}
      <div className="border-y border-white/5 bg-[#0d1117] text-sm text-slate-200">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center px-4">
          <span className="mr-2 flex items-center gap-2 border-r border-white/10 py-2.5 pr-4 font-bold text-white">
            <Icon name="menu" size={16} /> Quick Links
          </span>
          {quick.map(([href, label]) => (
            <Link
              key={href + label}
              href={href}
              className={`px-3 py-2.5 transition hover:text-saffron ${path === href ? "font-semibold text-saffron" : ""}`}
            >
              {label}
            </Link>
          ))}
          <div className="ml-auto flex items-center gap-4 py-1.5">
            <AiBadge mode={ai?.mode} model={ai?.model} />
            {user && <><Link
              href="/notifications"
              className="flex items-center gap-2 rounded-full bg-saffron px-3 py-1 text-xs font-bold text-brand-950 shadow-[0_0_14px_-3px_rgba(255,153,51,0.8)] hover:brightness-110"
            >
              <span className="live-dot h-1.5 w-1.5 rounded-full bg-brand-950" /> New on PRO-cure
            </Link>
            <Link href="/notifications" className="relative text-slate-300 hover:text-saffron" aria-label={t("nav_notifications")}>
              <Icon name="bell" size={19} />
              {unread > 0 && (
                <span className="absolute -right-2 -top-2 rounded-full bg-red-600 px-1.5 text-[10px] font-bold text-white">{unread}</span>
              )}
            </Link></>}
          </div>
        </div>
      </div>

      {/* Notice ticker */}
      {notices.length > 0 && (
        <div className="flex items-stretch border-b border-slate-200 bg-white text-[13px] text-slate-800 dark:border-white/5 dark:bg-[#111827] dark:text-slate-200">
          <span className="flex shrink-0 items-center bg-black px-3 text-xs font-extrabold uppercase tracking-wider text-white">Notice</span>
          <div className="overflow-hidden whitespace-nowrap py-2">
            <div className="ticker inline-block">
              {notices.map((n) => (
                <span key={n.id} className="mx-4">
                  {n.title}: {n.body} <span className="mx-3 text-slate-400">|</span>
                </span>
              ))}
            </div>
          </div>
        </div>
      )}
    </header>
  );
}
