"use client";

import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { api, ApiError, getToken, setToken, UNAUTHORIZED_EVENT, type User } from "@/lib/api";
import { translate, type Key, type Lang } from "@/lib/i18n";

type FontScale = "sm" | "md" | "lg";

interface PrefsCtx {
  lang: Lang;
  setLang: (l: Lang) => void;
  dark: boolean;
  setDark: (d: boolean) => void;
  font: FontScale;
  setFont: (f: FontScale) => void;
  t: (k: Key) => string;
}

interface AuthCtx {
  user: User | null;
  ready: boolean;
  login: (email: string, password: string, totp?: string) => Promise<LoginResult>;
  firstLogin: (setupToken: string, totp: string, newPassword?: string) => Promise<User>;
  logout: () => Promise<void>;
  refresh: () => Promise<void>;
  isOfficer: boolean;
}

export type LoginResult =
  | { status: "ok"; user: User }
  | { status: "totp_required" }
  | { status: "setup_required"; setup_token: string; must_change_password: boolean; totp_required: boolean; totp: { secret: string; otpauth_uri: string } | null };

const IDLE_MS = 15 * 60 * 1000;

const Prefs = createContext<PrefsCtx | null>(null);
const Auth = createContext<AuthCtx | null>(null);

function readPref<T extends string>(key: string, fallback: T): T {
  try {
    return (localStorage.getItem(key) as T | null) ?? fallback;
  } catch {
    return fallback;
  }
}
function writePref(key: string, value: string) {
  try {
    localStorage.setItem(key, value);
  } catch {
    /* storage unavailable */
  }
}

export function Providers({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState<Lang>("en");
  const [dark, setDarkState] = useState(false);
  const [font, setFontState] = useState<FontScale>("md");
  const [user, setUser] = useState<User | null>(null);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    setLangState(readPref<Lang>("gem_lang", "en"));
    setDarkState(readPref<string>("gem_dark", "0") === "1");
    setFontState(readPref<FontScale>("gem_font", "md"));
  }, []);

  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
    document.documentElement.dataset.font = font;
    document.documentElement.lang = lang;
  }, [dark, font, lang]);

  const refresh = useCallback(async () => {
    if (!getToken()) {
      setUser(null);
      setReady(true);
      return;
    }
    try {
      setUser(await api<User>("/auth/me"));
    } catch (err) {
      // Only a rejected session signs the officer out, not a slow or restarting server.
      if (err instanceof ApiError && err.status === 401) {
        setToken(null);
        setUser(null);
      }
    } finally {
      setReady(true);
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  useEffect(() => {
    const gone = () => setUser(null);
    window.addEventListener(UNAUTHORIZED_EVENT, gone);
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, gone);
  }, []);

  // Idle sessions: the token lasts 15 minutes and is renewed only while the officer is active.
  useEffect(() => {
    if (!user) return;
    let lastActivity = Date.now();
    let lastRefresh = 0;
    const touch = () => {
      lastActivity = Date.now();
    };
    const events = ["pointerdown", "keydown", "scroll", "pointermove"];
    events.forEach((e) => window.addEventListener(e, touch, { passive: true }));
    const timer = setInterval(async () => {
      const now = Date.now();
      if (now - lastActivity >= IDLE_MS) {
        setToken(null);
        setUser(null);
      } else if (lastActivity > lastRefresh && now - lastRefresh > 60_000) {
        lastRefresh = now;
        try {
          const r = await api<{ access_token: string }>("/auth/refresh", { method: "POST" });
          setToken(r.access_token);
        } catch {
          /* a 401 is handled by the unauthorized event */
        }
      }
    }, 15_000);
    return () => {
      clearInterval(timer);
      events.forEach((e) => window.removeEventListener(e, touch));
    };
  }, [user]);

  const prefs: PrefsCtx = {
    lang,
    setLang: (l) => {
      setLangState(l);
      writePref("gem_lang", l);
    },
    dark,
    setDark: (d) => {
      setDarkState(d);
      writePref("gem_dark", d ? "1" : "0");
    },
    font,
    setFont: (f) => {
      setFontState(f);
      writePref("gem_font", f);
    },
    t: (k) => translate(lang, k),
  };

  const auth: AuthCtx = {
    user,
    ready,
    isOfficer: user?.role === "Procurement Officer",
    refresh,
    login: async (email, password, totp) => {
      const r = await api<LoginResult & { access_token?: string }>("/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password, totp: totp || null }),
      });
      if (r.status === "ok") {
        setToken(r.access_token!);
        setUser(r.user);
      }
      return r;
    },
    firstLogin: async (setupToken, totp, newPassword) => {
      const r = await api<{ access_token: string; user: User }>("/auth/first-login", {
        method: "POST",
        headers: { Authorization: `Bearer ${setupToken}` },
        body: JSON.stringify({ totp, new_password: newPassword || null }),
      });
      setToken(r.access_token);
      setUser(r.user);
      return r.user;
    },
    logout: async () => {
      try {
        if (getToken()) await api("/auth/logout", { method: "POST" });
      } catch {
        /* already signed out on the server */
      }
      setToken(null);
      setUser(null);
    },
  };

  return (
    <Prefs.Provider value={prefs}>
      <Auth.Provider value={auth}>{children}</Auth.Provider>
    </Prefs.Provider>
  );
}

export function usePrefs() {
  const ctx = useContext(Prefs);
  if (!ctx) throw new Error("usePrefs outside Providers");
  return ctx;
}

export function useAuth() {
  const ctx = useContext(Auth);
  if (!ctx) throw new Error("useAuth outside Providers");
  return ctx;
}
