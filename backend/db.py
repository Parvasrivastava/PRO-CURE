"""SQLite connection helper and schema for PRO-cure."""
import json
import os
import sqlite3
from datetime import datetime, timezone

DB_PATH = os.environ.get(
    "GEM_DB_PATH", os.path.join(os.path.dirname(os.path.abspath(__file__)), "gem_database.db")
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    salt TEXT NOT NULL,
    role TEXT NOT NULL,
    organization TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS portals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    operator TEXT NOT NULL,
    api_key_hash TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS tenders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    portal_code TEXT NOT NULL,
    tender_no TEXT NOT NULL,
    title TEXT NOT NULL,
    category TEXT,
    min_local_content_pct REAL NOT NULL DEFAULT 50,
    estimated_value REAL,
    closing_date TEXT
);
CREATE TABLE IF NOT EXISTS applications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tender_id INTEGER NOT NULL,
    portal_code TEXT NOT NULL,
    bidder_user_id INTEGER,
    company_name TEXT NOT NULL,
    pan TEXT,
    gstin TEXT,
    udyam_no TEXT,
    is_startup INTEGER NOT NULL DEFAULT 0,
    declared_local_content_pct REAL,
    signatory_name TEXT,
    directors TEXT NOT NULL DEFAULT '[]',
    bidder_ip TEXT,
    device_fingerprint TEXT,
    emd_instrument_no TEXT,
    quoted_price REAL,
    submitted_documents TEXT NOT NULL DEFAULT '[]',
    score INTEGER,
    risk TEXT,
    recommendation TEXT,
    status TEXT NOT NULL DEFAULT 'Pending',
    verdict_remarks TEXT,
    checks TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS findings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    application_id INTEGER,
    cluster_id INTEGER,
    source TEXT NOT NULL,
    type TEXT NOT NULL,
    severity TEXT NOT NULL,
    title TEXT NOT NULL,
    evidence TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS clusters (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    label TEXT NOT NULL,
    portals TEXT NOT NULL,
    bidder_application_ids TEXT NOT NULL,
    companies TEXT NOT NULL DEFAULT '[]',
    signals TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    entity_type TEXT NOT NULL,
    entity_id TEXT NOT NULL,
    action TEXT NOT NULL,
    actor TEXT NOT NULL,
    payload TEXT NOT NULL,
    prev_hash TEXT NOT NULL,
    record_hash TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    is_read INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS support_tickets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    subject TEXT NOT NULL,
    category TEXT NOT NULL,
    description TEXT NOT NULL,
    email TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'Open',
    created_at TEXT NOT NULL
);
"""

JSON_COLUMNS = {
    "directors", "submitted_documents", "checks", "evidence", "portals",
    "bidder_application_ids", "companies", "signals", "payload",
}


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def connect() -> sqlite3.Connection:
    # FastAPI runs a sync dependency's setup, the endpoint and the teardown on
    # different threadpool threads. Each request owns its connection and uses it
    # sequentially, so the same-thread check only causes spurious failures.
    conn = sqlite3.connect(DB_PATH, check_same_thread=False, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    with connect() as conn:
        conn.executescript(SCHEMA)


def row_to_dict(row) -> dict | None:
    if row is None:
        return None
    d = dict(row)
    for k in JSON_COLUMNS & d.keys():
        if isinstance(d[k], str):
            try:
                d[k] = json.loads(d[k])
            except json.JSONDecodeError:
                pass
    if "is_startup" in d:
        d["is_startup"] = bool(d["is_startup"])
    if "is_read" in d:
        d["is_read"] = bool(d["is_read"])
        d["read"] = d["is_read"]
    return d


def rows_to_dicts(rows) -> list[dict]:
    return [row_to_dict(r) for r in rows]


def dumps(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)
