"""Cross-portal collusion detection.

Looks at ALL applications from ALL portals together. Companies (keyed by PAN)
are nodes; a shared signal between two different companies is an edge.
Connected groups of 2+ companies become clusters. Bid rotation is then
checked inside each cluster.

Pure functions: pass in application dicts, get clusters back.
"""
import re
from collections import defaultdict
from itertools import combinations

SIGNAL_LABELS = {
    "shared_ip": "Same IP address",
    "shared_device": "Same device fingerprint",
    "sequential_emd": "Consecutive EMD instruments",
    "shared_director": "Common director",
    "identical_quote": "Identical quoted price",
    "bid_rotation": "Bid rotation (L1 taken in turns)",
}
EMD_GAP = 5
ROTATION_MIN_TENDERS = 3
_EMD_RE = re.compile(r"^(.*?)(\d+)$")


def _company_key(app: dict) -> str:
    return (app.get("pan_hash") or app.get("pan") or app.get("company_name") or f"app-{app['id']}").strip().upper()


def _norm(s: str) -> str:
    return " ".join((s or "").lower().split())


class _DSU:
    def __init__(self):
        self.parent = {}

    def find(self, x):
        self.parent.setdefault(x, x)
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a, b):
        self.parent[self.find(a)] = self.find(b)


def _pairwise_edges(apps: list[dict]) -> list[dict]:
    """Edges between DIFFERENT companies. Each edge: {type, a, b, evidence}."""
    edges = []

    def by_value(field, signal):
        groups = defaultdict(set)
        for a in apps:
            v = (a.get(field) or "").strip()
            if v:
                groups[v].add(_company_key(a))
        for value, companies in groups.items():
            for x, y in combinations(sorted(companies), 2):
                edges.append({"type": signal, "a": x, "b": y, "evidence": {field: value}})

    by_value("bidder_ip", "shared_ip")
    by_value("device_fingerprint", "shared_device")

    # Sequential EMD instruments (same prefix, numeric suffix within EMD_GAP)
    parsed = []
    for a in apps:
        m = _EMD_RE.match((a.get("emd_instrument_no") or "").strip())
        if m:
            parsed.append((m.group(1), int(m.group(2)), a.get("emd_instrument_no"), _company_key(a)))
    seen = set()
    for (p1, n1, raw1, c1), (p2, n2, raw2, c2) in combinations(parsed, 2):
        if c1 != c2 and p1 == p2 and abs(n1 - n2) <= EMD_GAP:
            pair = tuple(sorted((c1, c2)))
            if pair not in seen:
                seen.add(pair)
                edges.append({"type": "sequential_emd", "a": pair[0], "b": pair[1],
                              "evidence": {"instruments": sorted([raw1, raw2]), "gap": abs(n1 - n2)}})

    # Shared directors
    director_map = defaultdict(set)
    display = {}
    for a in apps:
        for d in a.get("directors") or []:
            key = (a.get("director_keys") or {}).get(d) or _norm(d)  # keyed hash when provided
            director_map[key].add(_company_key(a))
            display[key] = d
    for dn, companies in director_map.items():
        for x, y in combinations(sorted(companies), 2):
            edges.append({"type": "shared_director", "a": x, "b": y, "evidence": {"director": display[dn]}})

    # Identical quotes on the same tender
    quotes = defaultdict(set)
    for a in apps:
        if a.get("quoted_price") is not None:
            quotes[(a["tender_id"], float(a["quoted_price"]))].add(_company_key(a))
    for (tender_id, price), companies in quotes.items():
        for x, y in combinations(sorted(companies), 2):
            edges.append({"type": "identical_quote", "a": x, "b": y,
                          "evidence": {"tender_id": tender_id, "price": price}})

    # De-duplicate identical (type, a, b) edges, keep first evidence
    unique = {}
    for e in edges:
        unique.setdefault((e["type"], e["a"], e["b"]), e)
    return list(unique.values())


def _l1_winners(apps: list[dict]) -> dict:
    """tender_id -> company key with the lowest quoted price."""
    best = {}
    for a in apps:
        if a.get("quoted_price") is None:
            continue
        t = a["tender_id"]
        if t not in best or float(a["quoted_price"]) < float(best[t]["quoted_price"]):
            best[t] = a
    return {t: _company_key(a) for t, a in best.items()}


def scan(apps: list[dict]) -> list[dict]:
    """Return clusters: [{label, companies, application_ids, portals, signals, edges}]."""
    edges = _pairwise_edges(apps)
    dsu = _DSU()
    for e in edges:
        dsu.union(e["a"], e["b"])

    members = defaultdict(set)
    for e in edges:
        members[dsu.find(e["a"])].update((e["a"], e["b"]))

    apps_by_company = defaultdict(list)
    for a in apps:
        apps_by_company[_company_key(a)].append(a)
    winners = _l1_winners(apps)

    clusters = []
    for root, companies in members.items():
        if len(companies) < 2:
            continue
        c_edges = [e for e in edges if dsu.find(e["a"]) == root]
        c_apps = [a for c in companies for a in apps_by_company[c]]

        # Bid rotation inside the cluster
        won = {t: w for t, w in winners.items() if w in companies}
        cluster_tenders = {a["tender_id"] for a in c_apps}
        won = {t: w for t, w in won.items() if t in cluster_tenders}
        if len(won) >= ROTATION_MIN_TENDERS and len(set(won.values())) >= 2:
            c_edges.append({"type": "bid_rotation", "a": None, "b": None,
                            "evidence": {"l1_by_tender": {str(t): w for t, w in sorted(won.items())},
                                         "distinct_winners": len(set(won.values()))}})

        signal_types = sorted({e["type"] for e in c_edges})
        company_rows = []
        for c in sorted(companies):
            first = apps_by_company[c][0]
            company_rows.append({
                "key": c, "company_name": first["company_name"], "pan": first.get("pan"),
                "portals": sorted({a["portal_code"] for a in apps_by_company[c]}),
                "application_ids": sorted(a["id"] for a in apps_by_company[c]),
            })
        clusters.append({
            "label": "Linked bidders: " + ", ".join(r["company_name"] for r in company_rows),
            "companies": company_rows,
            "application_ids": sorted(a["id"] for a in c_apps),
            "portals": sorted({a["portal_code"] for a in c_apps}),
            "signals": [{"type": t, "label": SIGNAL_LABELS[t],
                         "count": sum(1 for e in c_edges if e["type"] == t)} for t in signal_types],
            "edges": c_edges,
        })
    clusters.sort(key=lambda c: (-len(c["companies"]), c["label"]))
    return clusters


def findings_for_cluster(cluster: dict) -> list[dict]:
    """One CRITICAL finding per member application."""
    out = []
    signal_text = ", ".join(s["label"] for s in cluster["signals"])
    for comp in cluster["companies"]:
        for app_id in comp["application_ids"]:
            out.append({
                "application_id": app_id,
                "source": "collusion",
                "type": "collusion_cluster",
                "severity": "CRITICAL",
                "title": f"Linked to {len(cluster['companies']) - 1} other bidder(s) across "
                         f"{', '.join(cluster['portals'])}: {signal_text}",
                "evidence": {"signals": [s["type"] for s in cluster["signals"]],
                             "portals": cluster["portals"],
                             "linked_companies": [c["company_name"] for c in cluster["companies"]
                                                  if c["key"] != comp["key"]]},
            })
    return out
