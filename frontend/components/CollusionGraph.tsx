"use client";

import { useRouter } from "next/navigation";
import type { Cluster } from "@/lib/api";
import { PORTAL_COLORS } from "./ui";

const EDGE_COLORS: Record<string, string> = {
  shared_ip: "#dc2626",
  shared_device: "#ea580c",
  sequential_emd: "#7c3aed",
  shared_director: "#0891b2",
  identical_quote: "#ca8a04",
};

/** Companies on a circle; one curved edge per signal between two companies. */
export function CollusionGraph({ cluster }: { cluster: Cluster }) {
  const router = useRouter();
  const W = 560, H = 380, cx = W / 2, cy = H / 2 + 6, R = 120;
  const n = cluster.companies.length;
  const pos = new Map(
    cluster.companies.map((c, i) => {
      const a = -Math.PI / 2 + (2 * Math.PI * i) / n;
      return [c.key, { x: cx + R * Math.cos(a), y: cy + R * Math.sin(a) }] as const;
    }),
  );
  const pairEdges = cluster.edges.filter((e) => e.a && e.b && pos.has(e.a) && pos.has(e.b));
  const seenPair = new Map<string, number>();
  const rotation = cluster.edges.find((e) => e.type === "bid_rotation");

  return (
    <div>
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label="Collusion graph">
        {pairEdges.map((e, i) => {
          const p = pos.get(e.a!)!, q = pos.get(e.b!)!;
          const pair = [e.a, e.b].sort().join("|");
          const k = seenPair.get(pair) ?? 0;
          seenPair.set(pair, k + 1);
          const mx = (p.x + q.x) / 2, my = (p.y + q.y) / 2;
          const dx = q.x - p.x, dy = q.y - p.y, len = Math.hypot(dx, dy) || 1;
          const off = (k - 1.5) * 22;
          const qx = mx + (-dy / len) * off, qy = my + (dx / len) * off;
          return (
            <path key={i} d={`M${p.x} ${p.y} Q${qx} ${qy} ${q.x} ${q.y}`} fill="none" stroke={EDGE_COLORS[e.type] ?? "#64748b"} strokeWidth={2.2} opacity={0.8}>
              <title>{e.type}: {JSON.stringify(e.evidence)}</title>
            </path>
          );
        })}
        {rotation && (
          <circle cx={cx} cy={cy} r={R + 34} fill="none" stroke="#dc2626" strokeDasharray="6 6" strokeWidth={1.5}>
            <title>Bid rotation: {JSON.stringify(rotation.evidence)}</title>
          </circle>
        )}
        {cluster.companies.map((c) => {
          const p = pos.get(c.key)!;
          return (
            <g key={c.key} className={c.application_ids.length ? "cursor-pointer" : ""} onClick={() => c.application_ids.length && router.push(`/dashboard/${c.application_ids[0]}`)}>
              <circle cx={p.x} cy={p.y} r={30} fill="white" stroke="#0f2557" strokeWidth={2} />
              {c.portals.map((code, j) => (
                <circle key={code} cx={p.x - ((c.portals.length - 1) * 9) / 2 + j * 9} cy={p.y + 8} r={4} fill={PORTAL_COLORS[code] ?? "#475569"} />
              ))}
              <text x={p.x} y={p.y - 2} textAnchor="middle" fontSize="11" fontWeight="700" fill="#0f2557">
                {c.restricted ? "Restricted" : c.company_name.split(" ")[0]}
              </text>
              <text x={p.x} y={p.y + 46} textAnchor="middle" fontSize="10" fill="currentColor" opacity={0.7}>
                {c.restricted ? "other agency" : `${c.application_ids.length} bid(s)`}
              </text>
            </g>
          );
        })}
        {rotation && (
          <text x={cx} y={22} textAnchor="middle" fontSize="11" fill="#dc2626" fontWeight="600">
            dashed ring = bid rotation (L1 taken in turns)
          </text>
        )}
      </svg>
      <div className="flex flex-wrap gap-3 text-xs">
        {Object.entries(EDGE_COLORS)
          .filter(([k]) => cluster.edges.some((e) => e.type === k))
          .map(([k, c]) => (
            <span key={k} className="flex items-center gap-1">
              <span className="inline-block h-1 w-5 rounded" style={{ backgroundColor: c }} /> {k.replace("_", " ")}
            </span>
          ))}
        <span className="text-slate-500">· dots inside a node = portals the company bid on</span>
      </div>
    </div>
  );
}
