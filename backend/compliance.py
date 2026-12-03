"""Per-bid compliance engine: 8 statutory checks + severity model.

All government integrations are MOCKED with deterministic rules so the
prototype behaves the same on every run. Pure functions: no database access.
"""
import hashlib
import re

CURABLE, MAJOR, CRITICAL = "CURABLE", "MAJOR", "CRITICAL"
INFO = "INFO"  # review flag only (e.g. low AI confidence): no deduction
DEDUCTION = {INFO: 0, CURABLE: 5, MAJOR: 15, CRITICAL: 50}

# --- Mock registries -------------------------------------------------------
DEBARRED_PANS = {"XXXXX0000X": "Debarred by GeM / CVC for 2 years (mock order GEM/DEB/2025/114)"}
KNOWN_FORGED_SHA256 = {
    # sha256 of the bytes b"forged-experience-certificate" (used by the demo seed)
    hashlib.sha256(b"forged-experience-certificate").hexdigest(): "Experience certificate not found in issuer dispatch register",
}
DEFAULT_PACK = {
    "name": "Default", "min_local_content_pct": 50, "extra_checks": [],
    "required_documents": [
        {"name": "PAN Card", "doc_type": "pan_card", "must_sign": False},
        {"name": "GST Certificate", "doc_type": "gst_certificate", "must_sign": False},
        {"name": "Audited Balance Sheet", "doc_type": "balance_sheet", "must_sign": True},
        {"name": "MII Declaration", "doc_type": "mii_declaration", "must_sign": True},
    ],
}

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
    ("portal_rules", "Portal rule pack", "Portal rule pack"),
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


def evaluate(app: dict, tender: dict, pack: dict | None = None) -> dict:
    """Run all checks against the portal's rule pack.

    Returns {checks, findings, score, risk, recommendation, status}.
    """
    pack = pack or DEFAULT_PACK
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
    # The rule pack sets the floor; a tender may set a stricter minimum.
    minimum = max(float(pack.get("min_local_content_pct", 50)),
                  float((tender or {}).get("min_local_content_pct") or 0))
    minimum = int(minimum) if minimum.is_integer() else minimum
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
        notes["local_content"] = f"Class-I local supplier ({float(declared):g}% ≥ {minimum}%), signatory verified"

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
    required = pack["required_documents"]
    must_sign = {r["name"] for r in required + pack.get("conditional_documents", []) if r.get("must_sign")}
    active = [d for d in docs if not d.get("rejected")]
    names = {d.get("name") for d in active}
    for req in required:
        if req["name"] not in names:
            rejected = any(d.get("name") == req["name"] and d.get("rejected") for d in docs)
            findings["documents"].append(_finding(
                "documents", "document_rejected" if rejected else "document_missing", CURABLE,
                f"{req['name']} was rejected by the officer: resubmission needed" if rejected
                else f"Required document missing: {req['name']}",
                {"document": req["name"], "rule_pack": pack.get("code")}))
    for d in active:
        if d.get("sha256") in KNOWN_FORGED_SHA256:
            findings["documents"].append(_finding(
                "documents", "document_forged", CRITICAL, f"Forged document: {d.get('name')}",
                {"document": d.get("name"), "sha256": d.get("sha256"), "reason": KNOWN_FORGED_SHA256[d["sha256"]]}))
        elif d.get("signed") is False and d.get("name") in must_sign:
            findings["documents"].append(_finding(
                "documents", "document_unsigned", CURABLE,
                f"{d.get('name')} is not signed (curable defect, not fraud)", {"document": d.get("name")}))
    if not findings["documents"]:
        notes["documents"] = f"{len(active)} documents present, hashes and signatures verified"

    # 9. Portal-specific extra checks from the rule pack
    exempt_flags = {"mse": bool(udyam and UDYAM_RE.match(udyam)), "startup": bool(app.get("is_startup"))}
    for rule in pack.get("extra_checks", []):
        if rule["type"] == "emd_required":
            exempt = [e for e in rule.get("exempt", []) if exempt_flags.get(e)]
            if not (app.get("emd_instrument_no") or "").strip() and not exempt:
                findings["portal_rules"].append(_finding(
                    "portal_rules", "emd_missing", rule.get("severity", MAJOR), rule["title"],
                    {"rule_pack": pack.get("code"), "source": rule.get("source")}))
        elif rule["type"] == "integrity_pact":
            value = float((tender or {}).get("estimated_value") or 0)
            if value >= rule["threshold_inr"] and "Integrity Pact" not in names:
                findings["portal_rules"].append(_finding(
                    "portal_rules", "integrity_pact_missing", rule.get("severity", CURABLE),
                    f"{rule['title']} (tender value ₹{value:,.0f})",
                    {"rule_pack": pack.get("code"), "threshold_inr": rule["threshold_inr"], "source": rule.get("source")}))
    if not findings["portal_rules"]:
        notes["portal_rules"] = (f"{pack.get('name')} rule pack satisfied "
                                 f"({len(pack.get('extra_checks', []))} portal-specific checks)")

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
    """Score, risk and recommendation from findings (compliance + AI + collusion).

    Findings an officer has overridden no longer count. The AI never scores directly:
    it only adds findings, and this rule engine turns findings into the score.
    """
    findings = [f for f in findings
                if f.get("review_status", "open") != "overridden" and f["severity"] != INFO]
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
