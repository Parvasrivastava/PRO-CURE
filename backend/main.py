"""PRO-cure: FastAPI entry point.

Run:  python -m uvicorn main:app --host 0.0.0.0 --port 8000 --reload
"""
import hashlib
import logging
import os
import re
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

import assistant
import audit
import seed
import service
from auth import (BIDDER, OFFICER, ROLES, create_token, decode_token, hash_api_key, hash_password,
                  verify_password)
from db import connect, init_db, now_iso, row_to_dict, rows_to_dicts

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("gem")
UPLOAD_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "uploads")
MAX_UPLOAD_BYTES = 10 * 1024 * 1024


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    with connect() as conn:
        if conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
            log.info("Empty database: seeding demo data")
            seed.reset_and_seed(conn)
    yield


app = FastAPI(title="PRO-cure", version="1.0.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:3000"], allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])
API = "/api/v1"


@app.exception_handler(service.NotFound)
async def _nf(_req: Request, exc: service.NotFound):
    return JSONResponse(status_code=404, content={"detail": str(exc)})


@app.exception_handler(service.BadRequest)
async def _br(_req: Request, exc: service.BadRequest):
    return JSONResponse(status_code=400, content={"detail": str(exc)})


# --- Dependencies -----------------------------------------------------------
def get_conn():
    conn = connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def current_user_optional(authorization: Optional[str] = Header(None), conn=Depends(get_conn)) -> Optional[dict]:
    if not authorization or not authorization.lower().startswith("bearer "):
        return None
    claims = decode_token(authorization.split(" ", 1)[1])
    if not claims:
        return None
    user = row_to_dict(conn.execute("SELECT * FROM users WHERE id=?", (int(claims["sub"]),)).fetchone())
    return _public_user(user) if user else None


def current_user(user: Optional[dict] = Depends(current_user_optional)) -> dict:
    if not user:
        raise HTTPException(401, "Login required")
    return user


def require_officer(user: dict = Depends(current_user)) -> dict:
    if user["role"] != OFFICER:
        raise HTTPException(403, "Procurement Officer role required")
    return user


def _public_user(u: dict) -> dict:
    return {k: u[k] for k in ("id", "name", "email", "role", "organization", "created_at")}


def _actor(user: dict) -> str:
    return f"{user['role']}:{user['email']}"


# --- Schemas ------------------------------------------------------------------
class SignupIn(BaseModel):
    name: str = Field(min_length=2)
    email: str
    password: str = Field(min_length=8)
    role: str = BIDDER
    organization: Optional[str] = None


class LoginIn(BaseModel):
    email: str
    password: str


class ProfileIn(BaseModel):
    name: Optional[str] = None
    organization: Optional[str] = None
    password: Optional[str] = Field(default=None, min_length=8)


class DocumentIn(BaseModel):
    name: str
    sha256: str
    digilocker_uri: Optional[str] = None
    signed: bool = True
    size: Optional[int] = None


class ApplicationIn(BaseModel):
    tender_id: int
    portal_code: Optional[str] = None
    company_name: str = Field(min_length=2)
    pan: str = ""
    gstin: str = ""
    udyam_no: Optional[str] = None
    is_startup: bool = False
    declared_local_content_pct: Optional[float] = None
    signatory_name: Optional[str] = None
    directors: list[str] = []
    bidder_ip: Optional[str] = None
    device_fingerprint: Optional[str] = None
    emd_instrument_no: Optional[str] = None
    quoted_price: Optional[float] = None
    submitted_documents: list[DocumentIn] = []


class VerdictIn(BaseModel):
    verdict: str
    remarks: str = ""


class TicketIn(BaseModel):
    subject: str = Field(min_length=3)
    category: str = "General"
    description: str = Field(min_length=5)
    email: str


class ChatIn(BaseModel):
    message: str


# --- Health & auth --------------------------------------------------------------
@app.get("/")
def health():
    return {"status": "ok", "service": "PRO-cure", "time": now_iso()}


EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@app.post(f"{API}/auth/signup")
def signup(body: SignupIn, conn=Depends(get_conn)):
    if not EMAIL_RE.match(body.email):
        raise HTTPException(400, "Invalid email")
    if body.role not in ROLES or body.role == "Portal Admin":
        raise HTTPException(400, "Role must be 'Bidder' or 'Procurement Officer'")
    if conn.execute("SELECT 1 FROM users WHERE email=?", (body.email.lower(),)).fetchone():
        raise HTTPException(409, "Email already registered")
    h, salt = hash_password(body.password)
    cur = conn.execute(
        "INSERT INTO users (name, email, password_hash, salt, role, organization, created_at) VALUES (?,?,?,?,?,?,?)",
        (body.name, body.email.lower(), h, salt, body.role, body.organization, now_iso()))
    user = _public_user(row_to_dict(conn.execute("SELECT * FROM users WHERE id=?", (cur.lastrowid,)).fetchone()))
    return {"access_token": create_token(user), "token_type": "bearer", "user": user}


@app.post(f"{API}/auth/login")
def login(body: LoginIn, conn=Depends(get_conn)):
    u = row_to_dict(conn.execute("SELECT * FROM users WHERE email=?", (body.email.lower(),)).fetchone())
    if not u or not verify_password(body.password, u["password_hash"], u["salt"]):
        raise HTTPException(401, "Invalid email or password")
    user = _public_user(u)
    return {"access_token": create_token(user), "token_type": "bearer", "user": user}


@app.get(f"{API}/auth/me")
def me(user: dict = Depends(current_user)):
    return user


@app.put(f"{API}/auth/me")
def update_me(body: ProfileIn, user: dict = Depends(current_user), conn=Depends(get_conn)):
    if body.name:
        conn.execute("UPDATE users SET name=? WHERE id=?", (body.name, user["id"]))
    if body.organization is not None:
        conn.execute("UPDATE users SET organization=? WHERE id=?", (body.organization, user["id"]))
    if body.password:
        h, salt = hash_password(body.password)
        conn.execute("UPDATE users SET password_hash=?, salt=? WHERE id=?", (h, salt, user["id"]))
    return _public_user(row_to_dict(conn.execute("SELECT * FROM users WHERE id=?", (user["id"],)).fetchone()))


# --- Portals & tenders --------------------------------------------------------
@app.get(f"{API}/portals")
def portals(conn=Depends(get_conn)):
    return rows_to_dicts(conn.execute("SELECT id, code, name, operator FROM portals ORDER BY id").fetchall())


@app.get(f"{API}/tenders")
def tenders(portal: Optional[str] = None, conn=Depends(get_conn)):
    if portal:
        rows = conn.execute("SELECT * FROM tenders WHERE portal_code=? ORDER BY id", (portal.upper(),)).fetchall()
    else:
        rows = conn.execute("SELECT * FROM tenders ORDER BY id").fetchall()
    return rows_to_dicts(rows)


@app.get(f"{API}/tenders/{{tender_id}}")
def tender(tender_id: int, conn=Depends(get_conn)):
    return service.get_tender(conn, tender_id)


# --- Compliance -----------------------------------------------------------------
def _app_dict(body: ApplicationIn) -> dict:
    d = body.model_dump()
    d["submitted_documents"] = [doc for doc in d["submitted_documents"]]
    return d


def _check_access(app_row: dict, user: dict):
    if user["role"] == BIDDER and app_row.get("bidder_user_id") != user["id"]:
        raise HTTPException(403, "Bidders can only view their own applications")


@app.post(f"{API}/compliance/verify")
def verify(body: ApplicationIn, user: dict = Depends(current_user), conn=Depends(get_conn)):
    bidder_id = user["id"] if user["role"] == BIDDER else None
    return service.create_application(conn, _app_dict(body), _actor(user), bidder_user_id=bidder_id)


@app.get(f"{API}/compliance/applications")
def applications(portal: Optional[str] = None, risk: Optional[str] = None, status: Optional[str] = None,
                 q: Optional[str] = None, user: dict = Depends(current_user), conn=Depends(get_conn)):
    bidder_id = user["id"] if user["role"] == BIDDER else None
    return service.list_applications(conn, portal, risk, status, q, bidder_user_id=bidder_id)


@app.get(f"{API}/compliance/applications/{{app_id}}")
def application(app_id: int, user: dict = Depends(current_user), conn=Depends(get_conn)):
    detail = service.application_detail(conn, app_id)
    _check_access(detail, user)
    return detail


@app.patch(f"{API}/compliance/applications/{{app_id}}/verdict")
def verdict(app_id: int, body: VerdictIn, user: dict = Depends(require_officer), conn=Depends(get_conn)):
    return service.set_verdict(conn, app_id, body.verdict, body.remarks, _actor(user))


@app.get(f"{API}/compliance/applications/{{app_id}}/audit")
def application_audit(app_id: int, user: dict = Depends(current_user), conn=Depends(get_conn)):
    _check_access(service.get_application(conn, app_id), user)
    return {"entries": audit.entries_for(conn, "application", app_id), "chain": audit.verify_chain(conn)}


@app.post(f"{API}/compliance/applications/{{app_id}}/documents")
async def upload_document(app_id: int, file: UploadFile = File(...), name: str = Form(...),
                          signed: bool = Form(True), user: dict = Depends(current_user), conn=Depends(get_conn)):
    _check_access(service.get_application(conn, app_id), user)
    data = await file.read()
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "File larger than 10 MB")
    if not (file.filename or "").lower().endswith(".pdf") or not data.startswith(b"%PDF"):
        raise HTTPException(400, "Only PDF files are accepted")
    sha = hashlib.sha256(data).hexdigest()
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    path = os.path.join(UPLOAD_DIR, f"app{app_id}_{sha[:16]}.pdf")
    with open(path, "wb") as fh:
        fh.write(data)
    doc = {"name": name, "sha256": sha, "size": len(data), "signed": signed, "filename": file.filename}
    return service.add_document(conn, app_id, doc, _actor(user))


# --- Hub ------------------------------------------------------------------------
@app.get(f"{API}/hub/stats")
def hub_stats(conn=Depends(get_conn)):
    return service.hub_stats(conn)


@app.post(f"{API}/hub/ingest")
def ingest(body: ApplicationIn, x_portal_key: Optional[str] = Header(None), conn=Depends(get_conn)):
    if not x_portal_key:
        raise HTTPException(401, "X-Portal-Key header required")
    portal = row_to_dict(conn.execute("SELECT * FROM portals WHERE api_key_hash=?",
                                      (hash_api_key(x_portal_key),)).fetchone())
    if not portal:
        raise HTTPException(401, "Invalid portal key")
    data = _app_dict(body)
    if data.get("portal_code") and data["portal_code"].upper() != portal["code"]:
        raise HTTPException(403, f"This key belongs to {portal['code']}")
    data["portal_code"] = portal["code"]
    return service.create_application(conn, data, f"Portal:{portal['code']}")


@app.post(f"{API}/hub/collusion/scan")
def collusion_scan(user: dict = Depends(require_officer), conn=Depends(get_conn)):
    return service.run_collusion_scan(conn, _actor(user))


@app.get(f"{API}/hub/collusion/clusters")
def clusters(conn=Depends(get_conn), _user: dict = Depends(current_user)):
    return service.list_clusters(conn)


@app.get(f"{API}/hub/collusion/clusters/{{cluster_id}}")
def cluster(cluster_id: int, conn=Depends(get_conn), _user: dict = Depends(current_user)):
    c = service.get_cluster(conn, cluster_id)
    c["applications"] = [service.get_application(conn, i) for i in c["application_ids"]]
    return c


# --- Notifications, support, assistant ------------------------------------------------
@app.get(f"{API}/notifications")
def notifications(user: Optional[dict] = Depends(current_user_optional), conn=Depends(get_conn)):
    if user:
        rows = conn.execute("SELECT * FROM notifications WHERE user_id IS NULL OR user_id=? ORDER BY id DESC",
                            (user["id"],)).fetchall()
    else:
        rows = conn.execute("SELECT * FROM notifications WHERE user_id IS NULL ORDER BY id DESC").fetchall()
    return rows_to_dicts(rows)


@app.patch(f"{API}/notifications/{{nid}}/read")
def mark_read(nid: int, conn=Depends(get_conn)):
    conn.execute("UPDATE notifications SET is_read=1 WHERE id=?", (nid,))
    return row_to_dict(conn.execute("SELECT * FROM notifications WHERE id=?", (nid,)).fetchone())


@app.post(f"{API}/support/tickets")
def create_ticket(body: TicketIn, conn=Depends(get_conn)):
    cur = conn.execute(
        "INSERT INTO support_tickets (subject, category, description, email, status, created_at) VALUES (?,?,?,?,?,?)",
        (body.subject, body.category, body.description, body.email, "Open", now_iso()))
    return row_to_dict(conn.execute("SELECT * FROM support_tickets WHERE id=?", (cur.lastrowid,)).fetchone())


@app.get(f"{API}/support/tickets")
def list_tickets(user: dict = Depends(current_user), conn=Depends(get_conn)):
    if user["role"] == OFFICER:
        rows = conn.execute("SELECT * FROM support_tickets ORDER BY id DESC").fetchall()
    else:
        rows = conn.execute("SELECT * FROM support_tickets WHERE email=? ORDER BY id DESC",
                            (user["email"],)).fetchall()
    return rows_to_dicts(rows)


@app.post(f"{API}/assistant/chat")
def chat(body: ChatIn, user: Optional[dict] = Depends(current_user_optional), conn=Depends(get_conn)):
    return assistant.reply(conn, body.message, user)


# --- Seed -------------------------------------------------------------------------
@app.post(f"{API}/seed")
def reseed(_user: dict = Depends(require_officer), conn=Depends(get_conn)):
    return seed.reset_and_seed(conn)
