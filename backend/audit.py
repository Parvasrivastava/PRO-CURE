"""Hash-chained, tamper-evident audit log.

Every entry stores prev_hash (the record_hash of the previous entry) and
record_hash = sha256(prev_hash + canonical JSON of the entry). Editing any
row breaks every hash after it, which verify_chain() detects.
"""
import hashlib
import json

from db import now_iso, rows_to_dicts

GENESIS = "0" * 64


def _canonical(entity_type, entity_id, action, actor, payload, created_at) -> str:
    return json.dumps(
        {
            "entity_type": entity_type,
            "entity_id": str(entity_id),
            "action": action,
            "actor": actor,
            "payload": payload,
            "created_at": created_at,
        },
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )


def compute_hash(prev_hash: str, entity_type, entity_id, action, actor, payload, created_at) -> str:
    body = _canonical(entity_type, entity_id, action, actor, payload, created_at)
    return hashlib.sha256((prev_hash + body).encode("utf-8")).hexdigest()


def append(conn, entity_type: str, entity_id, action: str, actor: str, payload: dict) -> dict:
    if not conn.in_transaction:
        conn.execute("BEGIN IMMEDIATE")  # two concurrent requests must not chain onto the same record
    last = conn.execute("SELECT record_hash FROM audit_logs ORDER BY id DESC LIMIT 1").fetchone()
    prev_hash = last["record_hash"] if last else GENESIS
    created_at = now_iso()
    record_hash = compute_hash(prev_hash, entity_type, entity_id, action, actor, payload, created_at)
    cur = conn.execute(
        "INSERT INTO audit_logs (entity_type, entity_id, action, actor, payload, prev_hash, record_hash, created_at)"
        " VALUES (?,?,?,?,?,?,?,?)",
        (
            entity_type, str(entity_id), action, actor,
            json.dumps(payload, sort_keys=True, ensure_ascii=False),
            prev_hash, record_hash, created_at,
        ),
    )
    return {"id": cur.lastrowid, "prev_hash": prev_hash, "record_hash": record_hash, "created_at": created_at}


def verify_chain(conn) -> dict:
    """Recompute every hash in order. Returns {valid, checked, broken_at}."""
    rows = conn.execute("SELECT * FROM audit_logs ORDER BY id").fetchall()
    prev = GENESIS
    for r in rows:
        payload = json.loads(r["payload"])
        expected = compute_hash(
            prev, r["entity_type"], r["entity_id"], r["action"], r["actor"], payload, r["created_at"]
        )
        if r["prev_hash"] != prev or r["record_hash"] != expected:
            return {"valid": False, "checked": len(rows), "broken_at": r["id"]}
        prev = r["record_hash"]
    return {"valid": True, "checked": len(rows), "broken_at": None}


def entries_for(conn, entity_type: str, entity_id) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM audit_logs WHERE entity_type=? AND entity_id=? ORDER BY id",
        (entity_type, str(entity_id)),
    ).fetchall()
    return rows_to_dicts(rows)
