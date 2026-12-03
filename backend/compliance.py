"""Per-bid compliance engine: 8 statutory checks + severity model.

All government integrations are MOCKED with deterministic rules so the
prototype behaves the same on every run. Pure functions: no database access.
"""
import hashlib
import re

CURABLE, MAJOR, CRITICAL = "CURABLE", "MAJOR", "CRITICAL"
DEDUCTION = {CURABLE: 5, MAJOR: 15, CRITICAL: 50}

# --- Mock registries -------------------------------------------------------
DEBARRED_PANS = {"XXXXX0000X": "Debarred by GeM / CVC for 2 years (mock order GEM/DEB/2025/114)"}
KNOWN_FORGED_SHA256 = {
    # sha256 of the bytes b"forged-experience-certificate" (used by the demo seed)
    hashlib.sha256(b"forged-experience-certificate").hexdigest(): "Experience certificate not found in issuer dispatch register",
}
REQUIRED_DOCUMENTS = ["PAN Card", "GST Certificate", "Audited Balance Sheet", "MII Declaration"]

PAN_RE = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")
GSTIN_RE = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
UDYAM_RE = re.compile(r"^UDYAM-[A-Z]{2}-\d{2}-\d{7}$")

CHECKS = [
    ("debarment", "Debarment / blacklist", "GeM Central / CVC"),
    ("pan", "PAN validity", "Income Tax Department"),
    ("gstin", "GSTIN validity", "GSTN"),
    ("udyam", "Udyam MSME registration", "Ministry of MSME (Udyam)"),
    ("local_content", "Make in India local content", "DPIIT / MCA21"),
    ("startup", "Startup India recognition", "DPIIT"),
    ("epfo_esic", "EPFO / ESIC compliance", "EPFO / ESIC"),
    ("documents", "Documents & signatures", "DigiLocker"),
]


def _norm(name: str) -> str:
    return " ".join((name or "").lower().split())


def epfo_non_compliant(pan: str) -> bool:
    """Deterministic mock: about 1 in 10 PANs are flagged as having missed ECR filings."""
    if not pan:
        return False
    return int(hashlib.sha256(pan.encode()).hexdigest(), 16) % 10 == 0


def _finding(check_key, ftype, severity, title, evidence=None) -> dict:
    return {
        "source": "compliance",
        "check": check_key,
        "type": ftype,
        "severity": severity,
        "title": title,
        "evidence": evidence or {},
    }


def evaluate(app: dict, tender: dict) -> dict:
    """Run all checks. Returns {checks, findings, score, risk, recommendation, status}."""
    pan = (app.get("pan") or "").strip().upper()
    gstin = (app.get("gstin") or "").strip().upper()
    udyam = (app.get("udyam_no") or "").strip().upper()
    directors = app.get("directors") or []
    docs = app.get("submitted_documents") or []
    findings: dict[str, list] = {k: [] for k, _, _ in CHECKS}
    notes: dict[str, str] = {}

    # 1. Debarment
    if pan in DEBARRED_PANS:
        findings["debarment"].append(_finding("debarment", "debarred", CRITICAL, "Bidder is on the debarment list",
                                              {"pan": pan, "order": DEBARRED_PANS[pan]}))
    else:
        notes["debarment"] = "Not on the GeM / CVC debarment list"

    # 2. PAN
    if not PAN_RE.match(pan):
        findings["pan"].append(_finding("pan", "pan_invalid", MAJOR, "PAN is missing or has an invalid format", {"pan": pan}))
    else:
        notes["pan"] = "PAN format valid and active (mock ITD)"

    # 3. GSTIN
    if not GSTIN_RE.match(gstin):
        findings["gstin"].append(_finding("gstin", "gstin_invalid", MAJOR, "GSTIN is missing or has an invalid format", {"gstin": gstin}))
    elif pan and gstin[2:12] != pan:
        findings["gstin"].append(_finding("gstin", "gstin_pan_mismatch", MAJOR, "GSTIN does not belong to the declared PAN",
                                          {"gstin": gstin, "pan": pan}))
    else:
        notes["gstin"] = "GSTIN active and linked to PAN (mock GSTN)"

    # 4. Udyam (optional)
    if udyam and not UDYAM_RE.match(udyam):
        findings["udyam"].append(_finding("udyam", "udyam_invalid", CURABLE, "Udyam number has an invalid format",
                                          {"udyam_no": udyam}))
    else:
        notes["udyam"] = "Udyam registration verified" if udyam else "Not an MSE (optional)"

    # 5. Make in India local content + signatory vs MCA21 directors
    declared = app.get("declared_local_content_pct")
    minimum = tender.get("min_local_content_pct", 50) if tender else 50
    if declared is None or float(declared) < float(minimum):
        findings["local_content"].append(_finding(
            "local_content", "mii_shortfall", MAJOR,
            f"Declared local content {declared}% is below the tender minimum {minimum}%",
            {"declared_pct": declared, "minimum_pct": minimum}))
    signatory = _norm(app.get("signatory_name"))
    if signatory and signatory not in {_norm(d) for d in directors}:
        findings["local_content"].append(_finding(
            "local_content", "signatory_not_director", MAJOR,
            "MII declaration signatory is not a director on MCA21 records",
            {"signatory": app.get("signatory_name"), "directors": directors}))
    if not findings["local_content"]:
        notes["local_content"] = f"Class-I local supplier ({declared}% ≥ {minimum}%), signatory verified"

    # 6. Startup India (informational)
    notes["startup"] = ("DPIIT-recognised startup: eligible for prior-experience and turnover relaxation"
                        if app.get("is_startup") else "Not a startup (informational)")

    # 7. EPFO / ESIC
    if epfo_non_compliant(pan):
        findings["epfo_esic"].append(_finding("epfo_esic", "epfo_default", MAJOR,
                                              "EPFO ECR filings missing for the last 3 months (mock)", {"pan": pan}))
    else:
        notes["epfo_esic"] = "ECR and ESIC contributions up to date (mock)"

    # 8. Documents
    names = {d.get("name") for d in docs}
    for req in REQUIRED_DOCUMENTS:
        if req not in names:
            findings["documents"].append(_finding("documents", "document_missing", CURABLE,
                                                  f"Required document missing: {req}", {"document": req}))
    for d in docs:
        if d.get("sha256") in KNOWN_FORGED_SHA256:
            findings["documents"].append(_finding(
                "documents", "document_forged", CRITICAL, f"Forged document: {d.get('name')}",
                {"document": d.get("name"), "sha256": d.get("sha256"), "reason": KNOWN_FORGED_SHA256[d["sha256"]]}))
        elif d.get("signed") is False:
            findings["documents"].append(_finding(
                "documents", "document_unsigned", CURABLE,
                f"{d.get('name')} is not signed (curable defect, not fraud)", {"document": d.get("name")}))
    if not findings["documents"]:
        notes["documents"] = f"{len(docs)} documents present, hashes and signatures verified"

    # Assemble checks
    checks, all_findings = [], []
    for key, name, authority in CHECKS:
        fs = findings[key]
        all_findings.extend(fs)
        if fs:
            worst = max(fs, key=lambda f: DEDUCTION[f["severity"]])
            status = "warn" if worst["severity"] == CURABLE else "fail"
            checks.append({
                "key": key, "name": name, "authority": authority, "status": status,
                "severity": worst["severity"], "deduction": sum(DEDUCTION[f["severity"]] for f in fs),
                "message": "; ".join(f["title"] for f in fs),
            })
        else:
            checks.append({"key": key, "name": name, "authority": authority, "status": "pass",
                           "severity": None, "deduction": 0, "message": notes.get(key, "OK")})

    return summarise(checks, all_findings)


def summarise(checks: list, findings: list) -> dict:
    """Score, risk and recommendation from findings (also used after collusion findings are added)."""
    score = max(0, 100 - sum(DEDUCTION[f["severity"]] for f in findings))
    severities = {f["severity"] for f in findings}
    risk = risk_for(score, CRITICAL in severities)
    if CRITICAL in severities:
        recommendation, status = "Recommend disqualification", "Pending"
    elif severities == {CURABLE}:
        recommendation, status = "Request clarification", "Clarification Requested"
    elif MAJOR in severities:
        recommendation, status = "Officer review required", "Pending"
    else:
        recommendation, status = "Fit to qualify", "Pending"
    return {"checks": checks, "findings": findings, "score": score, "risk": risk,
            "recommendation": recommendation, "status": status}


def risk_for(score: int, has_critical: bool) -> str:
    if has_critical or score < 50:
        return "HIGH"
    if score < 75:
        return "MEDIUM"
    return "LOW"
