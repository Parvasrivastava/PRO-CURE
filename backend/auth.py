"""Officer-only authentication: PBKDF2 passwords, TOTP 2FA, lockout, idle-timeout JWT sessions."""
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

import jwt
import pyotp

from config import JWT_SECRET

SUPER_ADMIN = "Super Admin"
OFFICER = "Procurement Officer"
AUDITOR = "Auditor"
ROLES = (SUPER_ADMIN, OFFICER, AUDITOR)

JWT_ALG = "HS256"
IDLE_MINUTES = 15          # access token lifetime; refreshed while the officer is active
SETUP_MINUTES = 10         # limited token for first-login password change + TOTP enrolment
MAX_FAILED_LOGINS = 5
LOCKOUT_MINUTES = 15
PBKDF2_ROUNDS = 200_000
TOTP_ISSUER = "PRO-cure"


# --- Passwords --------------------------------------------------------------
def hash_password(password: str, salt: str | None = None) -> tuple[str, str]:
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), PBKDF2_ROUNDS)
    return digest.hex(), salt


def verify_password(password: str, password_hash: str, salt: str) -> bool:
    candidate, _ = hash_password(password, salt)
    return hmac.compare_digest(candidate, password_hash)


def generate_temp_password() -> str:
    """Readable temporary password that satisfies the password policy."""
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789"
    core = "".join(secrets.choice(alphabet) for _ in range(10))
    return f"{core[:5]}-{core[5:]}#{secrets.randbelow(90) + 10}"


def password_problem(password: str) -> str | None:
    if len(password) < 10:
        return "Password must be at least 10 characters"
    if not any(c.isupper() for c in password) or not any(c.islower() for c in password):
        return "Password needs upper- and lower-case letters"
    if not any(c.isdigit() for c in password):
        return "Password needs a digit"
    if all(c.isalnum() for c in password):
        return "Password needs a symbol"
    return None


# --- TOTP -------------------------------------------------------------------
def new_totp_secret() -> str:
    return pyotp.random_base32()


def totp_uri(secret: str, email: str) -> str:
    return pyotp.TOTP(secret).provisioning_uri(name=email, issuer_name=TOTP_ISSUER)


def verify_totp(secret: str, code: str) -> bool:
    code = "".join(ch for ch in (code or "") if ch.isdigit())
    return len(code) == 6 and pyotp.TOTP(secret).verify(code, valid_window=1)


# --- Tokens -----------------------------------------------------------------
def create_token(user: dict, jti: str, stage: str = "full") -> tuple[str, int]:
    minutes = IDLE_MINUTES if stage == "full" else SETUP_MINUTES
    payload = {
        "sub": str(user["id"]),
        "role": user["role"],
        "agency": user.get("agency_id"),
        "stage": stage,
        "jti": jti,
        "exp": datetime.now(timezone.utc) + timedelta(minutes=minutes),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALG), minutes * 60


def decode_token(token: str) -> dict | None:
    try:
        return jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALG])
    except jwt.PyJWTError:
        return None


def new_jti() -> str:
    return secrets.token_hex(16)


# --- Signed document links ---------------------------------------------------
def sign_link(doc_id: int, user_id: int, expires: int) -> str:
    msg = f"doc:{doc_id}:{user_id}:{expires}".encode()
    return hmac.new(JWT_SECRET.encode(), msg, hashlib.sha256).hexdigest()


def check_link(doc_id: int, user_id: int, expires: int, sig: str) -> bool:
    if expires < int(datetime.now(timezone.utc).timestamp()):
        return False
    return hmac.compare_digest(sign_link(doc_id, user_id, expires), sig or "")


# --- Portal API keys ----------------------------------------------------------
def hash_api_key(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def portal_keys_from_env() -> dict[str, str]:
    """PORTAL_KEYS="GEM:key1,IREPS:key2". Missing portals get a demo key '<code>-demo-key'."""
    import os
    raw = os.environ.get("PORTAL_KEYS", "")
    keys = {}
    for part in raw.split(","):
        if ":" in part:
            code, key = part.split(":", 1)
            keys[code.strip().upper()] = key.strip()
    return keys
