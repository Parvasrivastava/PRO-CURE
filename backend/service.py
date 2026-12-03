"""Business logic on top of SQLite. Routes in main.py stay thin and call these."""
import audit
import collusion
import compliance
from db import dumps, now_iso, row_to_dict, rows_to_dicts

APP_FIELDS = [
    "tender_id", "portal_code", "bidder_user_id", "company_name", "pan", "gstin", "udyam_no",
    "is_startup", "declared_local_content_pct", "signatory_name", "directors", "bidder_ip",
    "device_fingerprint", "emd_instrument_no", "quoted_price", "submitted_documents",
]
FINAL_STATUSES = {"Qualified", "Disqualified"}


class NotFound(Exception):
    pass


class BadRequest(Exception):
    pass


# --- Applications -----------------------------------------------------------
def get_tender(conn, tender_id: int) -> dict:
    t = row_to_dict(conn.execute("SELECT * FROM tenders WHERE id=?", (tender_id,)).fetchone())
    if not t:
        raise NotFound(f"Tender {tender_id} not found")
    return t


def create_application(conn, data: dict, actor: str, bidder_user_id: int | None = None) -> dict:
    tender = get_tender(conn, data["tender_id"])
    portal_code = (data.get("portal_code") or tender["portal_code"]).upper()
    if portal_code != tender["portal_code"]:
        raise BadRequest(f"Tender {tender['tender_no']} belongs to portal {tender['portal_code']}, not {portal_code}")
    if not conn.execute("SELECT 1 FROM portals WHERE code=?", (portal_code,)).fetchone():
        raise BadRequest(f"Unknown portal {portal_code}")

    app = {k: data.get(k) for k in APP_FIELDS}
    app.update(portal_code=portal_code, bidder_user_id=bidder_user_id,
               pan=(app.get("pan") or "").strip().upper(), gstin=(app.get("gstin") or "").strip().upper(),
               udyam_no=(app.get("udyam_no") or "").strip().upper() or None,
               directors=app.get("directors") or [], submitted_documents=app.get("submitted_documents") or [],
               is_startup=bool(app.get("is_startup")))
    result = compliance.evaluate(app, tender)

    cur = conn.execute(
        f"INSERT INTO applications ({', '.join(APP_FIELDS)}, score, risk, recommendation, status, checks, created_at)"
        f" VALUES ({', '.join('?' * len(APP_FIELDS))}, ?, ?, ?, ?, ?, ?)",
        [dumps(app[k]) if k in ("directors", "submitted_documents") else
         (int(app[k]) if k == "is_startup" else app[k]) for k in APP_FIELDS]
        + [result["score"], result["risk"], result["recommendation"], result["status"],
           dumps(result["checks"]), now_iso()],
    )
    app_id = cur.lastrowid
    _store_findings(conn, app_id, result["findings"])
    audit.append(conn, "application", app_id, "evaluated", actor, {
        "portal": portal_code, "tender_no": tender["tender_no"], "company": app["company_name"],
        "score": result["score"], "risk": result["risk"], "recommendation": result["recommendation"],
        "documents": [d.get("sha256") for d in app["submitted_documents"]],
    })
    if result["status"] == "Clarification Requested" and bidder_user_id:
        notify(conn, bidder_user_id, "Clarification requested",
               f"{app['company_name']}: please fix curable defects on {tender['tender_no']}.")
    return get_application(conn, app_id)


def _store_findings(conn, app_id: int, findings: list, source: str = "compliance"):
    conn.execute("DELETE FROM findings WHERE application_id=? AND source=?", (app_id, source))
    for f in findings:
        conn.execute(
            "INSERT INTO findings (application_id, cluster_id, source, type, severity, title, evidence, created_at)"
            " VALUES (?,?,?,?,?,?,?,?)",
            (app_id, f.get("cluster_id"), source, f["type"], f["severity"], f["title"], dumps(f.get("evidence", {})),
             now_iso()),
        )


def _resummarise(conn, app_id: int):
    """Recompute score/risk/recommendation from ALL findings (compliance + collusion)."""
    app = row_to_dict(conn.execute("SELECT * FROM applications WHERE id=?", (app_id,)).fetchone())
    fs = rows_to_dicts(conn.execute("SELECT * FROM findings WHERE application_id=?", (app_id,)).fetchall())
    s = compliance.summarise(app["checks"], fs)
    status = app["status"] if app["status"] in FINAL_STATUSES else s["status"]
    conn.execute("UPDATE applications SET score=?, risk=?, recommendation=?, status=? WHERE id=?",
                 (s["score"], s["risk"], s["recommendation"], status, app_id))


def reevaluate(conn, app_id: int, actor: str) -> dict:
    app = get_application(conn, app_id)
    tender = get_tender(conn, app["tender_id"])
    result = compliance.evaluate(app, tender)
    conn.execute("UPDATE applications SET checks=? WHERE id=?", (dumps(result["checks"]), app_id))
    _store_findings(conn, app_id, result["findings"])
    _resummarise(conn, app_id)
    updated = get_application(conn, app_id)
    audit.append(conn, "application", app_id, "re-evaluated", actor,
                 {"score": updated["score"], "risk": updated["risk"],
                  "documents": [d.get("sha256") for d in updated["submitted_documents"]]})
    return updated


def add_document(conn, app_id: int, doc: dict, actor: str) -> dict:
    app = get_application(conn, app_id)
    docs = [d for d in app["submitted_documents"] if d.get("name") != doc["name"]] + [doc]
    conn.execute("UPDATE applications SET submitted_documents=? WHERE id=?", (dumps(docs), app_id))
    audit.append(conn, "application", app_id, "document_uploaded", actor,
                 {"name": doc["name"], "sha256": doc["sha256"], "size": doc.get("size")})
    return reevaluate(conn, app_id, actor)


def get_application(conn, app_id: int) -> dict:
    app = row_to_dict(conn.execute("SELECT * FROM applications WHERE id=?", (app_id,)).fetchone())
    if not app:
        raise NotFound(f"Application {app_id} not found")
    return app


def application_detail(conn, app_id: int) -> dict:
    app = get_application(conn, app_id)
    app["tender"] = get_tender(conn, app["tender_id"])
    app["findings"] = rows_to_dicts(conn.execute(
        "SELECT * FROM findings WHERE application_id=? ORDER BY source, id", (app_id,)).fetchall())
    cluster_ids = {f["cluster_id"] for f in app["findings"] if f.get("cluster_id")}
    app["clusters"] = [get_cluster(conn, cid) for cid in sorted(cluster_ids)]
    return app


def list_applications(conn, portal=None, risk=None, status=None, q=None, bidder_user_id=None) -> list[dict]:
    sql = ("SELECT a.*, t.tender_no, t.title AS tender_title FROM applications a "
           "JOIN tenders t ON t.id = a.tender_id WHERE 1=1")
    params = []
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
        sql += " AND (a.company_name LIKE ? OR a.pan LIKE ? OR t.tender_no LIKE ?)"
        params += [f"%{q}%"] * 3
    if bidder_user_id is not None:
        sql += " AND a.bidder_user_id=?"
        params.append(bidder_user_id)
    sql += " ORDER BY a.id DESC"
    apps = rows_to_dicts(conn.execute(sql, params).fetchall())
    flagged = {r["application_id"] for r in conn.execute(
        "SELECT DISTINCT application_id FROM findings WHERE source='collusion'").fetchall()}
    for a in apps:
        a["in_cluster"] = a["id"] in flagged
        a.pop("checks", None)
    return apps


def set_verdict(conn, app_id: int, verdict: str, remarks: str, actor: str) -> dict:
    allowed = {"Qualified", "Disqualified", "Clarification Requested", "Pending"}
    if verdict not in allowed:
        raise BadRequest(f"Verdict must be one of {sorted(allowed)}")
    app = get_application(conn, app_id)
    conn.execute("UPDATE applications SET status=?, verdict_remarks=? WHERE id=?", (verdict, remarks, app_id))
    audit.append(conn, "application", app_id, f"verdict:{verdict}", actor,
                 {"previous_status": app["status"], "status": verdict, "remarks": remarks})
    if app.get("bidder_user_id"):
        notify(conn, app["bidder_user_id"], f"Bid {verdict}", f"{app['company_name']}: {remarks or verdict}")
    return application_detail(conn, app_id)


# --- Collusion ----------------------------------------------------------------
def run_collusion_scan(conn, actor: str) -> dict:
    apps = rows_to_dicts(conn.execute("SELECT * FROM applications").fetchall())
    clusters = collusion.scan(apps)

    affected = {r["application_id"] for r in conn.execute(
        "SELECT application_id FROM findings WHERE source='collusion'").fetchall()}
    conn.execute("DELETE FROM findings WHERE source='collusion'")
    conn.execute("DELETE FROM clusters")

    stored = []
    for c in clusters:
        cur = conn.execute(
            "INSERT INTO clusters (label, portals, bidder_application_ids, companies, signals, created_at)"
            " VALUES (?,?,?,?,?,?)",
            (c["label"], dumps(c["portals"]), dumps(c["application_ids"]), dumps(c["companies"]),
             dumps({"summary": c["signals"], "edges": c["edges"]}), now_iso()),
        )
        cid = cur.lastrowid
        for f in collusion.findings_for_cluster(c):
            conn.execute(
                "INSERT INTO findings (application_id, cluster_id, source, type, severity, title, evidence, created_at)"
                " VALUES (?,?,?,?,?,?,?,?)",
                (f["application_id"], cid, "collusion", f["type"], f["severity"], f["title"],
                 dumps(f["evidence"]), now_iso()),
            )
            affected.add(f["application_id"])
        stored.append(cid)

    for app_id in affected:
        _resummarise(conn, app_id)

    summary = {"applications_scanned": len(apps), "clusters": len(stored),
               "flagged_applications": sum(len(c["application_ids"]) for c in clusters),
               "portals_involved": sorted({p for c in clusters for p in c["portals"]})}
    audit.append(conn, "hub", "collusion", "scan", actor, summary)
    return {**summary, "cluster_ids": stored}


def get_cluster(conn, cluster_id: int) -> dict:
    c = row_to_dict(conn.execute("SELECT * FROM clusters WHERE id=?", (cluster_id,)).fetchone())
    if not c:
        raise NotFound(f"Cluster {cluster_id} not found")
    c["application_ids"] = c.pop("bidder_application_ids")
    c["edges"] = c["signals"]["edges"]
    c["signals"] = c["signals"]["summary"]
    return c


def list_clusters(conn) -> list[dict]:
    return [get_cluster(conn, r["id"]) for r in conn.execute("SELECT id FROM clusters ORDER BY id").fetchall()]


# --- Hub stats ------------------------------------------------------------------
def hub_stats(conn) -> dict:
    portals = rows_to_dicts(conn.execute("SELECT code, name, operator FROM portals ORDER BY id").fetchall())
    for p in portals:
        rows = conn.execute("SELECT risk, COUNT(*) n FROM applications WHERE portal_code=? GROUP BY risk",
                            (p["code"],)).fetchall()
        p["risk"] = {"LOW": 0, "MEDIUM": 0, "HIGH": 0} | {r["risk"]: r["n"] for r in rows}
        p["applications"] = sum(p["risk"].values())
        p["tenders"] = conn.execute("SELECT COUNT(*) FROM tenders WHERE portal_code=?", (p["code"],)).fetchone()[0]
        p["flagged"] = conn.execute(
            "SELECT COUNT(DISTINCT f.application_id) FROM findings f JOIN applications a ON a.id=f.application_id"
            " WHERE f.source='collusion' AND a.portal_code=?", (p["code"],)).fetchone()[0]
    last_scan = row_to_dict(conn.execute(
        "SELECT * FROM audit_logs WHERE entity_type='hub' AND action='scan' ORDER BY id DESC LIMIT 1").fetchone())
    totals = {
        "applications": conn.execute("SELECT COUNT(*) FROM applications").fetchone()[0],
        "high_risk": conn.execute("SELECT COUNT(*) FROM applications WHERE risk='HIGH'").fetchone()[0],
        "clusters": conn.execute("SELECT COUNT(*) FROM clusters").fetchone()[0],
        "clarifications": conn.execute(
            "SELECT COUNT(*) FROM applications WHERE status='Clarification Requested'").fetchone()[0],
        "avg_score": round(conn.execute("SELECT COALESCE(AVG(score),0) FROM applications").fetchone()[0], 1),
    }
    return {"portals": portals, "totals": totals,
            "last_scan": {"at": last_scan["created_at"], **last_scan["payload"]} if last_scan else None}


# --- Notifications ------------------------------------------------------------
def notify(conn, user_id, title: str, body: str):
    conn.execute("INSERT INTO notifications (user_id, title, body, is_read, created_at) VALUES (?,?,?,0,?)",
                 (user_id, title, body, now_iso()))
