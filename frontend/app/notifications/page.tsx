"use client";

import { useEffect, useState } from "react";
import { PageTitle, RequireAuth } from "@/components/ui";
import { usePrefs } from "@/components/Providers";
import { api, type Notification } from "@/lib/api";

function Notifications() {
  const { t } = usePrefs();
  const [items, setItems] = useState<Notification[]>([]);

  useEffect(() => {
    api<Notification[]>("/notifications").then(setItems).catch(() => {});
  }, []);

  async function markRead(id: number) {
    await api(`/notifications/${id}/read`, { method: "PATCH" });
    setItems((xs) => xs.map((x) => (x.id === id ? { ...x, is_read: true } : x)));
  }

  return (
    <div className="max-w-3xl">
      <PageTitle title={t("nav_notifications")} />
      <div className="space-y-3">
        {items.map((n) => (
          <div key={n.id} className={`card flex items-start gap-3 ${n.is_read ? "opacity-60" : "border-l-4 border-l-brand-600"}`}>
            <div className="flex-1">
              <div className="font-semibold">{n.title}</div>
              <div className="text-sm text-slate-600 dark:text-slate-400">{n.body}</div>
              <div className="mt-1 text-xs text-slate-400">{new Date(n.created_at).toLocaleString()}</div>
            </div>
            {!n.is_read && <button className="btn-ghost py-1 text-xs" onClick={() => markRead(n.id)}>{t("mark_read")}</button>}
          </div>
        ))}
        {items.length === 0 && <p className="text-slate-500">No notifications.</p>}
      </div>
    </div>
  );
}

export default function NotificationsPage() {
  return (
    <RequireAuth roles={["Super Admin", "Procurement Officer", "Auditor"]}>
      <Notifications />
    </RequireAuth>
  );
}
