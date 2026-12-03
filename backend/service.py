"""Business logic on top of SQLite. Routes in main.py stay thin and call these.

Agency scoping: every read that returns application data takes `agency_id`.
None means "system" (seed, portal ingest, collusion scan) and must never be
passed for a logged-in officer or auditor.

Encryption at rest: pan, gstin, directors, signatory_name, finding evidence,
AI output and cluster details are vault-encrypted. *_hash columns hold keyed
hashes so search and collusion matching still work.
"""
import json

import ai_checks
import audit
import collusion
import compliance
import gemini_client
import portals
import vault
from db import dumps, now_iso, row_to_dict, rows_to_dicts

APP_FIELDS = [
    "tender_id", "portal_code", "bidder_user_id", "company_name", "pan", "gstin", "udyam_no",
    "is_startup", "declared_local_content_pct", "signatory_name", "directors", "bidder_ip",
    "device_fingerprint", "emd_instrument_no", "quoted_price", "submitted_documents",
    "agency_id", "pan_hash", "gstin_hash", "director_hashes", "bid_id",
]
FINAL_STATUSES = {"Qualified", "Disqualified"}
REVIEW_FIELDS = ("review_status", "reviewed_by", "review_remarks", "reviewed_at")
_HIDDEN = {"pan_hash", "gstin_hash", "director_hashes", "bidder_user_id"}


class NotFound(Exception):
    pass


class BadRequest(Exception):
    pass


class Forbidden(Exception):
    pass


# --- Tenders & rule packs ------------------------------------------------------
def get_tender(conn, tender_id: int) -> dict:
    t = row_to_dict(conn.execute("SELECT * FROM tenders WHERE id=?", (tender_id,)).fetchone())
    if not t:
        raise NotFound(f"Tender {tender_id} not found")
    return t


def tender_by_no(conn, tender_no: str) -> dict | None:
    return row_to_dict(conn.execute("SELECT * FROM tenders WHERE tender_no=?", (tender_no.strip(),)).fetchone())


def pack_for(portal_code: str) -> dict:
    try:
        return portals.rule_pack(portal_code)
    except KeyError:
        return compliance.DEFAULT_PACK


def resolve_bid(conn, bid_id: str, agency_id: int | None) -> dict | None:
    entry = portals.detect(bid_id)
    if not entry:
        return None
    t = tender_by_no(conn, bid_id)
    tender = None
    if t:
        tender = {k: t[k] for k in ("id", "tender_no", "title", "category", "min_local_content_pct",
                                     "estimated_value", "closing_date", "portal_code", "agency_id")}
        tender["your_agency"] = agency_id is None or t.get("agency_id") == agency_id
        tender["agency"] = agency_name(conn, t.get("agency_id"))
    return {"bid_id": bid_id.strip(), "portal": entry, "rules": portals.summary(entry["code"]), "tender": tender}


def agency_name(conn, agency_id) -> str | None:
    if agency_id is None:
        return None
    r = conn.execute("SELECT name FROM agencies WHERE id=?", (agency_id,)).fetchone()
    return r["name"] if r else None


# --- Encryption helpers --------------------------------------------------------
def _seal(app: dict) -> dict:
    """Plain application dict -> row values (encrypted fields + search hashes)."""
    out = dict(app)
    out["pan_hash"] = vault.search_hash(app.get("pan"))
    out["gstin_hash"] = vault.search_hash(app.get("gstin"))
    out["director_hashes"] = sorted({h for h in (vault.search_hash(d) for d in app.get("directors") or []) if h})
    out["pan"] = vault.enc(app.get("pan") or "")
    out["gstin"] = vault.enc(app.get("gstin") or "")
    out["signatory_name"] = vault.enc(app.get("signatory_name") or "")
    out["directors"] = vault.enc(app.get("directors") or [])
    return out


def _open(row) -> dict | None:
    """Row -> decrypted application dict."""
    app = row_to_dict(row)
    if app is None:
        return None
    app["pan"] = vault.dec(app.get("pan")) or ""
    app["gstin"] = vault.dec(app.get("gstin")) or ""
    app["signatory_name"] = vault.dec(app.get("signatory_name")) or None
    app["directors"] = vault.dec_json(app.get("directors"), []) if app.get("directors") else []
    return app


def _public(app: dict) -> dict:
    return {k: v for k, v in app.items() if k not in _HIDDEN}


def _finding_row(row) -> dict:
    f = row_to_dict(row)
    f["evidence"] = vault.dec_json(f.get("evidence"), {}) if isinstance(f.get("evidence"), str) else (f.get("evidence") or {})
    f["ai_raw"] = vault.dec(f["ai_raw"]) if f.get("ai_raw") else None
    return f


def load_findings(conn, app_id: int) -> list[dict]:
    return [_finding_row(r) for r in conn.execute(
        "SELECT * FROM findings WHERE application_id=? ORDER BY source, id", (app_id,)).fetchall()]


def _insert_finding(conn, app_id, f: dict, source: str, cluster_id=None, keep: dict | None = None):
    review = (keep or {}).get((f["type"], f["title"]), {})
    conn.execute(
        "INSERT INTO findings (application_id, cluster_id, source, type, severity, title, evidence, created_at,"
        " review_status, reviewed_by, review_remarks, reviewed_at, ai_raw, confidence, document_id)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (app_id, cluster_id if cluster_id is not None else f.get("cluster_id"), source, f["type"], f["severity"],
         f["title"], vault.enc(f.get("evidence", {})), now_iso(),
         review.get("review_status", "open"), review.get("reviewed_by"), review.get("review_remarks"),
         review.get("reviewed_at"), vault.enc(f["ai_raw"]) if f.get("ai_raw") else None,
         f.get("confidence"), f.get("document_id")),
    )


def _reviews(conn, where: str, params) -> dict:
    """Existing officer decisions, keyed by (type, title), so re-evaluation keeps them."""
    rows = conn.execute(f"SELECT type, title, {', '.join(REVIEW_FIELDS)} FROM findings WHERE {where}"
                        " AND review_status != 'open'", params).fetchall()
    return {(r["type"], r["title"]): dict(r) for r in rows}


def _store_findings(conn, app_id: int, findings: list, source: str = "compliance", document_id=None):
    where, params = "application_id=? AND source=?", [app_id, source]
    if document_id is not None:
        where += " AND document_id=?"
        params.append(document_id)
    keep = _reviews(conn, where, params)
    conn.execute(f"DELETE FROM findings WHERE {where}", params)
    for f in findings:
        _insert_finding(conn, app_id, f, source, keep=keep)


# --- Applications ------------------------------------------------------------
def create_application(conn, data: dict, actor: str, agency_id: int | None = None) -> dict:
    """agency_id: the caller's agency (officer). None = system/portal ingest."""
    tender = get_tender(conn, data["tender_id"])
    if agency_id is not None and tender.get("agency_id") != agency_id:
        raise Forbidden(f"Tender {tender['tender_no']} belongs to another agency")
    portal_code = (data.get("portal_code") or tender["portal_code"]).upper()
    if portal_code != tender["portal_code"]:
        raise BadRequest(f"Tender {tender['tender_no']} belongs to portal {tender['portal_code']}, not {portal_code}")
    if not conn.execute("SELECT 1 FROM portals WHERE code=?", (portal_code,)).fetchone():
        raise BadRequest(f"Unknown portal {portal_code}")

    app = {k: data.get(k) for k in APP_FIELDS}
    app.update(portal_code=portal_code, bidder_user_id=None, agency_id=tender.get("agency_id"),
               bid_id=tender["tender_no"],
               pan=(app.get("pan") or "").strip().upper(), gstin=(app.get("gstin") or "").strip().upper(),
               udyam_no=(app.get("udyam_no") or "").strip().upper() or None,
               directors=[d.strip() for d in app.get("directors") or [] if d and d.strip()],
               submitted_documents=app.get("submitted_documents") or [],
               is_startup=bool(app.get("is_startup")))
    pack = pack_for(portal_code)
    result = compliance.evaluate(app, tender, pack)

    row = _seal(app)
    values = [dumps(row[k]) if k in ("submitted_documents", "director_hashes") else
              (int(row[k]) if k == "is_startup" else row[k]) for k in APP_FIELDS]
    cur = conn.execute(
        f"INSERT INTO applications ({', '.join(APP_FIELDS)}, score, risk, recommendation, status, checks, created_at)"
        f" VALUES ({', '.join('?' * len(APP_FIELDS))}, ?, ?, ?, ?, ?, ?)",
        values + [result["score"], result["risk"], result["recommendation"], result["status"],
                  dumps(result["checks"]), now_iso()],
    )
    app_id = cur.lastrowid
    _store_findings(conn, app_id, result["findings"])
    audit.append(conn, "application", app_id, "evaluated", actor, {
        "portal": portal_code, "tender_no": tender["tender_no"], "company": app["company_name"],
        "rule_pack": pack.get("code"), "score": result["score"], "risk": result["risk"],
        "recommendation": result["recommendation"],
        "documents": [d.get("sha256") for d in app["submitted_documents"]],
    })
    return _public(get_application(conn, app_id))


def _resummarise(conn, app_id: int):
    """Recompute score/risk/recommendation from ALL findings (compliance + AI + collusion)."""
    app = row_to_dict(conn.execute("SELECT checks, status FROM applications WHERE id=?", (app_id,)).fetchone())
    fs = load_findings(conn, app_id)
    s = compliance.summarise(app["checks"], fs)
    status = app["status"] if app["status"] in FINAL_STATUSES else s["status"]
    if any(f["review_status"] == "rejected" and f.get("document_id") for f in fs) and status not in FINAL_STATUSES:
        status = "Clarification Requested"
    conn.execute("UPDATE applications SET score=?, risk=?, recommendation=?, status=? WHERE id=?",
                 (s["score"], s["risk"], s["recommendation"], status, app_id))


def reevaluate(conn, app_id: int, actor: str, reason: str = "re-evaluated") -> dict:
    app = get_application(conn, app_id)
    tender = get_tender(conn, app["tender_id"])
    result = compliance.evaluate(app, tender, pack_for(app["portal_code"]))
    conn.execute("UPDATE applications SET checks=? WHERE id=?", (dumps(result["checks"]), app_id))
    _store_findings(conn, app_id, result["findings"])
    _resummarise(conn, app_id)
    updated = get_application(conn, app_id)
    audit.append(conn, "application", app_id, reason, actor,
                 {"score": updated["score"], "risk": updated["risk"],
                  "documents": [d.get("sha256") for d in updated["submitted_documents"]]})
    return updated


def get_application(conn, app_id: int, agency_id: int | None = None) -> dict:
    app = _open(conn.execute("SELECT * FROM applications WHERE id=?", (app_id,)).fetchone())
    if not app:
        raise NotFound(f"Application {app_id} not found")
    if agency_id is not None and app.get("agency_id") != agency_id:
        raise Forbidden("This application belongs to another agency")
    return app


def application_detail(conn, app_id: int, agency_id: int | None = None) -> dict:
    app = get_application(conn, app_id, agency_id)
    app["tender"] = get_tender(conn, app["tender_id"])
    app["agency"] = agency_name(conn, app.get("agency_id"))
    app["rules"] = portals.summary(app["portal_code"]) if app["portal_code"] in {e["code"] for e in portals.registry()} else None
    app["findings"] = load_findings(conn, app_id)
    app["documents"] = list_documents(conn, app_id)
    cluster_ids = {f["cluster_id"] for f in app["findings"] if f.get("cluster_id")}
    app["clusters"] = [get_cluster(conn, cid, agency_id) for cid in sorted(cluster_ids)]
    visible = {c["company_name"] for cl in app["clusters"] for c in cl["companies"] if not c.get("restricted")}
    for f in app["findings"]:
        linked = f["evidence"].get("linked_companies") if isinstance(f["evidence"], dict) else None
        if linked and agency_id is not None:
            shown = [n for n in linked if n in visible]
            hidden = len(linked) - len(shown)
            f["evidence"]["linked_companies"] = shown + ([f"{hidden} bidder(s) at other agencies (restricted)"] if hidden else [])
    return _public(app)


def list_applications(conn, agency_id, portal=None, risk=None, status=None, q=None) -> list[dict]:
    sql = ("SELECT a.*, t.tender_no, t.title AS tender_title FROM applications a "
           "JOIN tenders t ON t.id = a.tender_id WHERE 1=1")
    params = []
    if agency_id is not None:
        sql += " AND a.agency_id=?"
        params.append(agency_id)
    if portal:
        sql += " AND a.portal_code=?"
        params.append(portal.upper())
    if risk:
        sql += " AND a.risk=?"
        params.append(risk.upper())
    if status:
        sql += " AND a.status=?"
        params.append(status)
    if q:
        # PAN / GSTIN are encrypted: exact match through their keyed hash.
        h = vault.search_hash(q)
        sql += " AND (a.company_name LIKE ? OR t.tender_no LIKE ? OR a.pan_hash=? OR a.gstin_hash=?)"
        params += [f"%{q}%", f"%{q}%", h, h]
    sql += " ORDER BY a.id DESC"
    apps = [_open(r) for r in conn.execute(sql, params).fetchall()]
    flagged = {r["application_id"] for r in conn.execute(
        "SELECT DISTINCT application_id FROM findings WHERE source='collusion'").fetchall()}
    for a in apps:
        a["in_cluster"] = a["id"] in flagged
        a.pop("checks", None)
    return [_public(a) for a in apps]


def set_verdict(conn, app_id: int, verdict: str, remarks: str, actor: str, agency_id) -> dict:
    allowed = {"Qualified", "Disqualified", "Clarification Requested", "Pending"}
    if verdict not in allowed:
        raise BadRequest(f"Verdict must be one of {sorted(allowed)}")
    app = get_application(conn, app_id, agency_id)
    conn.execute("UPDATE applications SET status=?, verdict_remarks=? WHERE id=?", (verdict, remarks, app_id))
    audit.append(conn, "application", app_id, f"verdict:{verdict}", actor,
                 {"previous_status": app["status"], "status": verdict, "remarks": remarks})
    return application_detail(conn, app_id, agency_id)


def add_document_metadata(conn, app_id: int, doc: dict, actor: str) -> dict:
    """Document reference without a file (portal ingest / DigiLocker URI)."""
    app = get_application(conn, app_id)
    docs = [d for d in app["submitted_documents"] if d.get("name") != doc["name"]] + [doc]
    conn.execute("UPDATE applications SET submitted_documents=? WHERE id=?", (dumps(docs), app_id))
    audit.append(conn, "application", app_id, "document_uploaded", actor,
                 {"name": doc["name"], "sha256": doc["sha256"], "size": doc.get("size")})
    return reevaluate(conn, app_id, actor)


# --- Encrypted documents + AI extraction ------------------------------------------
DOC_COLUMNS = ("id, application_id, agency_id, name, doc_type, filename, size, sha256, declared_signed, "
               "ai_fields, ai_mode, status, uploaded_by, created_at")


def doc_type_for(portal_code: str, name: str) -> str:
    pack = pack_for(portal_code)
    for d in pack.get("required_documents", []) + pack.get("conditional_documents", []):
        if d["name"] == name:
            return d["doc_type"]
    return "registration"


def _doc_public(row) -> dict:
    d = row_to_dict(row)
    if isinstance(d.get("ai_fields"), str):
        d["ai_fields"] = vault.dec_json(d["ai_fields"], None)
    return d


def list_documents(conn, app_id: int) -> list[dict]:
    return [_doc_public(r) for r in conn.execute(
        f"SELECT {DOC_COLUMNS} FROM documents WHERE application_id=? ORDER BY id", (app_id,)).fetchall()]


def get_document(conn, doc_id: int, agency_id, with_secret: bool = False) -> dict:
    cols = "*" if with_secret else DOC_COLUMNS
    row = conn.execute(f"SELECT {cols} FROM documents WHERE id=?", (doc_id,)).fetchone()
    if not row:
        raise NotFound(f"Document {doc_id} not found")
    d = _doc_public(row)
    if agency_id is not None and d.get("agency_id") != agency_id:
        raise Forbidden("This document belongs to another agency")
    return d


def upload_document(conn, app_id: int, data: bytes, filename: str, name: str, declared_signed: bool,
                    actor: str, agency_id, run_ai: bool = True) -> dict:
    app = get_application(conn, app_id, agency_id)
    meta = vault.encrypt_file(data)  # plaintext never touches the disk
    doc_type = doc_type_for(app["portal_code"], name)
    cur = conn.execute(
        "INSERT INTO documents (application_id, agency_id, name, doc_type, filename, size, sha256, vault_file,"
        " wrapped_key, nonce, declared_signed, status, uploaded_by, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (app_id, app.get("agency_id"), name, doc_type, filename, meta["size"], meta["sha256"], meta["vault_file"],
         meta["wrapped_key"], meta["nonce"], int(declared_signed), "active", actor, now_iso()))
    doc_id = cur.lastrowid
    # Replace an earlier version of the same document
    conn.execute("UPDATE documents SET status='superseded' WHERE application_id=? AND name=? AND id<>?",
                 (app_id, name, doc_id))
    old_ids = [r["id"] for r in conn.execute("SELECT id FROM documents WHERE application_id=? AND name=? AND id<>?",
                                             (app_id, name, doc_id)).fetchall()]
    for oid in old_ids:
        conn.execute("DELETE FROM findings WHERE application_id=? AND source='ai' AND document_id=?", (app_id, oid))
    entry = {"name": name, "sha256": meta["sha256"], "size": meta["size"], "signed": declared_signed,
             "filename": filename, "document_id": doc_id, "doc_type": doc_type}
    docs = [d for d in app["submitted_documents"] if d.get("name") != name] + [entry]
    conn.execute("UPDATE applications SET submitted_documents=? WHERE id=?", (dumps(docs), app_id))
    audit.append(conn, "application", app_id, "document_uploaded", actor,
                 {"document_id": doc_id, "name": name, "sha256": meta["sha256"], "size": meta["size"],
                  "encrypted": "AES-256-GCM"})
    if run_ai:
        _run_ai(conn, app_id, doc_id, data, actor)
    reevaluate(conn, app_id, actor)
    return application_detail(conn, app_id, agency_id)


def _run_ai(conn, app_id: int, doc_id: int, data: bytes, actor: str):
    doc = get_document(conn, doc_id, None)
    app = get_application(conn, app_id)
    # Release the write lock: the AI call is slow and writes its cache on its own connection.
    conn.commit()
    extraction = gemini_client.extract_fields(data, doc["doc_type"])
    pack = pack_for(app["portal_code"])
    must_sign = doc["name"] in {d["name"] for d in pack.get("required_documents", []) + pack.get("conditional_documents", [])
                                if d.get("must_sign")}
    findings = ai_checks.compare(doc, extraction, app, must_sign)
    for f in findings:
        f["ai_raw"] = extraction.get("raw")
    stored = {k: extraction.get(k) for k in ("mode", "model", "fields", "error", "cached")}
    conn.execute("UPDATE documents SET ai_fields=?, ai_mode=? WHERE id=?",
                 (vault.enc(stored), extraction.get("mode"), doc_id))
    _store_findings(conn, app_id, findings, source="ai", document_id=doc_id)
    audit.append(conn, "document", doc_id, "ai_extracted", actor,
                 {"application_id": app_id, "mode": extraction.get("mode"), "model": extraction.get("model"),
                  "findings": [f["type"] for f in findings], "sha256": doc["sha256"]})


def rerun_ai(conn, doc_id: int, actor: str, agency_id) -> dict:
    doc = get_document(conn, doc_id, agency_id, with_secret=True)
    data = vault.decrypt_file(doc)
    _run_ai(conn, doc["application_id"], doc_id, data, actor)
    reevaluate(conn, doc["application_id"], actor)
    return application_detail(conn, doc["application_id"], agency_id)


def read_document(conn, doc_id: int, agency_id) -> tuple[dict, bytes]:
    doc = get_document(conn, doc_id, agency_id, with_secret=True)
    return doc, vault.decrypt_file(doc)


# --- Review queue -------------------------------------------------------------------
def review_queue(conn, agency_id) -> list[dict]:
    """Applications with a failed check, a CRITICAL finding or a low-confidence AI field."""
    out = []
    for a in list_applications(conn, agency_id):
        full = get_application(conn, a["id"])
        fs = load_findings(conn, a["id"])
        reasons = []
        if any(c.get("status") == "fail" for c in full.get("checks", [])):
            reasons.append("Failed check")
        if any(f["severity"] == "CRITICAL" for f in fs):
            reasons.append("CRITICAL finding")
        if any(f["type"] == "ai_low_confidence" for f in fs):
            reasons.append("Low AI confidence")
        if any(f["source"] == "ai" and f["type"] != "ai_low_confidence" for f in fs):
            reasons.append("AI flag")
        if not reasons:
            continue
        open_count = sum(1 for f in fs if f["review_status"] == "open")
        out.append({**a, "reasons": reasons, "open_findings": open_count, "total_findings": len(fs)})
    out.sort(key=lambda a: (a["open_findings"] == 0, a["score"]))
    return out


def review_finding(conn, finding_id: int, action: str, remarks: str, actor: str, agency_id) -> dict:
    action = action.lower()
    if action not in {"accept", "override", "reject"}:
        raise BadRequest("Action must be accept, override or reject")
    row = conn.execute("SELECT * FROM findings WHERE id=?", (finding_id,)).fetchone()
    if not row:
        raise NotFound(f"Finding {finding_id} not found")
    f = _finding_row(row)
    app = get_application(conn, f["application_id"], agency_id)
    if action == "override" and len((remarks or "").strip()) < 5:
        raise BadRequest("Remarks (at least 5 characters) are required to override a finding")
    status = {"accept": "accepted", "override": "overridden", "reject": "rejected"}[action]
    conn.execute("UPDATE findings SET review_status=?, reviewed_by=?, review_remarks=?, reviewed_at=? WHERE id=?",
                 (status, actor, remarks or None, now_iso(), finding_id))
    before = app["score"]
    doc_name = f["evidence"].get("document") if isinstance(f["evidence"], dict) else None
    if action == "reject" and doc_name:
        docs = app["submitted_documents"]
        for d in docs:
            if d.get("name") == doc_name:
                d["rejected"] = True
        conn.execute("UPDATE applications SET submitted_documents=? WHERE id=?", (dumps(docs), app["id"]))
        conn.execute("UPDATE documents SET status='rejected' WHERE application_id=? AND name=? AND status='active'",
                     (app["id"], doc_name))
        reevaluate(conn, app["id"], actor, reason="document_rejected")
    else:
        _resummarise(conn, app["id"])
    after = get_application(conn, app["id"])["score"]
    audit.append(conn, "application", app["id"], f"finding_{status}", actor, {
        "finding_id": finding_id, "type": f["type"], "severity": f["severity"], "title": f["title"],
        "remarks": remarks or "", "score_before": before, "score_after": after})
    return application_detail(conn, app["id"], agency_id)


# --- Collusion ----------------------------------------------------------------
def run_collusion_scan(conn, actor: str) -> dict:
    """System-wide: looks at every agency's bids, because cartels span portals and agencies."""
    apps = [_open(r) for r in conn.execute("SELECT * FROM applications").fetchall()]
    for a in apps:  # match companies and directors on the keyed hashes
        a["director_keys"] = {d: vault.search_hash(d) for d in a["directors"]}
    clusters = collusion.scan(apps)

    affected = {r["application_id"] for r in conn.execute(
        "SELECT application_id FROM findings WHERE source='collusion'").fetchall()}
    keep = _reviews(conn, "source='collusion' AND 1=?", [1])
    conn.execute("DELETE FROM findings WHERE source='collusion'")
    conn.execute("DELETE FROM clusters")

    stored = []
    for c in clusters:
        # Replace PAN-based company keys with opaque ids before storing.
        ids = {comp["key"]: f"C{i + 1}" for i, comp in enumerate(c["companies"])}
        for comp in c["companies"]:
            comp["key"] = ids[comp["key"]]
            comp.pop("pan", None)
        for e in c["edges"]:
            e["a"], e["b"] = ids.get(e["a"], e["a"]), ids.get(e["b"], e["b"])
            if "l1_by_tender" in e["evidence"]:
                e["evidence"]["l1_by_tender"] = {t: ids.get(w, w) for t, w in e["evidence"]["l1_by_tender"].items()}
        cur = conn.execute(
            "INSERT INTO clusters (label, portals, bidder_application_ids, companies, signals, created_at)"
            " VALUES (?,?,?,?,?,?)",
            (c["label"], dumps(c["portals"]), dumps(c["application_ids"]), vault.enc(c["companies"]),
             vault.enc({"summary": c["signals"], "edges": c["edges"]}), now_iso()),
        )
        cid = cur.lastrowid
        for f in collusion.findings_for_cluster(c):
            _insert_finding(conn, f["application_id"], f, "collusion", cluster_id=cid, keep=keep)
            affected.add(f["application_id"])
        stored.append(cid)

    for app_id in affected:
        _resummarise(conn, app_id)

    summary = {"applications_scanned": len(apps), "clusters": len(stored),
               "flagged_applications": sum(len(c["application_ids"]) for c in clusters),
               "portals_involved": sorted({p for c in clusters for p in c["portals"]})}
    audit.append(conn, "hub", "collusion", "scan", actor, summary)
    return {**summary, "cluster_ids": stored}


def _app_agencies(conn) -> dict:
    return {r["id"]: r["agency_id"] for r in conn.execute("SELECT id, agency_id FROM applications").fetchall()}


def get_cluster(conn, cluster_id: int, agency_id=None, _agencies=None) -> dict:
    c = row_to_dict(conn.execute("SELECT * FROM clusters WHERE id=?", (cluster_id,)).fetchone())
    if not c:
        raise NotFound(f"Cluster {cluster_id} not found")
    c["companies"] = vault.dec_json(c["companies"], [])
    sig = vault.dec_json(c["signals"], {"summary": [], "edges": []})
    c["application_ids"] = c.pop("bidder_application_ids")
    c["edges"], c["signals"] = sig["edges"], sig["summary"]
    c["restricted_applications"] = 0
    if agency_id is not None:
        owners = _agencies or _app_agencies(conn)
        visible = [i for i in c["application_ids"] if owners.get(i) == agency_id]
        c["restricted_applications"] = len(c["application_ids"]) - len(visible)
        c["application_ids"] = visible
        for comp in c["companies"]:
            mine = [i for i in comp["application_ids"] if owners.get(i) == agency_id]
            if not mine:
                comp.update(company_name="Bidder at another agency (restricted)", restricted=True)
            comp["restricted_applications"] = len(comp["application_ids"]) - len(mine)
            comp["application_ids"] = mine
        c["label"] = "Linked bidders: " + ", ".join(x["company_name"] for x in c["companies"] if not x.get("restricted"))
    return c


def list_clusters(conn, agency_id=None) -> list[dict]:
    owners = _app_agencies(conn)
    out = []
    for r in conn.execute("SELECT id FROM clusters ORDER BY id").fetchall():
        c = get_cluster(conn, r["id"], agency_id, owners)
        if agency_id is None or c["application_ids"]:
            out.append(c)
    return out


# --- Hub stats ------------------------------------------------------------------
def hub_stats(conn, agency_id=None) -> dict:
    scope, params = ("", []) if agency_id is None else (" AND agency_id=?", [agency_id])
    portal_rows = rows_to_dicts(conn.execute("SELECT code, name, operator FROM portals ORDER BY id").fetchall())
    for p in portal_rows:
        rows = conn.execute(f"SELECT risk, COUNT(*) n FROM applications WHERE portal_code=?{scope} GROUP BY risk",
                            [p["code"]] + params).fetchall()
        p["risk"] = {"LOW": 0, "MEDIUM": 0, "HIGH": 0} | {r["risk"]: r["n"] for r in rows}
        p["applications"] = sum(p["risk"].values())
        p["tenders"] = conn.execute(f"SELECT COUNT(*) FROM tenders WHERE portal_code=?{scope}",
                                    [p["code"]] + params).fetchone()[0]
        p["flagged"] = conn.execute(
            "SELECT COUNT(DISTINCT f.application_id) FROM findings f JOIN applications a ON a.id=f.application_id"
            f" WHERE f.source='collusion' AND a.portal_code=?{scope.replace('agency_id', 'a.agency_id')}",
            [p["code"]] + params).fetchone()[0]
    last_scan = row_to_dict(conn.execute(
        "SELECT * FROM audit_logs WHERE entity_type='hub' AND action='scan' ORDER BY id DESC LIMIT 1").fetchone())
    where = "WHERE 1=1" + scope
    totals = {
        "applications": conn.execute(f"SELECT COUNT(*) FROM applications {where}", params).fetchone()[0],
        "high_risk": conn.execute(f"SELECT COUNT(*) FROM applications {where} AND risk='HIGH'", params).fetchone()[0],
        "clusters": len(list_clusters(conn, agency_id)),
        "clarifications": conn.execute(
            f"SELECT COUNT(*) FROM applications {where} AND status='Clarification Requested'", params).fetchone()[0],
        "avg_score": round(conn.execute(f"SELECT COALESCE(AVG(score),0) FROM applications {where}",
                                        params).fetchone()[0], 1),
        "review": len(review_queue(conn, agency_id)) if agency_id is not None else None,
    }
    return {"portals": portal_rows, "totals": totals, "ai": gemini_client.status(),
            "last_scan": {"at": last_scan["created_at"], **last_scan["payload"]} if last_scan else None}


# --- Notifications ------------------------------------------------------------
def notify(conn, user_id, title: str, body: str):
    conn.execute("INSERT INTO notifications (user_id, title, body, is_read, created_at) VALUES (?,?,?,0,?)",
                 (user_id, title, body, now_iso()))


def json_safe(value):
    return json.loads(json.dumps(value, default=str))
