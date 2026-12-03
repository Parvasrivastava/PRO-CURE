"""Create backend/.env with fresh random secrets.  Usage:  python make_env.py

Leaves GEMINI_API_KEY empty: paste your own key after the = sign
(without a key, the AI features run in mock mode).
"""
import base64
import os
import secrets

path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
if os.path.exists(path):
    raise SystemExit(f"{path} already exists. Delete it first if you really want new keys "
                     "(old encrypted documents will become unreadable).")
with open(path, "w", encoding="utf-8") as fh:
    fh.write("# Local secrets for PRO-cure. Git-ignored: never commit this file.\n")
    fh.write("# Paste your Gemini key from https://aistudio.google.com/apikey after the = sign.\n")
    fh.write("GEMINI_API_KEY=\n")
    fh.write(f"JWT_SECRET={secrets.token_urlsafe(48)}\n")
    fh.write(f"VAULT_KEY={base64.b64encode(secrets.token_bytes(32)).decode()}\n")
print(f"Created {path}")
