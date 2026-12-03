"""'Ask GeMMy': a rule-based assistant that answers from live data.

Keyword intents only (no LLM). Each reply can carry actions = links into the app.
"""
import re

import service

GLOSSARY = {
    "mii": ("Make in India (MII): under DPIIT's Public Procurement (Preference to Make in India) Order 2017, "
            "Class-I local suppliers (local content at or above the notified minimum, usually 50%) get purchase "
            "preference. False declarations breach the Code of Integrity under GFR."),
    "emd": ("EMD (Earnest Money Deposit) is a security a bidder pays with the bid. Consecutive EMD instrument "
            "numbers from different bidders suggest they were bought together, a classic cartel signal."),
    "l1": "L1 is the lowest-priced bid among technically qualified bids. It usually wins the contract.",
    "gfr": ("GFR 2017 (General Financial Rules) set the rules for government purchases in India, including "
            "Rule 149 (GeM) and Rule 175 (Code of Integrity)."),
    "curable": ("A curable defect (for example an unsigned balance sheet) can be fixed by asking the bidder for "
                "a clarification. It is not fraud and should not lead to disqualification on its own."),
    "rotation": ("Bid rotation is when linked bidders take turns being L1 across tenders, so each wins some "
                 "contracts while the others bid high on purpose."),
}


def reply(conn, message: str, user: dict | None) -> dict:
    m = (message or "").lower().strip()
    stats = service.hub_stats(conn)
    t = stats["totals"]

    for key, text in GLOSSARY.items():
        if re.search(rf"\b{key}\b", m) or (key == "mii" and "make in india" in m):
            return {"reply": text, "actions": []}

    if "cluster" in m or "cartel" in m or "collusion" in m or "linked" in m:
        clusters = service.list_clusters(conn)
        if not clusters:
            return {"reply": "No collusion clusters right now. Run a cross-portal scan from the Hub page.",
                    "actions": [{"label": "Open Hub", "href": "/hub"}]}
        lines = [f"{len(clusters)} cluster(s) found:"]
        for c in clusters:
            sig = ", ".join(s["label"].lower() for s in c["signals"])
            lines.append(f"• {len(c['companies'])} bidders across {', '.join(c['portals'])}: {sig}.")
        return {"reply": "\n".join(lines), "actions": [{"label": "View clusters", "href": "/hub/collusion"}]}

    if "high" in m and "risk" in m:
        apps = service.list_applications(conn, risk="HIGH")
        names = ", ".join(sorted({a["company_name"] for a in apps})[:6])
        return {"reply": f"{len(apps)} high-risk bid(s). Companies: {names or 'none'}.",
                "actions": [{"label": "Show high-risk bids", "href": "/dashboard?risk=HIGH"}]}

    if "clarification" in m or "defect" in m:
        apps = service.list_applications(conn, status="Clarification Requested")
        return {"reply": f"{len(apps)} bid(s) are waiting for a clarification: "
                         + (", ".join(a["company_name"] for a in apps) or "none") + ".",
                "actions": [{"label": "Open dashboard", "href": "/dashboard?status=Clarification%20Requested"}]}

    why = re.search(r"why .*?(flag|risk|high)", m)
    if why or m.startswith("why"):
        for a in service.list_applications(conn):
            if a["company_name"].lower().split()[0] in m:
                d = service.application_detail(conn, a["id"])
                reasons = [f["title"] for f in d["findings"]] or ["No findings"]
                return {"reply": f"{a['company_name']} ({a['portal_code']}) scored {a['score']} ({a['risk']}). "
                                 "Reasons: " + "; ".join(reasons[:4]),
                        "actions": [{"label": "Open evaluation", "href": f"/dashboard/{a['id']}"}]}
        return {"reply": "Tell me the company name, e.g. 'why was Shreeji flagged?'", "actions": []}

    if "portal" in m or "stat" in m or "how many" in m or "summary" in m:
        per = "; ".join(f"{p['code']}: {p['applications']} bids ({p['risk']['HIGH']} high-risk)"
                        for p in stats["portals"])
        return {"reply": f"{t['applications']} bids evaluated, {t['high_risk']} high-risk, "
                         f"{t['clusters']} collusion cluster(s), average score {t['avg_score']}. {per}.",
                "actions": [{"label": "Open Hub", "href": "/hub"}]}

    if "verify" in m or "submit" in m or "new bid" in m:
        return {"reply": "Use the 3-step wizard: pick portal and tender, enter company details, upload documents.",
                "actions": [{"label": "Verify a bid", "href": "/verify"}]}

    name = f", {user['name'].split()[0]}" if user else ""
    return {"reply": f"Hi{name}! I can answer from live data. Try: 'show clusters', 'how many high-risk bids', "
                     "'why was Shreeji flagged', 'what is MII', 'what is bid rotation'.",
            "actions": [{"label": "Open Hub", "href": "/hub"}, {"label": "Dashboard", "href": "/dashboard"}]}
