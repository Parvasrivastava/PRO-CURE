"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { CollusionGraph } from "@/components/CollusionGraph";
import { PageTitle, PortalBadge, RequireAuth } from "@/components/ui";
import { usePrefs } from "@/components/Providers";
import { api, type Cluster } from "@/lib/api";

function evidenceText(type: string, ev: Record<string, unknown>): string {
  switch (type) {
    case "shared_ip":
      return `IP ${ev.bidder_ip}`;
    case "shared_device":
      return `Device ${ev.device_fingerprint}`;
    case "sequential_emd":
      return `${(ev.instruments as string[]).join(" & ")} (gap ${ev.gap})`;
    case "shared_director":
      return `Director ${ev.director}`;
    case "identical_quote":
      return `Same price ₹${ev.price} on tender ${ev.tender_id}`;
    case "bid_rotation":
      return `${ev.distinct_winners} different members took L1 on ${Object.keys(ev.l1_by_tender as object).length} tenders`;
    default:
      return JSON.stringify(ev);
  }
}

function nameOf(c: Cluster, key: string) {
  const co = c.companies.find((x) => x.key === key);
  return !co ? key : co.restricted ? "restricted bidder" : co.company_name;
}

function Clusters() {
  const { t } = usePrefs();
  const [clusters, setClusters] = useState<Cluster[] | null>(null);
  const [selected, setSelected] = useState<number | null>(null);

  useEffect(() => {
    const wanted = Number(new URLSearchParams(window.location.search).get("cluster")) || null;
    api<Cluster[]>("/hub/collusion/clusters")
      .then((cs) => {
        setClusters(cs);
        setSelected(wanted ?? cs[0]?.id ?? null);
      })
      .catch(() => setClusters([]));
  }, []);

  const c = clusters?.find((x) => x.id === selected) ?? null;

  return (
    <div>
      <PageTitle title={t("clusters_title")} sub={t("clusters_sub")} right={<Link href="/hub" className="btn-ghost">← {t("nav_hub")}</Link>} />
      {clusters && clusters.length === 0 && <div className="card text-center text-slate-500">{t("no_clusters")}</div>}

      {clusters && clusters.length > 0 && (
        <div className="grid gap-6 lg:grid-cols-3">
          <div className="space-y-3">
            {clusters.map((x) => (
              <button key={x.id} onClick={() => setSelected(x.id)}
                className={`card w-full text-left ${x.id === selected ? "ring-2 ring-red-500" : ""}`}>
                <div className="flex items-center justify-between">
                  <span className="font-bold">Cluster #{x.id}</span>
                  <span className="flex gap-1">{x.portals.map((p) => <PortalBadge key={p} code={p} />)}</span>
                </div>
                <div className="mt-1 text-sm">{x.companies.length} companies · {x.application_ids.length} bids of your agency{x.restricted_applications ? ` · ${x.restricted_applications} restricted` : ""}</div>
                <div className="mt-2 flex flex-wrap gap-1">
                  {x.signals.map((s) => (
                    <span key={s.type} className="rounded-full bg-red-100 px-2 py-0.5 text-[11px] font-semibold text-red-800 dark:bg-red-900/40 dark:text-red-300">{s.label}</span>
                  ))}
                </div>
              </button>
            ))}
          </div>

          {c && (
            <div className="space-y-6 lg:col-span-2">
              <div className="card">
                <h2 className="mb-1 font-bold">{c.label}</h2>
                <p className="mb-3 text-sm text-slate-600 dark:text-slate-400">
                  Each company looks clean on its own portal. Seen together across {c.portals.join(", ")}, they share infrastructure and people.
                </p>
                <CollusionGraph cluster={c} />
              </div>

              <div className="card">
                <h3 className="mb-3 font-bold">{t("signals")}</h3>
                <ul className="space-y-2 text-sm">
                  {c.edges.map((e, i) => (
                    <li key={i} className="flex flex-wrap gap-2">
                      <span className="rounded bg-slate-100 px-2 py-0.5 text-xs font-semibold dark:bg-slate-800">{e.type.replace("_", " ")}</span>
                      {e.a && e.b && <span className="text-xs text-slate-500">{nameOf(c, e.a)} ↔ {nameOf(c, e.b)}</span>}
                      <span>{evidenceText(e.type, e.evidence)}</span>
                    </li>
                  ))}
                </ul>
              </div>

              <div className="card overflow-x-auto p-0">
                <table className="w-full text-sm">
                  <thead className="bg-slate-100 text-xs uppercase dark:bg-slate-800">
                    <tr><th className="px-3 py-2 text-left">{t("company")}</th><th className="px-3 py-2 text-left">{t("portal")}</th><th className="px-3 py-2 text-left">Bids</th></tr>
                  </thead>
                  <tbody className="divide-y divide-slate-200 dark:divide-slate-700">
                    {c.companies.map((co) => (
                      <tr key={co.key}>
                        <td className="px-3 py-2 font-semibold">{co.company_name}</td>
                        <td className="px-3 py-2"><span className="flex gap-1">{co.portals.map((p) => <PortalBadge key={p} code={p} />)}</span></td>
                        <td className="px-3 py-2">
                          {co.application_ids.map((id) => (
                            <Link key={id} href={`/dashboard/${id}`} className="mr-2 text-brand-700 hover:underline dark:text-brand-100">#{id}</Link>
                          ))}
                          {!!co.restricted_applications && (
                            <span className="text-xs text-slate-500">{co.restricted_applications} at other agencies (restricted)</span>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

export default function CollusionPage() {
  return (
    <RequireAuth>
      <Clusters />
    </RequireAuth>
  );
}
