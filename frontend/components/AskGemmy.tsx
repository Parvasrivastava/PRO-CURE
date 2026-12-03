"use client";

import Link from "next/link";
import { useState } from "react";
import { api } from "@/lib/api";
import { useAuth, usePrefs } from "./Providers";
import { AiBadge } from "./ui";

interface Msg {
  from: "user" | "bot";
  text: string;
  actions?: { label: string; href: string }[];
  citations?: { source: string; section: string }[];
  mode?: string;
}

const HELLO: Msg = { from: "bot", text: "Namaste! Try: 'What is the MII minimum local content?', 'show clusters', 'how many high-risk bids', 'why was Shreeji flagged'." };

export function AskGemmy() {
  const { user } = useAuth();
  // Signed-in users only; remounting per user clears the conversation on logout.
  return user ? <Chat key={user.id} /> : null;
}

function Chat() {
  const { t } = usePrefs();
  const [open, setOpen] = useState(false);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [msgs, setMsgs] = useState<Msg[]>([HELLO]);

  async function send(text: string) {
    if (!text.trim()) return;
    setMsgs((m) => [...m, { from: "user", text }]);
    setInput("");
    setBusy(true);
    try {
      const open = window.location.pathname.match(/^\/dashboard\/(\d+)/);
      const r = await api<{ reply: string; actions: Msg["actions"]; citations: Msg["citations"]; mode: string }>("/assistant/chat", {
        method: "POST",
        body: JSON.stringify({ message: text, application_id: open ? Number(open[1]) : null }),
      });
      setMsgs((m) => [...m, { from: "bot", text: r.reply, actions: r.actions, citations: r.citations, mode: r.mode }]);
    } catch {
      setMsgs((m) => [...m, { from: "bot", text: "The assistant could not be reached. Is the backend running?" }]);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="no-print fixed bottom-5 right-5 z-50">
      {open && (
        <div className="mb-3 flex h-[28rem] w-80 flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xl dark:border-cyan-300/20 dark:bg-slate-950">
          <div className="flex items-center justify-between border-b border-cyan-300/20 bg-gradient-to-r from-brand-950 to-brand-800 px-4 py-3 text-white">
            <span className="flex items-center gap-2 font-semibold"><span className="live-dot h-2 w-2 rounded-full bg-cyan-400" />{t("ask_gemmy")}</span>
            <button onClick={() => setOpen(false)} aria-label="Close">✕</button>
          </div>
          <div className="flex-1 space-y-3 overflow-y-auto p-3 text-sm">
            {msgs.map((m, i) => (
              <div key={i} className={m.from === "user" ? "text-right" : ""}>
                <div
                  className={`inline-block max-w-[90%] whitespace-pre-line rounded-xl px-3 py-2 text-left ${
                    m.from === "user" ? "bg-brand-600 text-white" : "bg-slate-100 dark:bg-slate-800"
                  }`}
                >
                  {m.text}
                </div>
                {m.citations && m.citations.length > 0 && (
                  <div className="mt-1 text-[11px] text-slate-500">
                    {m.citations.map((c) => <div key={c.source + c.section}>Source: {c.source} › {c.section}</div>)}
                  </div>
                )}
                {m.mode && <div className="mt-1"><AiBadge mode={m.mode} /></div>}
                {m.actions && m.actions.length > 0 && (
                  <div className="mt-1 flex flex-wrap gap-1">
                    {m.actions.map((a) => (
                      <Link key={a.href} href={a.href} className="rounded-full border border-brand-600 px-2 py-0.5 text-xs text-brand-700 dark:text-brand-100">
                        {a.label}
                      </Link>
                    ))}
                  </div>
                )}
              </div>
            ))}
            {busy && <div className="text-xs text-slate-400">…</div>}
          </div>
          <form
            className="flex gap-2 border-t border-slate-200 p-2 dark:border-slate-700"
            onSubmit={(e) => {
              e.preventDefault();
              send(input);
            }}
          >
            <input className="input" value={input} onChange={(e) => setInput(e.target.value)} placeholder={t("ask_placeholder")} />
            <button className="btn-primary px-3" disabled={busy}>{t("send")}</button>
          </form>
        </div>
      )}
      <button onClick={() => setOpen(!open)} className="ml-auto flex items-center gap-2 rounded-full bg-gradient-to-r from-brand-700 to-brand-500 py-1.5 pl-1.5 pr-5 font-bold text-white shadow-[0_8px_24px_-6px_rgba(29,71,194,0.7)] ring-1 ring-white/20 transition hover:brightness-110">
        <span className="flex h-9 w-9 items-center justify-center rounded-full bg-brand-950 text-[11px] font-extrabold text-saffron ring-2 ring-white/20">AI</span>
        {t("ask_gemmy")}
        <span className="flex items-center gap-1 text-[11px] font-medium text-brand-100"><span className="live-dot h-1.5 w-1.5 rounded-full bg-green-400" />Live</span>
      </button>
    </div>
  );
}
