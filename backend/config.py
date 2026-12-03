"""Configuration from environment variables, optionally loaded from backend/.env.

Secrets (JWT_SECRET, VAULT_KEY, GEMINI_API_KEY) are only ever read here and are
never logged, returned by the API or sent to the frontend.
"""
import base64
import os
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def _load_dotenv(path: str) -> None:
    """Minimal .env parser: KEY=VALUE lines, # comments. Real env vars win."""
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key, value = key.strip(), value.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = value


_load_dotenv(os.path.join(BASE_DIR, ".env"))


def _fail(msg: str):
    sys.stderr.write(f"\n[PRO-cure] Configuration error: {msg}\n"
                     "Run  python make_env.py  inside backend/ to create a .env file, then start again.\n\n")
    raise SystemExit(1)


JWT_SECRET = os.environ.get("JWT_SECRET", "")
if len(JWT_SECRET) < 32:
    _fail("JWT_SECRET is missing or shorter than 32 characters.")

try:
    VAULT_KEY = base64.b64decode(os.environ.get("VAULT_KEY", ""), validate=True)
except ValueError:
    VAULT_KEY = b""
if len(VAULT_KEY) != 32:
    _fail("VAULT_KEY must be 32 random bytes, base64-encoded (44 characters).")

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "").strip() or "gemini-3.5-flash"
# Tried when the main model is overloaded or unavailable. Set to "none" to disable.
GEMINI_FALLBACK_MODEL = os.environ.get("GEMINI_FALLBACK_MODEL", "").strip() or "gemini-3.5-flash-lite"
GEMINI_BACKEND = (os.environ.get("GEMINI_BACKEND", "").strip() or "aistudio").lower()
VERTEX_PROJECT = os.environ.get("VERTEX_PROJECT", "").strip()
VERTEX_LOCATION = os.environ.get("VERTEX_LOCATION", "").strip() or "us-central1"
VERTEX_ACCESS_TOKEN = os.environ.get("VERTEX_ACCESS_TOKEN", "").strip()
GEMINI_TIMEOUT = float(os.environ.get("GEMINI_TIMEOUT", "30"))

# Authenticator-app (TOTP) second step at login. Off unless REQUIRE_TOTP=1.
REQUIRE_TOTP = os.environ.get("REQUIRE_TOTP", "").strip() == "1"

# Public deployment: the officer and auditor demo logins stay published so judges can sign
# in directly; the Super Admin password must be private so nobody can take over the accounts.
PUBLIC_DEPLOY = os.environ.get("PUBLIC_DEPLOY", "").strip() == "1"
SHARED_DEMO_EMAILS = ("officer@cpcl.demo", "auditor@cpcl.demo", "officer@nr.demo")
SEED_ADMIN_PASSWORD = os.environ.get("SEED_ADMIN_PASSWORD", "").strip()
if PUBLIC_DEPLOY and (len(SEED_ADMIN_PASSWORD) < 10 or SEED_ADMIN_PASSWORD == "SuperAdmin@123"):
    _fail("PUBLIC_DEPLOY=1 needs a private SEED_ADMIN_PASSWORD of at least 10 characters.")

FRONTEND_ORIGIN = os.environ.get("FRONTEND_ORIGIN", "http://localhost:3000")
