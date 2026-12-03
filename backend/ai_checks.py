"""Compare AI-extracted document fields with the declared bid data and the rule pack.

The AI only extracts and flags. Findings produced here go through the same rule
engine (compliance.summarise) as every other finding; the AI never sets a score.
Pure functions: no database or network access.
"""
from compliance import CURABLE, INFO, MAJOR

CONFIDENCE_THRESHOLD = 0.7

# Which extracted fields are meaningful for each document type.
RELEVANT = {
    "pan_card": ["pan", "company_name"],
    "gst_certificate": ["gstin", "company_name"],
    "balance_sheet": ["is_signed", "company_name"],
    "mii_declaration": ["local_content_pct", "is_signed", "signatory_name"],
    "integrity_pact": ["is_signed", "company_name"],
    "rdso_approval": ["company_name", "issuer"],
    "registration": ["company_name", "issuer"],
}
LABELS = {
    "pan": "PAN", "gstin": "GSTIN", "company_name": "company name", "signatory_name": "signatory",
    "is_signed": "signature", "local_content_pct": "local content %", "issue_date": "issue date", "issuer": "issuer",
}


def _norm(v) -> str:
    return " ".join(str(v or "").upper().split())


def compare(doc: dict, extraction: dict, app: dict, must_sign: bool) -> list[dict]:
    """doc: {id, name, doc_type, declared_signed}. app: decrypted application. Returns finding dicts."""
    fields = extraction.get("fields", {})
    relevant = RELEVANT.get(doc["doc_type"], ["company_name"])
    findings = []

    def ev(field, declared):
        f = fields.get(field, {})
        return {"document": doc["name"], "document_id": doc["id"], "doc_type": doc["doc_type"], "field": field,
                "extracted": f.get("value"), "declared": declared, "confidence": f.get("confidence"),
                "ai_mode": extraction.get("mode"), "ai_model": extraction.get("model")}

    def confident(field):
        f = fields.get(field, {})
        return f.get("value") is not None and (f.get("confidence") or 0) >= CONFIDENCE_THRESHOLD

    def add(ftype, severity, title, field, declared):
        findings.append({"source": "ai", "type": ftype, "severity": severity, "title": title,
                         "evidence": ev(field, declared), "confidence": fields.get(field, {}).get("confidence"),
                         "document_id": doc["id"]})

    if "pan" in relevant and confident("pan") and _norm(fields["pan"]["value"]) != _norm(app.get("pan")):
        add("ai_pan_mismatch", MAJOR, f"{doc['name']}: PAN on the document does not match the declared PAN",
            "pan", app.get("pan"))
    if "gstin" in relevant and confident("gstin") and _norm(fields["gstin"]["value"]) != _norm(app.get("gstin")):
        add("ai_gstin_mismatch", MAJOR, f"{doc['name']}: GSTIN on the document does not match the declared GSTIN",
            "gstin", app.get("gstin"))
    if ("is_signed" in relevant and must_sign and doc.get("declared_signed") is not False
            and confident("is_signed") and fields["is_signed"]["value"] is False):
        add("ai_unsigned", CURABLE, f"{doc['name']}: AI found no signature (curable defect)",
            "is_signed", doc.get("declared_signed"))
    declared_lc = app.get("declared_local_content_pct")
    if "local_content_pct" in relevant and confident("local_content_pct") and declared_lc is not None:
        try:
            if abs(float(fields["local_content_pct"]["value"]) - float(declared_lc)) > 0.5:
                add("ai_local_content_mismatch", MAJOR,
                    f"{doc['name']}: local content on the certificate "
                    f"({fields['local_content_pct']['value']}%) differs from the declared {declared_lc}%",
                    "local_content_pct", declared_lc)
        except (TypeError, ValueError):
            pass

    low = [f for f in relevant if (fields.get(f, {}).get("confidence") or 0) < CONFIDENCE_THRESHOLD]
    if low:
        findings.append({
            "source": "ai", "type": "ai_low_confidence", "severity": INFO,
            "title": f"{doc['name']}: AI could not read {', '.join(LABELS[f] for f in low)} with confidence; officer review needed",
            "evidence": {"document": doc["name"], "document_id": doc["id"], "doc_type": doc["doc_type"],
                         "fields": {f: fields.get(f) for f in low}, "ai_mode": extraction.get("mode"),
                         "ai_model": extraction.get("model")},
            "confidence": min((fields.get(f, {}).get("confidence") or 0) for f in low),
            "document_id": doc["id"],
        })
    return findings
