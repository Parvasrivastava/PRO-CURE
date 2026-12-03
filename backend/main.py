"""PRO-cure: FastAPI entry point.

Run:  python -m uvicorn main:app --host 0.0.0.0 --port 8000 --reload
"""
import config  # noqa: I001  (must load .env before anything reads the environment)

import logging
import os
import re
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from typing import Optional
from urllib.parse import quote

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field
from starlette.formparsers import MultiPartParser

import assistant
import audit
import auth
import gemini_client
import portals
import seed
import service
import vault
from db import connect, init_db, now_iso, row_to_dict, rows_to_dicts

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("gem")
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_REQUEST_BYTES = MAX_UPLOAD_BYTES + 64 * 1024
# Keep uploads in memory: Starlette would otherwise spool files over 1 MB to a
# plaintext temp file. Oversized requests are rejected before parsing (below).
for _attr in ("spool_max_size", "max_file_size"):
    if hasattr(MultiPartParser, _attr):
        setattr(MultiPartParser, _attr, MAX_REQUEST_BYTES + 1)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    needs_seed = init_db()
    if needs_seed:
        log.info("New or pre-v2 database: seeding demo data")
        conn = connect()
        try:
            seed.reset_and_seed(conn)
            conn.commit()
            conn.execute("VACUUM")  # drop any old plaintext left in free pages
        finally:
            conn.close()
    log.info("AI mode: %s", gemini_client.status()["mode"])
    yield


# Interactive docs are off: every endpoint except / and /auth/login needs credentials.
_docs = os.environ.get("ENABLE_API_DOCS") == "1"
app = FastAPI(title="PRO-cure", version="2.0.0", lifespan=lifespan,
              docs_url="/docs" if _docs else None, redoc_url=None,
              openapi_url="/openapi.json" if _docs else None)
app.add_middleware(CORSMiddleware, allow_origins=[config.FRONTEND_ORIGIN], allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])
API = "/api/v1"


@app.middleware("http")
async def limit_upload_size(request: Request, call_next):
    if request.headers.get("content-type", "").startswith("multipart/"):
        length = request.headers.get("content-length")
        if not length or not length.isdigit():
            return JSONResponse(status_code=411, content={"detail": "Content-Length required for uploads"})
        if int(length) > MAX_REQUEST_BYTES:
            return JSONResponse(status_code=413, content={"detail": "File larger than 10 MB"})
    response = await call_next(request)
    response.headers.setdefault("Cache-Control", "no-store")
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    return response


def _handler(status: int):
    async def handle(_req: Request, exc: Exception):
        return JSONResponse(status_code=status, content={"detail": str(exc)})
    return handle


app.add_exception_handler(service.NotFound, _handler(404))
app.add_exception_handler(service.BadRequest, _handler(400))
app.add_exception_handler(service.Forbidden, _handler(403))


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


def _public_user(conn, u: dict) -> dict:
    agency = row_to_dict(conn.execute("SELECT * FROM agencies WHERE id=?", (u["agency_id"],)).fetchone())
    out = {k: u[k] for k in ("id", "name", "email", "role", "organization", "agency_id", "created_at")}
    out["agency"] = {k: agency[k] for k in ("id", "name", "type", "portal_codes")} if agency else None
    return out


def _actor(user: dict) -> str:
    return f"{user['role']}:{user['email']}"


def _session(authorization: Optional[str], conn, stage: str) -> dict:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "Login required")
    claims = auth.decode_token(authorization.split(" ", 1)[1])
    if not claims or claims.get("stage") != stage:
        raise HTTPException(401, "Session expired or invalid. Please log in again.")
    s = conn.execute("SELECT * FROM sessions WHERE jti=? AND revoked=0", (claims.get("jti"),)).fetchone()
    u = row_to_dict(conn.execute("SELECT * FROM users WHERE id=?", (int(claims["sub"]),)).fetchone())
    if not s or not u or not u["is_active"]:
        raise HTTPException(401, "Session ended. Please log in again.")
    return {"user": u, "jti": claims["jti"]}


def current_session(authorization: Optional[str] = Header(None), conn=Depends(get_conn)) -> dict:
    return _session(authorization, conn, "full")


def setup_session(authorization: Optional[str] = Header(None), conn=Depends(get_conn)) -> dict:
    return _session(authorization, conn, "setup")


def current_user(session: dict = Depends(current_session), conn=Depends(get_conn)) -> dict:
    return _public_user(conn, session["user"])


def _require(*roles: str):
    def dep(user: dict = Depends(current_user)) -> dict:
        if user["role"] not in roles:
            raise HTTPException(403, f"Requires role: {' or '.join(roles)}")
        if user["agency_id"] is None:  # never let a user fall through to system-wide scope
            raise HTTPException(403, "Your account is not linked to an agency")
        return user
    return dep


viewer = _require(auth.OFFICER, auth.AUDITOR)   # read application data (own agency)
officer = _require(auth.OFFICER)                 # evaluate, upload, verdicts
admin = _require(auth.SUPER_ADMIN)               # agencies and accounts


# --- Schemas ------------------------------------------------------------------
class LoginIn(BaseModel):
    email: str
    password: str
    totp: Optional[str] = None


class FirstLoginIn(BaseModel):
    new_password: Optional[str] = None
    totp: Optional[str] = None


class ProfileIn(BaseModel):
    name: Optional[str] = None
    current_password: Optional[str] = None
    password: Optional[str] = None


class AgencyIn(BaseModel):
    name: str = Field(min_length=3)
    type: str
    portal_codes: list[str]


class UserIn(BaseModel):
    name: str = Field(min_length=2)
    email: str
    role: str = auth.OFFICER
    agency_id: int


class UserPatch(BaseModel):
    is_active: Optional[bool] = None
    unlock: bool = False
    reset_password: bool = False
    reset_totp: bool = False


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


class ResolveIn(BaseModel):
    bid_id: str = Field(min_length=3, max_length=80)


class VerdictIn(BaseModel):
    verdict: str
    remarks: str = ""


class ReviewIn(BaseModel):
    action: str
    remarks: str = ""


class TicketIn(BaseModel):
    subject: str = Field(min_length=3)
    category: str = "General"
    description: str = Field(min_length=5)


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=1000)
    application_id: Optional[int] = None


# --- Health & authentication --------------------------------------------------
@app.get("/")
def health():
    return {"status": "ok", "service": "PRO-cure", "time": now_iso()}


EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
BAD_LOGIN = "Invalid email, password or authenticator code"


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def _start_session(conn, user: dict, stage: str) -> tuple[str, int]:
    jti = auth.new_jti()
    conn.execute("INSERT INTO sessions (jti, user_id, stage, created_at, last_seen) VALUES (?,?,?,?,?)",
                 (jti, user["id"], stage, now_iso(), now_iso()))
    return auth.create_token(user, jti, stage)


def _full_login(conn, u: dict) -> dict:
    token, ttl = _start_session(conn, u, "full")
    conn.execute("UPDATE users SET failed_logins=0, locked_until=NULL WHERE id=?", (u["id"],))
    audit.append(conn, "auth", u["id"], "login", _actor(u), {"email": u["email"]})
    return {"status": "ok", "access_token": token, "token_type": "bearer", "expires_in": ttl,
            "user": _public_user(conn, u)}


def _record_failure(conn, u: dict, reason: str):
    """Count a failed attempt, lock after MAX_FAILED_LOGINS, commit, then raise."""
    fails = u["failed_logins"] + 1
    audit.append(conn, "auth", u["id"], "login_failed", u["email"], {"reason": reason, "attempt": fails})
    shared = config.PUBLIC_DEPLOY and u["email"] in config.SHARED_DEMO_EMAILS  # strangers must not lock these
    if fails >= auth.MAX_FAILED_LOGINS and not shared:
        until = (_utcnow() + timedelta(minutes=auth.LOCKOUT_MINUTES)).isoformat()
        conn.execute("UPDATE users SET failed_logins=0, locked_until=? WHERE id=?", (until, u["id"]))
        conn.execute("UPDATE sessions SET revoked=1 WHERE user_id=?", (u["id"],))
        audit.append(conn, "auth", u["id"], "lockout", u["email"], {"locked_until": until})
        conn.commit()
        raise HTTPException(423, f"Too many failed attempts. Account locked for {auth.LOCKOUT_MINUTES} minutes.")
    conn.execute("UPDATE users SET failed_logins=? WHERE id=?", (fails, u["id"]))
    conn.commit()
    raise HTTPException(401, BAD_LOGIN)


@app.post(f"{API}/auth/login")
def login(body: LoginIn, conn=Depends(get_conn)):
    email = body.email.strip().lower()
    u = row_to_dict(conn.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone())
    if not u or not u["is_active"]:
        audit.append(conn, "auth", "unknown", "login_failed", email[:120], {"reason": "unknown or disabled account"})
        conn.commit()
        raise HTTPException(401, BAD_LOGIN)
    if u["locked_until"] and datetime.fromisoformat(u["locked_until"]) > _utcnow():
        audit.append(conn, "auth", u["id"], "login_blocked", email, {"locked_until": u["locked_until"]})
        conn.commit()
        raise HTTPException(423, "Account is locked after too many failed attempts. Try again later.")
    if not auth.verify_password(body.password, u["password_hash"], u["salt"]):
        _record_failure(conn, u, "wrong password")

    enrol = config.REQUIRE_TOTP and not u["totp_enabled"]
    if u["must_change_password"] or enrol:
        secret = vault.dec(u["totp_secret_enc"]) if u["totp_secret_enc"] else None
        if enrol and not secret:
            secret = auth.new_totp_secret()
            conn.execute("UPDATE users SET totp_secret_enc=? WHERE id=?", (vault.enc(secret), u["id"]))
        token, ttl = _start_session(conn, u, "setup")
        audit.append(conn, "auth", u["id"], "first_login_started", _actor(u), {})
        return {"status": "setup_required", "setup_token": token, "expires_in": ttl,
                "must_change_password": u["must_change_password"], "totp_required": config.REQUIRE_TOTP,
                "totp": {"secret": secret, "otpauth_uri": auth.totp_uri(secret, u["email"])} if enrol else None}

    if config.REQUIRE_TOTP:
        if not (body.totp or "").strip():
            return {"status": "totp_required"}
        if not auth.verify_totp(vault.dec(u["totp_secret_enc"]), body.totp):
            _record_failure(conn, u, "wrong authenticator code")
    return _full_login(conn, u)


@app.post(f"{API}/auth/first-login")
def first_login(body: FirstLoginIn, session: dict = Depends(setup_session), conn=Depends(get_conn)):
    u = session["user"]
    updates = {}
    if u["must_change_password"]:
        if not body.new_password:
            raise HTTPException(400, "Choose a new password")
        problem = auth.password_problem(body.new_password)
        if problem:
            raise HTTPException(400, problem)
        if auth.verify_password(body.new_password, u["password_hash"], u["salt"]):
            raise HTTPException(400, "The new password must differ from the temporary one")
        updates["password_hash"], updates["salt"] = auth.hash_password(body.new_password)
    if config.REQUIRE_TOTP:
        if not auth.verify_totp(vault.dec(u["totp_secret_enc"]), body.totp or ""):
            _record_failure(conn, u, "wrong authenticator code during setup")
        updates["totp_enabled"] = 1
    updates["must_change_password"] = 0
    conn.execute(f"UPDATE users SET {', '.join(f'{k}=?' for k in updates)} WHERE id=?", [*updates.values(), u["id"]])
    conn.execute("UPDATE sessions SET revoked=1 WHERE user_id=?", (u["id"],))
    audit.append(conn, "auth", u["id"], "first_login_completed", _actor(u), {"totp_enrolled": config.REQUIRE_TOTP})
    u = row_to_dict(conn.execute("SELECT * FROM users WHERE id=?", (u["id"],)).fetchone())
    return _full_login(conn, u)


@app.post(f"{API}/auth/refresh")
def refresh(session: dict = Depends(current_session), conn=Depends(get_conn)):
    conn.execute("UPDATE sessions SET last_seen=? WHERE jti=?", (now_iso(), session["jti"]))
    token, ttl = auth.create_token(session["user"], session["jti"])
    return {"access_token": token, "token_type": "bearer", "expires_in": ttl}


@app.post(f"{API}/auth/logout")
def logout(session: dict = Depends(current_session), conn=Depends(get_conn)):
    conn.execute("UPDATE sessions SET revoked=1 WHERE jti=?", (session["jti"],))
    u = session["user"]
    audit.append(conn, "auth", u["id"], "logout", _actor(u), {})
    return {"status": "ok"}


@app.get(f"{API}/auth/me")
def me(user: dict = Depends(current_user)):
    return user


@app.put(f"{API}/auth/me")
def update_me(body: ProfileIn, session: dict = Depends(current_session), conn=Depends(get_conn)):
    u = session["user"]
    if config.PUBLIC_DEPLOY and u["email"] in config.SHARED_DEMO_EMAILS:
        raise HTTPException(403, "Shared demo accounts cannot be changed")
    if body.name:
        conn.execute("UPDATE users SET name=? WHERE id=?", (body.name, u["id"]))
    if body.password:
        if not auth.verify_password(body.current_password or "", u["password_hash"], u["salt"]):
            raise HTTPException(400, "Current password is wrong")
        problem = auth.password_problem(body.password)
        if problem:
            raise HTTPException(400, problem)
        h, salt = auth.hash_password(body.password)
        conn.execute("UPDATE users SET password_hash=?, salt=? WHERE id=?", (h, salt, u["id"]))
        conn.execute("UPDATE sessions SET revoked=1 WHERE user_id=? AND jti<>?", (u["id"], session["jti"]))
        audit.append(conn, "auth", u["id"], "password_changed", _actor(u), {})
    return _public_user(conn, row_to_dict(conn.execute("SELECT * FROM users WHERE id=?", (u["id"],)).fetchone()))


# --- Administration (Super Admin) ---------------------------------------------------
AGENCY_TYPES = ("Ministry", "PSU", "Railway zone", "State dept")


@app.get(f"{API}/admin/agencies")
def list_agencies(_u: dict = Depends(admin), conn=Depends(get_conn)):
    return rows_to_dicts(conn.execute("SELECT * FROM agencies ORDER BY id").fetchall())


@app.post(f"{API}/admin/agencies")
def create_agency(body: AgencyIn, user: dict = Depends(admin), conn=Depends(get_conn)):
    if body.type not in AGENCY_TYPES:
        raise HTTPException(400, f"Type must be one of {', '.join(AGENCY_TYPES)}")
    codes = sorted({c.upper() for c in body.portal_codes})
    known = {e["code"] for e in portals.registry()}
    if not codes or set(codes) - known:
        raise HTTPException(400, f"Portal codes must be chosen from {', '.join(sorted(known))}")
    if conn.execute("SELECT 1 FROM agencies WHERE name=?", (body.name,)).fetchone():
        raise HTTPException(409, "An agency with this name already exists")
    cur = conn.execute("INSERT INTO agencies (name, type, portal_codes, created_at) VALUES (?,?,?,?)",
                       (body.name, body.type, service.dumps(codes), now_iso()))
    audit.append(conn, "admin", cur.lastrowid, "agency_created", _actor(user), {"name": body.name, "portals": codes})
    return row_to_dict(conn.execute("SELECT * FROM agencies WHERE id=?", (cur.lastrowid,)).fetchone())


def _admin_user_view(conn, u: dict) -> dict:
    out = _public_user(conn, u)
    locked = bool(u["locked_until"] and datetime.fromisoformat(u["locked_until"]) > _utcnow())
    out.update(is_active=u["is_active"], totp_enabled=u["totp_enabled"],
               must_change_password=u["must_change_password"], locked=locked)
    return out


@app.get(f"{API}/admin/users")
def list_users(_u: dict = Depends(admin), conn=Depends(get_conn)):
    return [_admin_user_view(conn, row_to_dict(r)) for r in conn.execute("SELECT * FROM users ORDER BY id").fetchall()]


@app.post(f"{API}/admin/users")
def create_user(body: UserIn, user: dict = Depends(admin), conn=Depends(get_conn)):
    email = body.email.strip().lower()
    if not EMAIL_RE.match(email):
        raise HTTPException(400, "Invalid email")
    if body.role not in (auth.OFFICER, auth.AUDITOR):
        raise HTTPException(400, "Role must be 'Procurement Officer' or 'Auditor'")
    agency = conn.execute("SELECT * FROM agencies WHERE id=?", (body.agency_id,)).fetchone()
    if not agency:
        raise HTTPException(400, "Unknown agency")
    if conn.execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone():
        raise HTTPException(409, "Email already registered")
    temp = auth.generate_temp_password()
    h, salt = auth.hash_password(temp)
    cur = conn.execute(
        "INSERT INTO users (name, email, password_hash, salt, role, organization, created_at, agency_id,"
        " must_change_password) VALUES (?,?,?,?,?,?,?,?,1)",
        (body.name, email, h, salt, body.role, agency["name"], now_iso(), agency["id"]))
    audit.append(conn, "admin", cur.lastrowid, "user_created", _actor(user),
                 {"email": email, "role": body.role, "agency": agency["name"]})
    created = row_to_dict(conn.execute("SELECT * FROM users WHERE id=?", (cur.lastrowid,)).fetchone())
    return {"user": _admin_user_view(conn, created), "temporary_password": temp}


@app.patch(f"{API}/admin/users/{{user_id}}")
def update_user(user_id: int, body: UserPatch, user: dict = Depends(admin), conn=Depends(get_conn)):
    target = row_to_dict(conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone())
    if not target:
        raise HTTPException(404, "User not found")
    if user_id == user["id"] and (body.is_active is False or body.reset_password or body.reset_totp):
        raise HTTPException(400, "You cannot disable or reset your own account here")
    temp, changes = None, []
    if body.is_active is not None:
        conn.execute("UPDATE users SET is_active=? WHERE id=?", (int(body.is_active), user_id))
        changes.append("enabled" if body.is_active else "disabled")
    if body.unlock:
        conn.execute("UPDATE users SET failed_logins=0, locked_until=NULL WHERE id=?", (user_id,))
        changes.append("unlocked")
    if body.reset_password:
        temp = auth.generate_temp_password()
        h, salt = auth.hash_password(temp)
        conn.execute("UPDATE users SET password_hash=?, salt=?, must_change_password=1 WHERE id=?", (h, salt, user_id))
        changes.append("password reset")
    if body.reset_totp:
        conn.execute("UPDATE users SET totp_secret_enc=NULL, totp_enabled=0 WHERE id=?", (user_id,))
        changes.append("authenticator reset")
    if body.is_active is False or body.reset_password or body.reset_totp:
        conn.execute("UPDATE sessions SET revoked=1 WHERE user_id=?", (user_id,))
    audit.append(conn, "admin", user_id, "user_updated", _actor(user), {"email": target["email"], "changes": changes})
    fresh = row_to_dict(conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone())
    return {"user": _admin_user_view(conn, fresh), "temporary_password": temp}


# --- Audit log -------------------------------------------------------------------
@app.get(f"{API}/audit")
def audit_log(limit: int = Query(100, ge=1, le=500), user: dict = Depends(current_user), conn=Depends(get_conn)):
    """Auditors and officers: their agency's applications, documents and staff, plus hub scans.
    Super Admin: sign-in and administration events."""
    if user["role"] == auth.SUPER_ADMIN:
        where, params = "entity_type IN ('auth','admin','hub')", []
    else:
        where = ("(entity_type='hub'"
                 " OR (entity_type='application' AND entity_id IN (SELECT CAST(id AS TEXT) FROM applications WHERE agency_id=?))"
                 " OR (entity_type='document' AND entity_id IN (SELECT CAST(id AS TEXT) FROM documents WHERE agency_id=?))"
                 " OR (entity_type='auth' AND entity_id IN (SELECT CAST(id AS TEXT) FROM users WHERE agency_id=?)))")
        params = [user["agency_id"]] * 3
    rows = conn.execute(f"SELECT * FROM audit_logs WHERE {where} ORDER BY id DESC LIMIT ?", params + [limit]).fetchall()
    return {"entries": rows_to_dicts(rows), "chain": audit.verify_chain(conn)}


# --- Portals, tenders, bid router ----------------------------------------------------
@app.get(f"{API}/portals")
def list_portals(_u: dict = Depends(current_user), conn=Depends(get_conn)):
    return rows_to_dicts(conn.execute("SELECT id, code, name, operator FROM portals ORDER BY id").fetchall())


@app.get(f"{API}/portals/{{code}}/rules")
def portal_rules(code: str, _u: dict = Depends(current_user)):
    try:
        return portals.summary(code)
    except KeyError:
        raise HTTPException(404, "Unknown portal code")


@app.get(f"{API}/tenders")
def tenders(portal: Optional[str] = None, user: dict = Depends(current_user), conn=Depends(get_conn)):
    sql, params = "SELECT * FROM tenders WHERE 1=1", []
    if user["role"] != auth.SUPER_ADMIN:
        sql += " AND agency_id=?"
        params.append(user["agency_id"])
    if portal:
        sql += " AND portal_code=?"
        params.append(portal.upper())
    return rows_to_dicts(conn.execute(sql + " ORDER BY id", params).fetchall())


@app.get(f"{API}/tenders/{{tender_id}}")
def tender(tender_id: int, user: dict = Depends(viewer), conn=Depends(get_conn)):
    t = service.get_tender(conn, tender_id)
    if t["agency_id"] != user["agency_id"]:
        raise HTTPException(403, "This tender belongs to another agency")
    return t


@app.post(f"{API}/bids/resolve")
def resolve_bid(body: ResolveIn, user: dict = Depends(viewer), conn=Depends(get_conn)):
    result = service.resolve_bid(conn, body.bid_id, user["agency_id"])
    if not result:
        return JSONResponse(status_code=422, content={"detail": {
            "message": "Bid ID does not match any supported portal format",
            "supported_formats": portals.supported_formats()}})
    if result["tender"] and not result["tender"]["your_agency"]:
        result["tender"] = {"your_agency": False, "agency": result["tender"]["agency"]}
    return result


# --- Compliance -----------------------------------------------------------------
@app.post(f"{API}/compliance/verify")
def verify(body: ApplicationIn, user: dict = Depends(officer), conn=Depends(get_conn)):
    return service.create_application(conn, body.model_dump(), _actor(user), agency_id=user["agency_id"])


@app.get(f"{API}/compliance/applications")
def applications(portal: Optional[str] = None, risk: Optional[str] = None, status: Optional[str] = None,
                 q: Optional[str] = None, user: dict = Depends(viewer), conn=Depends(get_conn)):
    return service.list_applications(conn, user["agency_id"], portal, risk, status, q)


@app.get(f"{API}/compliance/applications/{{app_id}}")
def application(app_id: int, user: dict = Depends(viewer), conn=Depends(get_conn)):
    return service.application_detail(conn, app_id, user["agency_id"])


@app.patch(f"{API}/compliance/applications/{{app_id}}/verdict")
def verdict(app_id: int, body: VerdictIn, user: dict = Depends(officer), conn=Depends(get_conn)):
    return service.set_verdict(conn, app_id, body.verdict, body.remarks, _actor(user), user["agency_id"])


@app.get(f"{API}/compliance/applications/{{app_id}}/audit")
def application_audit(app_id: int, user: dict = Depends(viewer), conn=Depends(get_conn)):
    service.get_application(conn, app_id, user["agency_id"])
    return {"entries": audit.entries_for(conn, "application", app_id), "chain": audit.verify_chain(conn)}


@app.post(f"{API}/compliance/applications/{{app_id}}/documents")
def upload_document(app_id: int, file: UploadFile = File(...), name: str = Form(..., min_length=2, max_length=80),
                    signed: bool = Form(True), user: dict = Depends(officer), conn=Depends(get_conn)):
    service.get_application(conn, app_id, user["agency_id"])
    data = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "File larger than 10 MB")
    filename = os.path.basename(file.filename or "document.pdf")[:120]
    if not filename.lower().endswith(".pdf") or not data.startswith(b"%PDF"):
        raise HTTPException(400, "Only PDF files are accepted")
    return service.upload_document(conn, app_id, data, filename, name, signed, _actor(user), user["agency_id"])


# --- Document vault ---------------------------------------------------------------
LINK_SECONDS = 120


@app.post(f"{API}/documents/{{doc_id}}/link")
def document_link(doc_id: int, user: dict = Depends(viewer), conn=Depends(get_conn)):
    """Short-lived signed URL for the in-browser PDF viewer (an iframe cannot send headers)."""
    service.get_document(conn, doc_id, user["agency_id"])
    exp = int(datetime.now(timezone.utc).timestamp()) + LINK_SECONDS
    sig = auth.sign_link(doc_id, user["id"], exp)
    return {"url": f"{API}/documents/{doc_id}?uid={user['id']}&exp={exp}&sig={sig}", "expires_in": LINK_SECONDS}


@app.get(f"{API}/documents/{{doc_id}}")
def get_document(doc_id: int, download: bool = False, uid: Optional[int] = None, exp: Optional[int] = None,
                 sig: Optional[str] = None, authorization: Optional[str] = Header(None), conn=Depends(get_conn)):
    if sig and uid and exp:
        if not auth.check_link(doc_id, uid, exp, sig):
            raise HTTPException(401, "Link expired or invalid")
        u = row_to_dict(conn.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone())
        if not u or not u["is_active"]:
            raise HTTPException(401, "Link expired or invalid")
        via = "signed_link"
    else:
        u = _session(authorization, conn, "full")["user"]
        via = "session"
    if u["role"] not in (auth.OFFICER, auth.AUDITOR) or u["agency_id"] is None:
        raise HTTPException(403, "Only officers and auditors can open documents")
    doc, data = service.read_document(conn, doc_id, u["agency_id"])
    audit.append(conn, "document", doc_id, "downloaded" if download else "viewed", _actor(u),
                 {"application_id": doc["application_id"], "name": doc["name"], "sha256": doc["sha256"], "via": via})
    disposition = "attachment" if download else "inline"
    return Response(data, media_type="application/pdf", headers={
        "Content-Disposition": f"{disposition}; filename*=UTF-8''{quote(doc['filename'] or 'document.pdf')}",
        "Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})


@app.post(f"{API}/documents/{{doc_id}}/extract")
def rerun_extraction(doc_id: int, user: dict = Depends(officer), conn=Depends(get_conn)):
    return service.rerun_ai(conn, doc_id, _actor(user), user["agency_id"])


@app.get(f"{API}/ai/status")
def ai_status(_u: dict = Depends(current_user)):
    return gemini_client.status()


# --- Review queue ---------------------------------------------------------------
@app.get(f"{API}/review")
def review_queue(user: dict = Depends(viewer), conn=Depends(get_conn)):
    return service.review_queue(conn, user["agency_id"])


@app.post(f"{API}/findings/{{finding_id}}/review")
def review_finding(finding_id: int, body: ReviewIn, user: dict = Depends(officer), conn=Depends(get_conn)):
    return service.review_finding(conn, finding_id, body.action, body.remarks, _actor(user), user["agency_id"])


# --- Hub ------------------------------------------------------------------------
@app.get(f"{API}/hub/stats")
def hub_stats(user: dict = Depends(current_user), conn=Depends(get_conn)):
    return service.hub_stats(conn, user["agency_id"] if user["agency_id"] is not None else -1)


def ingest_portal(x_portal_key: Optional[str] = Header(None), conn=Depends(get_conn)) -> dict:
    if not x_portal_key:
        raise HTTPException(401, "X-Portal-Key header required")
    portal = row_to_dict(conn.execute("SELECT * FROM portals WHERE api_key_hash=?",
                                      (auth.hash_api_key(x_portal_key),)).fetchone())
    if not portal:
        raise HTTPException(401, "Invalid portal key")
    return portal


@app.post(f"{API}/hub/ingest")
def ingest(body: ApplicationIn, portal: dict = Depends(ingest_portal), conn=Depends(get_conn)):
    data = body.model_dump()
    if data.get("portal_code") and data["portal_code"].upper() != portal["code"]:
        raise HTTPException(403, f"This key belongs to {portal['code']}")
    data["portal_code"] = portal["code"]
    created = service.create_application(conn, data, f"Portal:{portal['code']}")
    # Portals get an acknowledgement and the result, not the stored record.
    return {k: created[k] for k in ("id", "bid_id", "portal_code", "company_name", "score", "risk",
                                    "recommendation", "status", "checks", "created_at")}


@app.post(f"{API}/hub/collusion/scan")
def collusion_scan(user: dict = Depends(officer), conn=Depends(get_conn)):
    return service.run_collusion_scan(conn, _actor(user))


@app.get(f"{API}/hub/collusion/clusters")
def clusters(user: dict = Depends(viewer), conn=Depends(get_conn)):
    return service.list_clusters(conn, user["agency_id"])


@app.get(f"{API}/hub/collusion/clusters/{{cluster_id}}")
def cluster(cluster_id: int, user: dict = Depends(viewer), conn=Depends(get_conn)):
    c = service.get_cluster(conn, cluster_id, user["agency_id"])
    if not c["application_ids"]:
        raise HTTPException(403, "No bids from your agency are in this cluster")
    c["applications"] = [service.application_detail(conn, i, user["agency_id"]) for i in c["application_ids"]]
    for a in c["applications"]:
        a.pop("clusters", None)
    return c


# --- Notifications, support, assistant ------------------------------------------------
@app.get(f"{API}/notifications")
def notifications(user: dict = Depends(current_user), conn=Depends(get_conn)):
    rows = conn.execute("SELECT * FROM notifications WHERE user_id IS NULL OR user_id=? ORDER BY id DESC",
                        (user["id"],)).fetchall()
    return rows_to_dicts(rows)


@app.patch(f"{API}/notifications/{{nid}}/read")
def mark_read(nid: int, user: dict = Depends(current_user), conn=Depends(get_conn)):
    row = conn.execute("SELECT * FROM notifications WHERE id=? AND (user_id IS NULL OR user_id=?)",
                       (nid, user["id"])).fetchone()
    if not row:
        raise HTTPException(404, "Notification not found")
    conn.execute("UPDATE notifications SET is_read=1 WHERE id=?", (nid,))
    return row_to_dict(conn.execute("SELECT * FROM notifications WHERE id=?", (nid,)).fetchone())


@app.post(f"{API}/support/tickets")
def create_ticket(body: TicketIn, user: dict = Depends(current_user), conn=Depends(get_conn)):
    cur = conn.execute(
        "INSERT INTO support_tickets (subject, category, description, email, status, created_at) VALUES (?,?,?,?,?,?)",
        (body.subject, body.category, body.description, user["email"], "Open", now_iso()))
    return row_to_dict(conn.execute("SELECT * FROM support_tickets WHERE id=?", (cur.lastrowid,)).fetchone())


@app.get(f"{API}/support/tickets")
def list_tickets(user: dict = Depends(current_user), conn=Depends(get_conn)):
    if user["role"] == auth.SUPER_ADMIN:
        rows = conn.execute("SELECT * FROM support_tickets ORDER BY id DESC").fetchall()
    else:
        rows = conn.execute("SELECT * FROM support_tickets WHERE email=? ORDER BY id DESC", (user["email"],)).fetchall()
    return rows_to_dicts(rows)


@app.post(f"{API}/assistant/chat")
def chat(body: ChatIn, user: dict = Depends(current_user), conn=Depends(get_conn)):
    return assistant.reply(conn, body.message, user, body.application_id)


# --- Seed -------------------------------------------------------------------------
@app.post(f"{API}/seed")
def reseed(_user: dict = Depends(admin), conn=Depends(get_conn)):
    return seed.reset_and_seed(conn)
