"""Password hashing (salted PBKDF2, standard library only) and JWT helpers."""
import hashlib
import hmac
import logging
import os
import secrets
from datetime import datetime, timedelta, timezone

import jwt

log = logging.getLogger("gem.auth")

ROLES = ("Procurement Officer", "Bidder", "Portal Admin")
OFFICER = "Procurement Officer"
BIDDER = "Bidder"

_DEV_SECRET = "dev-only-change-me-gem-compliance-hub"
JWT_SECRET = os.environ.get("JWT_SECRET") or _DEV_SECRET
if JWT_SECRET == _DEV_SECRET:
    log.warning("JWT_SECRET not set: using an insecure development secret. Set it in your environment.")
JWT_ALG = "HS256"
TOKEN_HOURS = 12
PBKDF2_ROUNDS = 200_000


def hash_password(password: str, salt: str | None = None) -> tuple[str, str]:
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), PBKDF2_ROUNDS)
    return digest.hex(), salt


def verify_password(password: str, password_hash: str, salt: str) -> bool:
    candidate, _ = hash_password(password, salt)
    return hmac.compare_digest(candidate, password_hash)


def create_token(user: dict) -> str:
    payload = {
        "sub": str(user["id"]),
        "email": user["email"],
        "role": user["role"],
        "exp": datetime.now(timezone.utc) + timedelta(hours=TOKEN_HOURS),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALG)


def decode_token(token: str) -> dict | None:
    try:
        return jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALG])
    except jwt.PyJWTError:
        return None


def hash_api_key(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def portal_keys_from_env() -> dict[str, str]:
    """PORTAL_KEYS="GEM:key1,IREPS:key2". Missing portals get a demo key '<code>-demo-key'."""
    raw = os.environ.get("PORTAL_KEYS", "")
    keys = {}
    for part in raw.split(","):
        if ":" in part:
            code, key = part.split(":", 1)
            keys[code.strip().upper()] = key.strip()
    return keys
