"""'Ask GeMMy': Gemini answers grounded in backend/knowledge/ and the officer's own live data.

Retrieval is plain TF-IDF in pure Python (top 5 chunks). Without Gemini, the
rule-based replies below are the offline fallback, and rule questions are
answered by quoting the best-matching passage with a citation.

Privacy: only the officer's agency data is used, and never document files,
PANs, GSTINs or director names. PAN/GSTIN-like strings in questions are masked.
"""
import math
import os
import re
from collections import Counter
from functools import lru_cache

import gemini_client
import service

KNOWLEDGE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "knowledge")
TOP_K = 5
MIN_SCORE = 0.12
_STOP = set("a an and are as at be by for from how i in is it its me must of on or our tell the their there this to "
            "what when which who why with does do can show about rule rules please".split())
_ID_RE = re.compile(r"\b(?:[0-9]{2})?[A-Z]{5}[0-9]{4}[A-Z](?:[0-9A-Z]{3})?\b", re.I)


def _tokens(text: str) -> list[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return [w[:-1] if len(w) > 3 and w.endswith("s") else w for w in words if w not in _STOP]


@lru_cache(maxsize=1)
def _index():
    chunks = []
    for name in sorted(os.listdir(KNOWLEDGE_DIR)):
        if not name.endswith(".txt"):
            continue
        with open(os.path.join(KNOWLEDGE_DIR, name), encoding="utf-8") as fh:
            text = fh.read()
        title = text.splitlines()[0].lstrip("# ").strip()
        for part in re.split(r"^## ", text, flags=re.M)[1:]:
            section, _, body = part.partition("\n")
            chunks.append({"source": name, "section": section.strip(), "text": body.strip(), "title": title})
    tfs = [Counter(_tokens(f"{c['title']} {c['section']} {c['section']} {c['text']}")) for c in chunks]
    df = Counter(t for tf in tfs for t in tf)
    idf = {t: math.log((1 + len(chunks)) / (1 + n)) + 1 for t, n in df.items()}
    vectors = []
    for tf in tfs:
        v = {t: (1 + math.log(n)) * idf[t] for t, n in tf.items()}
        norm = math.sqrt(sum(x * x for x in v.values())) or 1
        vectors.append({t: x / norm for t, x in v.items()})
    return chunks, vectors, idf


def retrieve(question: str, k: int = TOP_K) -> list[dict]:
    chunks, vectors, idf = _index()
    q = Counter(_tokens(question))
    qv = {t: n * idf.get(t, math.log(1 + len(chunks)) + 1) for t, n in q.items()}
    norm = math.sqrt(sum(x * x for x in qv.values())) or 1
    scored = sorted(((sum(qv[t] / norm * v.get(t, 0) for t in qv), i) for i, v in enumerate(vectors)), reverse=True)
    return [{**{key: chunks[i][key] for key in ("source", "section", "text")}, "score": round(s, 3)}
            for s, i in scored[:k] if s >= MIN_SCORE]


def _bid_chunk(conn, app_id: int, agency_id) -> dict:
    d = service.application_detail(conn, app_id, agency_id)
    findings = "; ".join(f"{f['severity']} {f['title']} [review: {f['review_status']}]" for f in d["findings"]) or "none"
    return {"source": "live data", "section": f"bid #{d['id']} {d['company_name']}",
            "text": f"{d['company_name']} on {d['portal_code']} tender {d['tender']['tender_no']} scored {d['score']} "
                    f"with {d['risk']} risk. Status: {d['status']}. Recommendation: {d['recommendation']}. "
                    f"Findings: {findings}."}


def live_context(conn, message: str, agency_id, app_id=None) -> tuple[list[dict], list[dict]]:
    """Return (chunks, actions) of live data relevant to the question, scoped to the agency."""
    m = message.lower()
    chunks, actions = [], []
    apps = service.list_applications(conn, agency_id)
    target = app_id
    if not target:
        for a in apps:
            first = a["company_name"].lower().split()[0]
            if len(first) > 3 and re.search(rf"\b{re.escape(first)}\b", m):
                target = a["id"]
                break
    if target and (app_id is None or re.search(r"this|why|finding|score|risk|bid|flag", m)):
        chunks.append(_bid_chunk(conn, target, agency_id))
        actions.append({"label": "Open evaluation", "href": f"/dashboard/{target}"})
    if re.search(r"cluster|cartel|collusion|linked", m):
        clusters = service.list_clusters(conn, agency_id)
        lines = [f"Cluster across {', '.join(c['portals'])} with {len(c['companies'])} bidders: "
                 f"{', '.join(x['company_name'] for x in c['companies'])}. Signals: "
                 f"{', '.join(s['label'] for s in c['signals'])}." for c in clusters]
        chunks.append({"source": "live data", "section": "collusion clusters",
                       "text": " ".join(lines) or "No collusion clusters involve your agency's bids right now."})
        actions.append({"label": "View clusters", "href": "/hub/collusion"})
    if re.search(r"how many|stat|summary|high.risk|clarification|pending|review", m):
        t = service.hub_stats(conn, agency_id)["totals"]
        high = ", ".join(a["company_name"] for a in apps if a["risk"] == "HIGH") or "none"
        clar = ", ".join(a["company_name"] for a in apps if a["status"] == "Clarification Requested") or "none"
        chunks.append({"source": "live data", "section": "agency statistics",
                       "text": f"Your agency has {t['applications']} bids evaluated, {t['high_risk']} high-risk, "
                               f"{t['clusters']} collusion cluster(s), average score {t['avg_score']}. High-risk: {high}. "
                               f"Waiting for clarification: {clar}."})
        actions.append({"label": "Open dashboard", "href": "/dashboard"})
    return chunks, actions


def reply(conn, message: str, user: dict, app_id=None) -> dict:
    agency_id = user["agency_id"] if user["agency_id"] is not None else -1
    question = _ID_RE.sub("[redacted id]", message.strip())
    live, actions = live_context(conn, question, agency_id, app_id)
    rules = retrieve(question)
    if gemini_client.enabled():
        result = gemini_client.answer(question, live + rules)
        if result["mode"] == "gemini":
            return {"reply": result["answer"], "citations": result["citations"], "actions": actions, "mode": "gemini"}
    return _offline(question, live, rules, actions, user)


def _offline(question: str, live: list, rules: list, actions: list, user: dict) -> dict:
    m = question.lower()
    if live:
        return {"reply": "\n\n".join(c["text"] for c in live[:2]),
                "citations": [{"source": c["source"], "section": c["section"]} for c in live[:2]],
                "actions": actions, "mode": "mock"}
    if re.search(r"verify|submit|new bid", m):
        return {"reply": "Open Verify a Bid: enter the bid ID, check the detected portal and its rules, "
                         "add company details and upload the PDFs.",
                "citations": [], "actions": [{"label": "Verify a bid", "href": "/verify"}], "mode": "mock"}
    if re.fullmatch(r"\W*(hi|hello|hey|help|namaste)\W*", m):
        name = user["name"].split()[0]
        return {"reply": f"Hi {name}! Try: 'What is the MII minimum local content?', 'show clusters', "
                         "'how many high-risk bids', 'why was Shreeji flagged'.",
                "citations": [], "actions": [], "mode": "mock"}
    result = gemini_client.answer(question, rules) if not gemini_client.enabled() else None
    if result is None:  # Gemini is configured but failed: quote the best passage ourselves
        result = {"answer": rules[0]["text"], "citations": [{k: rules[0][k] for k in ("source", "section")}]} if rules \
            else {"answer": "I could not find this in the rule documents I have.", "citations": []}
    return {"reply": result["answer"], "citations": result["citations"], "actions": [], "mode": "mock"}
