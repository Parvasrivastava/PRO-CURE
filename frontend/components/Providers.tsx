"use client";

import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { api, getToken, setToken, type User } from "@/lib/api";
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
  login: (email: string, password: string) => Promise<User>;
  signup: (data: { name: string; email: string; password: string; role: string; organization?: string }) => Promise<User>;
  logout: () => void;
  refresh: () => Promise<void>;
  isOfficer: boolean;
}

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
    } catch {
      setToken(null);
      setUser(null);
    } finally {
      setReady(true);
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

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
    login: async (email, password) => {
      const r = await api<{ access_token: string; user: User }>("/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });
      setToken(r.access_token);
      setUser(r.user);
      return r.user;
    },
    signup: async (data) => {
      const r = await api<{ access_token: string; user: User }>("/auth/signup", {
        method: "POST",
        body: JSON.stringify(data),
      });
      setToken(r.access_token);
      setUser(r.user);
      return r.user;
    },
    logout: () => {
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
