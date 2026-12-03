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
CREATE TABLE IF NOT EXISTS agencies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    type TEXT NOT NULL,
    portal_codes TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    jti TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL,
    stage TEXT NOT NULL DEFAULT 'full',
    created_at TEXT NOT NULL,
    last_seen TEXT NOT NULL,
    revoked INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    application_id INTEGER NOT NULL,
    agency_id INTEGER,
    name TEXT NOT NULL,
    doc_type TEXT NOT NULL,
    filename TEXT,
    size INTEGER NOT NULL,
    sha256 TEXT NOT NULL,
    vault_file TEXT NOT NULL,
    wrapped_key TEXT NOT NULL,
    nonce TEXT NOT NULL,
    declared_signed INTEGER NOT NULL DEFAULT 1,
    ai_fields TEXT,
    ai_mode TEXT,
    status TEXT NOT NULL DEFAULT 'active',
    uploaded_by TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ai_cache (
    sha256 TEXT NOT NULL,
    doc_type TEXT NOT NULL,
    model TEXT NOT NULL,
    result TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (sha256, doc_type, model)
);
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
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

SCHEMA_VERSION = 2

# Columns added in schema v2 (ALTER TABLE ... ADD COLUMN; never dropped).
ADDED_COLUMNS = {
    "users": [
        ("agency_id", "INTEGER"),
        ("totp_secret_enc", "TEXT"),
        ("totp_enabled", "INTEGER NOT NULL DEFAULT 0"),
        ("must_change_password", "INTEGER NOT NULL DEFAULT 0"),
        ("failed_logins", "INTEGER NOT NULL DEFAULT 0"),
        ("locked_until", "TEXT"),
        ("is_active", "INTEGER NOT NULL DEFAULT 1"),
    ],
    "tenders": [("agency_id", "INTEGER")],
    "applications": [
        ("agency_id", "INTEGER"),
        ("pan_hash", "TEXT"),
        ("gstin_hash", "TEXT"),
        ("director_hashes", "TEXT NOT NULL DEFAULT '[]'"),
        ("bid_id", "TEXT"),
    ],
    "findings": [
        ("review_status", "TEXT NOT NULL DEFAULT 'open'"),
        ("reviewed_by", "TEXT"),
        ("review_remarks", "TEXT"),
        ("reviewed_at", "TEXT"),
        ("ai_raw", "TEXT"),
        ("confidence", "REAL"),
        ("document_id", "INTEGER"),
    ],
}

JSON_COLUMNS = {
    "submitted_documents", "checks", "evidence", "portals", "portal_codes", "director_hashes",
    "bidder_application_ids", "companies", "signals", "payload", "ai_fields", "ai_raw",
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


def init_db() -> bool:
    """Create / migrate the schema. Returns True if the data must be (re)seeded."""
    with connect() as conn:
        conn.executescript(SCHEMA)
        for table, cols in ADDED_COLUMNS.items():
            have = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
            for name, decl in cols:
                if name not in have:
                    conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {decl}")
        row = conn.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()
        version = int(row["value"]) if row else 1
        empty = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0
        conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('schema_version', ?)", (str(SCHEMA_VERSION),))
        # v1 databases hold PANs in plaintext and have no agencies: rebuild the demo data.
        return empty or version < SCHEMA_VERSION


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
    for k in ("is_startup", "totp_enabled", "must_change_password", "is_active", "declared_signed"):
        if k in d and d[k] is not None:
            d[k] = bool(d[k])
    if "is_read" in d:
        d["is_read"] = bool(d["is_read"])
        d["read"] = d["is_read"]
    return d


def rows_to_dicts(rows) -> list[dict]:
    return [row_to_dict(r) for r in rows]


def dumps(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)
