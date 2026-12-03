"""Encrypted document vault and field-level encryption (AES-256-GCM).

Files: each file gets a random 256-bit data key. The file is encrypted with the
data key, and the data key is wrapped (encrypted) with VAULT_KEY. Only the
ciphertext is written to backend/vault/. Plaintext never touches the disk.

Fields: PAN, GSTIN, directors and TOTP secrets are stored as "enc:v1:<b64>" with
VAULT_KEY directly. Search / matching uses a keyed hash (HMAC-SHA256 with a key
derived from VAULT_KEY), so equal values match without being decryptable.
"""
import base64
import hashlib
import hmac
import json
import os
import secrets

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from config import BASE_DIR, VAULT_KEY

VAULT_DIR = os.environ.get("GEM_VAULT_DIR") or os.path.join(BASE_DIR, "vault")
_PREFIX = "enc:v1:"
_HASH_KEY = hmac.new(VAULT_KEY, b"pro-cure/search-hash/v1", hashlib.sha256).digest()
_FIELD_AAD = b"pro-cure/field/v1"


# --- Files ------------------------------------------------------------------
def encrypt_file(data: bytes) -> dict:
    """Encrypt bytes into the vault. Returns metadata to store in the documents table."""
    os.makedirs(VAULT_DIR, exist_ok=True)
    data_key = AESGCM.generate_key(bit_length=256)
    nonce = secrets.token_bytes(12)
    ciphertext = AESGCM(data_key).encrypt(nonce, data, None)
    wrap_nonce = secrets.token_bytes(12)
    wrapped = AESGCM(VAULT_KEY).encrypt(wrap_nonce, data_key, b"pro-cure/dek")
    name = f"{secrets.token_hex(16)}.bin"
    with open(os.path.join(VAULT_DIR, name), "wb") as fh:
        fh.write(ciphertext)
    return {
        "vault_file": name,
        "nonce": base64.b64encode(nonce).decode(),
        "wrapped_key": base64.b64encode(wrap_nonce + wrapped).decode(),
        "sha256": hashlib.sha256(data).hexdigest(),
        "size": len(data),
    }


def decrypt_file(doc: dict) -> bytes:
    """Decrypt a vault file and check its SHA-256 against the stored plaintext hash."""
    blob = base64.b64decode(doc["wrapped_key"])
    data_key = AESGCM(VAULT_KEY).decrypt(blob[:12], blob[12:], b"pro-cure/dek")
    with open(os.path.join(VAULT_DIR, os.path.basename(doc["vault_file"])), "rb") as fh:
        ciphertext = fh.read()
    data = AESGCM(data_key).decrypt(base64.b64decode(doc["nonce"]), ciphertext, None)
    if hashlib.sha256(data).hexdigest() != doc["sha256"]:
        raise ValueError("Integrity check failed: SHA-256 does not match")
    return data


# --- Fields -----------------------------------------------------------------
def enc(value) -> str | None:
    """Encrypt a string (or JSON-serialisable value). None / '' stay as-is."""
    if value is None or value == "":
        return value
    raw = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    nonce = secrets.token_bytes(12)
    ct = AESGCM(VAULT_KEY).encrypt(nonce, raw.encode("utf-8"), _FIELD_AAD)
    return _PREFIX + base64.b64encode(nonce + ct).decode()


def dec(value: str | None) -> str | None:
    if not isinstance(value, str) or not value.startswith(_PREFIX):
        return value
    blob = base64.b64decode(value[len(_PREFIX):])
    return AESGCM(VAULT_KEY).decrypt(blob[:12], blob[12:], _FIELD_AAD).decode("utf-8")


def dec_json(value, default=None):
    plain = dec(value)
    if plain is None or plain == "":
        return default
    if isinstance(plain, str):
        try:
            return json.loads(plain)
        except json.JSONDecodeError:
            return default
    return plain


def norm(value: str | None) -> str:
    return " ".join((value or "").upper().split())


def search_hash(value: str | None) -> str | None:
    """Keyed hash of a normalised value, for exact-match search and collusion matching."""
    v = norm(value)
    if not v:
        return None
    return hmac.new(_HASH_KEY, v.encode("utf-8"), hashlib.sha256).hexdigest()


def mask_pan(pan: str | None) -> str:
    pan = pan or ""
    return pan[:2] + "•••••" + pan[-3:] if len(pan) == 10 else ("•" * len(pan))
