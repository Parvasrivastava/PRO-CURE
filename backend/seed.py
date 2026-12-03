"""Demo data for judges: agencies, officers, one cross-portal cartel and honest bidders with typical defects."""
import glob
import hashlib
import os
import secrets

import config
import portals
import samples
import service
import vault
from auth import AUDITOR, OFFICER, SUPER_ADMIN, hash_api_key, hash_password, portal_keys_from_env
from db import dumps, now_iso

# Demo-only credentials. One fixed TOTP secret so the 3-minute demo works with a single authenticator entry.
DEMO_TOTP_SECRET = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"
ADMIN_EMAIL, ADMIN_PASSWORD = "admin@procure.demo", "SuperAdmin@123"
OFFICER_EMAIL, OFFICER_PASSWORD = "officer@cpcl.demo", "Officer@123"
AUDITOR_EMAIL, AUDITOR_PASSWORD = "auditor@cpcl.demo", "Auditor@123"
RAIL_EMAIL, RAIL_PASSWORD = "officer@nr.demo", "Officer@123"

AGENCIES = [
    # key, name, type, portal codes
    ("admin", "PRO-cure Administration", "Ministry", []),
    ("cpcl", "CPCL / MoPNG", "PSU", ["CPCL", "CPPP", "GEM"]),
    ("nr", "Northern Railway", "Railway zone", ["IREPS"]),
    ("hry", "Haryana PWD", "State dept", ["HRY"]),
    ("od", "Odisha Works Department", "State dept", ["ODISHA"]),
]
USERS = [
    ("Anita Menon", ADMIN_EMAIL, ADMIN_PASSWORD, SUPER_ADMIN, "admin"),
    ("Ramesh Srinivasan", OFFICER_EMAIL, OFFICER_PASSWORD, OFFICER, "cpcl"),
    ("Farah Khan", AUDITOR_EMAIL, AUDITOR_PASSWORD, AUDITOR, "cpcl"),
    ("Vikas Sharma", RAIL_EMAIL, RAIL_PASSWORD, OFFICER, "nr"),
]

TENDERS = [
    # portal, bid id / tender no, title, category, min_local_content, value, closing, agency
    ("GEM", "GEM/2026/B/7401122", "Supply of 200 desktop computers", "IT Hardware", 50, 1.2e7, "2026-12-20", "cpcl"),
    ("IREPS", "NR-SIG-26-08841", "Railway signalling cables, 40 km", "Electrical", 60, 2.4e7, "2026-12-22", "nr"),
    ("CPPP", "2026_MoPNG_331701_1", "Fire safety equipment for depots", "Safety", 50, 8.5e6, "2026-12-27", "cpcl"),
    ("CPCL", "CPCL/PUR/2026/0912", "Gate valves for crude pipeline", "Mechanical", 60, 1.6e7, "2027-01-05", "cpcl"),
    ("GEM", "GEM/2026/B/7408870", "Office furniture for regional office", "Furniture", 50, 3.2e6, "2027-01-08", "cpcl"),
    ("HRY", "2026_HRY_115001_1", "CCTV surveillance for district offices", "Security", 50, 5.6e6, "2027-01-12", "hry"),
    ("ODISHA", "2026_OD_208815_1", "Solar street lights for rural roads", "Electrical", 50, 4.1e6, "2027-01-15", "od"),
]


def _docs(portal: str, value: float, company: str, unsigned: str | None = None, forged: bool = False) -> list[dict]:
    pack = portals.rule_pack(portal)
    wanted = list(pack["required_documents"]) + list(pack.get("conditional_documents", []))
    docs = []
    for d in wanted:
        name = d["name"]
        docs.append({
            "name": name,
            "sha256": hashlib.sha256(f"{company}:{name}".encode()).hexdigest(),
            "digilocker_uri": f"in.gov.digilocker/{company[:6].upper().replace(' ', '')}/{name.split()[0].upper()}",
            "signed": name != unsigned,
        })
    if forged:
        docs.append({"name": "Experience Certificate",
                     "sha256": hashlib.sha256(b"forged-experience-certificate").hexdigest(), "signed": True})
    return docs


# Cartel: three firms, one shared director, one IP + device, consecutive EMDs, L1 in turns.
CARTEL = [
    {"company_name": "Shreeji Infra Supplies Pvt Ltd", "pan": "AAKCS4417M", "state": "27",
     "directors": ["Rakesh Verma", "Anil Gupta"], "signatory_name": "Anil Gupta"},
    {"company_name": "Vardhaman Trade Links Pvt Ltd", "pan": "AAHCV2286Q", "state": "27",
     "directors": ["Rakesh Verma", "Meena Joshi"], "signatory_name": "Meena Joshi"},
    {"company_name": "Om Sai Enterprises Pvt Ltd", "pan": "AAFCO9031L", "state": "24",
     "directors": ["Rakesh Verma", "Vikram Rao"], "signatory_name": "Vikram Rao"},
]
CARTEL_IP, CARTEL_DEVICE = "103.21.58.77", "fp-7f3a9c21e0"
# tender index -> (EMD base number, prices for firms 0/1/2). Winner rotates: 0, 1, 2.
CARTEL_BIDS = {
    0: (104521, [11_350_000, 11_820_000, 11_990_000]),
    1: (204811, [23_480_000, 22_900_000, 23_650_000]),
    2: (305140, [8_310_000, 8_270_000, 8_040_000]),
}

HONEST = [
    # tender idx, company, pan, state, extra fields
    (0, "Bharat Precision Systems", "AABCB7712H", "29",
     {"udyam_no": "UDYAM-KA-03-0012345", "declared_local_content_pct": 72, "quoted_price": 12_400_000,
      "directors": ["Kiran Rao", "Deepa Iyer"], "signatory_name": "Kiran Rao"}),
    (1, "NeoGrid Technologies Pvt Ltd", "AAGCN5521D", "07",
     {"is_startup": True, "declared_local_content_pct": 68, "quoted_price": 24_100_000,
      "directors": ["Arjun Mehta", "Sana Qureshi"], "signatory_name": "Arjun Mehta"}),
    (2, "Kaveri Engineering Works", "AAJFK3309R", "33",
     {"declared_local_content_pct": 64, "quoted_price": 8_620_000, "directors": ["S. Raghavan", "Lakshmi Nair"],
      "signatory_name": "S. Raghavan", "_unsigned": "Audited Balance Sheet"}),
    (3, "Orient Flow Controls Ltd", "AAECO6620P", "19",
     {"declared_local_content_pct": 42, "quoted_price": 15_200_000, "directors": ["Subhash Ghosh", "Rina Paul"],
      "signatory_name": "Subhash Ghosh",
      "_upload": [("MII Declaration", "orient_mii_declaration_35pct.pdf")]}),
    (3, "Metro Valve Solutions", "AAPFM8842C", "27",
     {"declared_local_content_pct": 66, "quoted_price": 14_900_000, "directors": ["Harish Patil"],
      "signatory_name": "Harish Patil", "_forged": True}),
    (4, "Apex Global Traders", "XXXXX0000X", "27",
     {"declared_local_content_pct": 55, "quoted_price": 3_050_000, "directors": ["Nitin Shah"],
      "signatory_name": "Nitin Shah"}),
    (5, "Suraksha Vision Systems", "AAKCS1904R", "06",
     {"udyam_no": "UDYAM-HR-05-0098761", "declared_local_content_pct": 58, "quoted_price": 5_380_000,
      "directors": ["Gurpreet Singh", "Neha Malik"], "signatory_name": "Gurpreet Singh"}),
    (6, "Utkal Solar Works", "AAICU7781K", "21",
     {"udyam_no": "UDYAM-OD-11-0055210", "declared_local_content_pct": 74, "quoted_price": 3_900_000,
      "directors": ["Bijay Mohanty"], "signatory_name": "Bijay Mohanty"}),
]


def gstin_for(pan: str, state: str) -> str:
    return f"{state}{pan}1Z{(sum(map(ord, pan)) % 9) + 1}"


def reset_and_seed(conn, with_scan: bool = True) -> dict:
    for table in ("findings", "clusters", "documents", "applications", "tenders", "portals", "audit_logs",
                  "notifications", "support_tickets", "sessions", "users", "agencies"):
        conn.execute(f"DELETE FROM {table}")
    conn.execute("DELETE FROM sqlite_sequence")
    for path in glob.glob(os.path.join(vault.VAULT_DIR, "*.bin")):
        os.remove(path)

    agencies = {}
    for key, name, atype, codes in AGENCIES:
        cur = conn.execute("INSERT INTO agencies (name, type, portal_codes, created_at) VALUES (?,?,?,?)",
                           (name, atype, dumps(codes), now_iso()))
        agencies[key] = cur.lastrowid
    agency_names = {key: name for key, name, _, _ in AGENCIES}
    private = {ADMIN_EMAIL: config.SEED_ADMIN_PASSWORD}  # replaces the published one when configured

    for name, email, pw, role, agency in USERS:
        h, salt = hash_password(private.get(email) or pw)
        conn.execute(
            "INSERT INTO users (name, email, password_hash, salt, role, organization, created_at, agency_id,"
            " totp_secret_enc, totp_enabled) VALUES (?,?,?,?,?,?,?,?,?,1)",
            (name, email, h, salt, role, agency_names[agency], now_iso(), agencies[agency],
             vault.enc(DEMO_TOTP_SECRET)))

    env_keys = portal_keys_from_env()
    for entry in portals.registry():
        code = entry["code"]
        # Online, an unset portal key is random: the published demo keys must not accept bids.
        default = secrets.token_urlsafe(24) if config.PUBLIC_DEPLOY else f"{code.lower()}-demo-key"
        key = env_keys.get(code, default)
        conn.execute("INSERT INTO portals (code, name, operator, api_key_hash) VALUES (?,?,?,?)",
                     (code, entry["name"], entry["operator"], hash_api_key(key)))

    tender_ids = []
    for portal, no, title, cat, mlc, value, closing, agency in TENDERS:
        cur = conn.execute(
            "INSERT INTO tenders (portal_code, tender_no, title, category, min_local_content_pct, estimated_value,"
            " closing_date, agency_id) VALUES (?,?,?,?,?,?,?,?)",
            (portal, no, title, cat, mlc, value, closing, agencies[agency]))
        tender_ids.append(cur.lastrowid)

    actor = "seed"
    for t_idx, (emd_base, prices) in CARTEL_BIDS.items():
        portal, value = TENDERS[t_idx][0], TENDERS[t_idx][5]
        for i, firm in enumerate(CARTEL):
            service.create_application(conn, {
                "tender_id": tender_ids[t_idx], "portal_code": portal,
                "company_name": firm["company_name"], "pan": firm["pan"],
                "gstin": gstin_for(firm["pan"], firm["state"]),
                "declared_local_content_pct": 61 + i * 3, "signatory_name": firm["signatory_name"],
                "directors": firm["directors"], "bidder_ip": CARTEL_IP, "device_fingerprint": CARTEL_DEVICE,
                "emd_instrument_no": f"EMD/SBI/2026/{emd_base + i}", "quoted_price": prices[i],
                "submitted_documents": _docs(portal, value, firm["company_name"]),
            }, actor)

    uploads = []
    for n, (t_idx, company, pan, state, extra) in enumerate(HONEST):
        extra = dict(extra)
        unsigned, forged = extra.pop("_unsigned", None), extra.pop("_forged", False)
        files = extra.pop("_upload", [])
        portal, value = TENDERS[t_idx][0], TENDERS[t_idx][5]
        created = service.create_application(conn, {
            "tender_id": tender_ids[t_idx], "portal_code": portal,
            "company_name": company, "pan": pan, "gstin": gstin_for(pan, state),
            "bidder_ip": f"49.36.{20 + n * 17}.{100 + n * 9}", "device_fingerprint": f"fp-honest-{n:02d}",
            "emd_instrument_no": f"EMD/BOB/2026/{700000 + n * 5000}",
            "submitted_documents": _docs(portal, value, company, unsigned=unsigned, forged=forged), **extra,
        }, actor)
        uploads += [(created["id"], doc, sample) for doc, sample in files]

    for app_id, doc_name, sample in uploads:  # real encrypted files with AI extraction
        service.upload_document(conn, app_id, samples.ALL[sample](), sample, doc_name, True, actor, None)

    scan = service.run_collusion_scan(conn, actor) if with_scan else None
    for title, body in [
        ("Welcome to PRO-cure", "One compliance service for GeM, CPPP, IREPS, state and PSU portals."),
        ("Cross-portal scan complete", "Run the scan from the Hub page to see linked bidders across portals."),
        ("Officer review queue", "Failed checks, critical findings and low-confidence AI fields wait in Review."),
    ]:
        service.notify(conn, None, title, body)
    return {"users": len(USERS), "agencies": len(AGENCIES), "portals": len(portals.registry()),
            "tenders": len(tender_ids), "applications": len(CARTEL_BIDS) * len(CARTEL) + len(HONEST), "scan": scan,
            "demo_logins": "See README.md",
            "portal_keys": "Set PORTAL_KEYS or use '<code>-demo-key', e.g. gem-demo-key"
            if not os.environ.get("PORTAL_KEYS") else "from PORTAL_KEYS"}
