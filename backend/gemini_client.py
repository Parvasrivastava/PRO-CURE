"""The only module that talks to Gemini (REST, standard-library urllib).

  extract_fields(pdf_bytes, doc_type) -> {mode, model, fields{name: {value, confidence}}, raw, ...}
  answer(question, context_chunks)    -> {answer, citations[], mode, model}
  status()                            -> {mode, model, backend}   (never includes the key)

Backends: GEMINI_BACKEND=aistudio (default, generativelanguage.googleapis.com) or
vertex (aiplatform.googleapis.com: express-mode API key, or VERTEX_ACCESS_TOKEN with
VERTEX_PROJECT / VERTEX_LOCATION). Switching is configuration only.

Without GEMINI_API_KEY (or on repeated failure) every call falls back to a
deterministic mock, and results say mode="mock" so the UI can show "AI offline".
"""
import base64
import json
import logging
import random
import re
import time
import urllib.error
import urllib.request
import zlib

import config
from db import connect, now_iso

log = logging.getLogger("gem.gemini")

FIELDS = ["pan", "gstin", "company_name", "signatory_name", "is_signed", "local_content_pct", "issue_date", "issuer"]
_FIELD_TYPES = {"is_signed": "BOOLEAN", "local_content_pct": "NUMBER"}
MAX_ATTEMPTS = 3  # per model


class GeminiError(Exception):
    pass


# --- Transport ---------------------------------------------------------------
def enabled() -> bool:
    if config.GEMINI_BACKEND == "vertex":
        return bool(config.GEMINI_API_KEY or (config.VERTEX_ACCESS_TOKEN and config.VERTEX_PROJECT))
    return bool(config.GEMINI_API_KEY)


def status() -> dict:
    return {"mode": "gemini" if enabled() else "mock", "model": config.GEMINI_MODEL,
            "backend": config.GEMINI_BACKEND}


def _endpoint(model: str) -> tuple[str, dict]:
    headers = {"Content-Type": "application/json"}
    if config.GEMINI_BACKEND == "vertex":
        if config.VERTEX_ACCESS_TOKEN and config.VERTEX_PROJECT:
            loc = config.VERTEX_LOCATION
            url = (f"https://{loc}-aiplatform.googleapis.com/v1/projects/{config.VERTEX_PROJECT}"
                   f"/locations/{loc}/publishers/google/models/{model}:generateContent")
            headers["Authorization"] = f"Bearer {config.VERTEX_ACCESS_TOKEN}"
        else:  # Vertex AI express mode (API key)
            url = f"https://aiplatform.googleapis.com/v1/publishers/google/models/{model}:generateContent"
            headers["x-goog-api-key"] = config.GEMINI_API_KEY
    else:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        headers["x-goog-api-key"] = config.GEMINI_API_KEY  # header, never in the URL
    return url, headers


def _post(body: dict) -> tuple[dict, str]:
    """POST to the configured model, then the fallback model if that one stays unavailable.

    Returns (response, model actually used).
    """
    models = [config.GEMINI_MODEL]
    if config.GEMINI_FALLBACK_MODEL not in ("none", config.GEMINI_MODEL):
        models.append(config.GEMINI_FALLBACK_MODEL)
    for i, model in enumerate(models):
        try:
            return _post_model(model, body), model
        except GeminiError as e:
            if i == len(models) - 1:
                raise
            log.warning("Gemini model %s unavailable (%s), trying %s", model, e, models[i + 1])
    raise GeminiError("no model configured")


def _post_model(model: str, body: dict) -> dict:
    """POST with retry + exponential backoff on timeouts, 429 and 5xx."""
    url, headers = _endpoint(model)
    data = json.dumps(body).encode("utf-8")
    delay = 1.5
    last = "unknown error"
    for attempt in range(1, MAX_ATTEMPTS + 1):
        req = urllib.request.Request(url, data=data, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=config.GEMINI_TIMEOUT) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            last = f"HTTP {e.code}"
            if e.code in (429, 500, 502, 503, 504) and attempt < MAX_ATTEMPTS:
                retry_after = e.headers.get("Retry-After") if e.headers else None
                wait = float(retry_after) if retry_after and retry_after.isdigit() else delay
                log.warning("Gemini %s, retry %d in %.1fs", last, attempt, wait)
                time.sleep(min(wait, 20) + random.random() * 0.3)
                delay *= 2
                continue
            detail = ""
            try:
                detail = json.loads(e.read().decode("utf-8")).get("error", {}).get("message", "")[:200]
            except Exception:
                pass
            raise GeminiError(f"{last} {detail}".strip()) from None
        except (urllib.error.URLError, TimeoutError) as e:
            last = f"network: {getattr(e, 'reason', e)}"
            if attempt < MAX_ATTEMPTS:
                log.warning("Gemini %s, retry %d in %.1fs", last, attempt, delay)
                time.sleep(delay)
                delay *= 2
                continue
            raise GeminiError(last) from None
    raise GeminiError(last)


def _generate_json(parts: list, schema: dict, system: str) -> tuple[dict, str, str]:
    """Call Gemini for structured JSON. Retries once on invalid JSON."""
    body = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": parts}],
        "generationConfig": {"temperature": 0, "responseMimeType": "application/json", "responseSchema": schema},
    }
    for attempt in (1, 2):
        resp, model = _post(body)
        try:
            text = resp["candidates"][0]["content"]["parts"][0]["text"]
            return json.loads(text), text, model
        except (KeyError, IndexError, json.JSONDecodeError, TypeError):
            reason = (resp.get("promptFeedback") or {}).get("blockReason") or "invalid JSON"
            log.warning("Gemini returned %s (attempt %d)", reason, attempt)
    raise GeminiError("Gemini did not return valid JSON")


# --- Document field extraction ------------------------------------------------
DOC_HINTS = {
    "pan_card": "an Indian PAN card (Income Tax Department)",
    "gst_certificate": "a GST registration certificate (Form GST REG-06)",
    "balance_sheet": "an audited balance sheet / financial statement",
    "mii_declaration": "a Make in India local-content self-declaration / certificate",
    "integrity_pact": "an Integrity Pact signed by the bidder",
    "rdso_approval": "an RDSO vendor approval certificate",
    "registration": "a contractor / vendor registration certificate",
}


def _extract_schema() -> dict:
    props = {}
    for f in FIELDS:
        props[f] = {"type": "OBJECT", "properties": {
            "value": {"type": _FIELD_TYPES.get(f, "STRING"), "nullable": True},
            "confidence": {"type": "NUMBER"}}, "required": ["value", "confidence"]}
    return {"type": "OBJECT", "properties": props, "required": FIELDS}


def _cache_get(sha: str, doc_type: str, model: str):
    with connect() as conn:
        row = conn.execute("SELECT result FROM ai_cache WHERE sha256=? AND doc_type=? AND model=?",
                           (sha, doc_type, model)).fetchone()
    return json.loads(row["result"]) if row else None


def _cache_put(sha: str, doc_type: str, model: str, result: dict):
    with connect() as conn:
        conn.execute("INSERT OR REPLACE INTO ai_cache (sha256, doc_type, model, result, created_at) VALUES (?,?,?,?,?)",
                     (sha, doc_type, model, json.dumps(result), now_iso()))


def extract_fields(pdf_bytes: bytes, doc_type: str) -> dict:
    import hashlib
    sha = hashlib.sha256(pdf_bytes).hexdigest()
    if enabled():
        cached = _cache_get(sha, doc_type, config.GEMINI_MODEL)
        if cached:
            return {**cached, "cached": True}
        system = ("You extract fields from Indian public-procurement documents for a compliance officer. "
                  "Return only what is printed in the document. Use null when a field is absent or unreadable. "
                  "confidence is 0-1: 1 only when the text is clearly legible. is_signed is true only if you see "
                  "a signature, a digital-signature block or a 'digitally signed by' stamp. "
                  "local_content_pct is the declared Make in India local content percentage as a number. "
                  "issue_date as YYYY-MM-DD.")
        prompt = (f"This should be {DOC_HINTS.get(doc_type, 'a bid document')}. Extract: PAN, GSTIN, company name, "
                  "authorised signatory name, whether it is signed, local content %, issue date and issuer.")
        parts = [{"inlineData": {"mimeType": "application/pdf", "data": base64.b64encode(pdf_bytes).decode()}},
                 {"text": prompt}]
        try:
            parsed, raw, model = _generate_json(parts, _extract_schema(), system)
            result = {"mode": "gemini", "model": model, "fields": _clean_fields(parsed), "raw": raw}
            _cache_put(sha, doc_type, config.GEMINI_MODEL, result)
            return result
        except GeminiError as e:
            log.warning("Gemini extraction failed, using mock: %s", e)
            return {**_mock_extract(pdf_bytes), "error": str(e)}
    return _mock_extract(pdf_bytes)


def _clean_fields(parsed: dict) -> dict:
    out = {}
    for f in FIELDS:
        item = parsed.get(f) or {}
        value = item.get("value")
        if isinstance(value, str):
            value = value.strip() or None
        try:
            conf = max(0.0, min(1.0, float(item.get("confidence", 0))))
        except (TypeError, ValueError):
            conf = 0.0
        out[f] = {"value": value, "confidence": round(conf, 2)}
    return out


# --- Mock (deterministic, offline) ---------------------------------------------
def pdf_text(pdf_bytes: bytes) -> str:
    """Rough text from a PDF: literal strings in raw and Flate-compressed content streams."""
    chunks = [pdf_bytes]
    for m in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", pdf_bytes, re.S):
        try:
            chunks.append(zlib.decompress(m.group(1)))
        except zlib.error:
            pass
    text = []
    for c in chunks:
        for s in re.findall(rb"\(((?:\\.|[^\\)])*)\)", c):
            text.append(s.replace(rb"\(", b"(").replace(rb"\)", b")").decode("latin-1", "ignore"))
    return "\n".join(text)


def _mock_extract(pdf_bytes: bytes) -> dict:
    text = pdf_text(pdf_bytes)
    fields = {f: {"value": None, "confidence": 0.0} for f in FIELDS}

    def labelled(label_re: str, value_re: str):
        m = re.search(label_re + r"\s*[:\-]?\s*" + value_re, text, re.I)
        return m.group(1).strip() if m else None

    pan = labelled(r"PAN", r"([A-Z]{5}[0-9]{4}[A-Z])") or (re.search(r"\b([A-Z]{5}[0-9]{4}[A-Z])\b", text) or [None, None])[1]
    if pan:
        fields["pan"] = {"value": pan, "confidence": 0.9}
    gst = re.search(r"\b([0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z])\b", text)
    if gst:
        fields["gstin"] = {"value": gst.group(1), "confidence": 0.9}
    company = labelled(r"(?:Company|Name of (?:the )?(?:Firm|Bidder|Company)|Legal Name)", r"([^\n]{3,80})")
    if company:
        fields["company_name"] = {"value": company, "confidence": 0.85}
    signatory = labelled(r"(?:Authori[sz]ed Signatory|Signed by|Signatory)", r"([A-Z][A-Za-z.\s]{2,40}?)(?:,|\n|$)")
    if signatory:
        fields["signatory_name"] = {"value": signatory.strip(), "confidence": 0.8}
    lc = labelled(r"Local content", r"(\d{1,3}(?:\.\d+)?)\s*%")
    if lc:
        fields["local_content_pct"] = {"value": float(lc), "confidence": 0.85}
    date = re.search(r"\b(20\d{2}-\d{2}-\d{2})\b", text)
    if date:
        fields["issue_date"] = {"value": date.group(1), "confidence": 0.8}
    issuer = labelled(r"Issued by", r"([^\n]{3,80})")
    if issuer:
        fields["issuer"] = {"value": issuer, "confidence": 0.8}
    if b"/ByteRange" in pdf_bytes and b"/Sig" in pdf_bytes:
        fields["is_signed"] = {"value": True, "confidence": 0.95}
    elif re.search(r"digitally signed by|signed by", text, re.I):
        fields["is_signed"] = {"value": True, "confidence": 0.8}
    elif re.search(r"\bunsigned\b|signature:\s*$", text, re.I | re.M):
        fields["is_signed"] = {"value": False, "confidence": 0.8}
    else:
        fields["is_signed"] = {"value": None, "confidence": 0.3}
    return {"mode": "mock", "model": "mock-regex-v1", "fields": fields,
            "raw": json.dumps({"text_chars": len(text)})}


# --- Grounded Q&A -----------------------------------------------------------------
def answer(question: str, context_chunks: list[dict]) -> dict:
    """context_chunks: [{source, section, text}]. Answers only from the chunks, with citations."""
    if not context_chunks:
        return {"answer": "I could not find this in the rule documents I have.", "citations": [],
                "mode": "gemini" if enabled() else "mock", "model": config.GEMINI_MODEL}
    if enabled():
        numbered = "\n\n".join(f"[{i + 1}] source={c['source']} section={c['section']}\n{c['text']}"
                               for i, c in enumerate(context_chunks))
        system = ("You are 'Ask GeMMy', an assistant for Indian government procurement officers. Answer ONLY from "
                  "the numbered context. If the context does not contain the answer, say exactly that you could not "
                  "find it in the provided rules. Keep answers under 120 words. Cite every source you used.")
        schema = {"type": "OBJECT", "properties": {
            "answer": {"type": "STRING"},
            "citations": {"type": "ARRAY", "items": {"type": "OBJECT", "properties": {
                "source": {"type": "STRING"}, "section": {"type": "STRING"}}, "required": ["source", "section"]}}},
            "required": ["answer", "citations"]}
        try:
            parsed, _, model = _generate_json([{"text": f"Context:\n{numbered}\n\nQuestion: {question}"}], schema, system)
            allowed = {(c["source"], c["section"]) for c in context_chunks}
            cites = [c for c in parsed.get("citations", []) if (c.get("source"), c.get("section")) in allowed]
            return {"answer": parsed.get("answer", "").strip(), "citations": cites, "mode": "gemini",
                    "model": model}
        except GeminiError as e:
            log.warning("Gemini answer failed, using mock: %s", e)
    top = context_chunks[0]
    sentences = re.split(r"(?<=[.!?])\s+", top["text"].strip())
    return {"answer": " ".join(sentences[:3]), "citations": [{"source": top["source"], "section": top["section"]}],
            "mode": "mock", "model": "mock-retrieval-v1"}
