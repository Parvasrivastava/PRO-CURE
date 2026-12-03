"""Demo data for judges: one cross-portal cartel + honest bidders with typical defects."""
import hashlib
import os

import service
from auth import hash_api_key, hash_password, portal_keys_from_env
from db import now_iso

OFFICER_EMAIL, OFFICER_PASSWORD = "officer@cpcl.demo", "Officer@123"
BIDDER_EMAIL, BIDDER_PASSWORD = "bidder@demo.in", "Bidder@123"

PORTALS = [
    ("GEM", "Government e-Marketplace", "GeM SPV, Ministry of Commerce"),
    ("CPPP", "Central Public Procurement Portal (eProcure)", "NIC, Ministry of Finance"),
    ("IREPS", "Indian Railways e-Procurement System", "CRIS, Ministry of Railways"),
    ("HRY", "Haryana e-Procurement", "Government of Haryana"),
    ("CPCL", "CPCL Supplier Portal", "Chennai Petroleum Corporation Ltd"),
]

TENDERS = [
    # portal, tender_no, title, category, min_local_content, value, closing
    ("GEM", "GEM/2026/B/7401122", "Supply of 200 desktop computers", "IT Hardware", 50, 1.2e7, "2026-12-20"),
    ("IREPS", "IREPS/NR/2026/08841", "Railway signalling cables, 40 km", "Electrical", 60, 2.4e7, "2026-12-22"),
    ("CPPP", "CPPP/MoPNG/2026/3317", "Fire safety equipment for depots", "Safety", 50, 8.5e6, "2026-12-27"),
    ("CPCL", "CPCL/PUR/2026/0912", "Gate valves for crude pipeline", "Mechanical", 60, 1.6e7, "2027-01-05"),
    ("GEM", "GEM/2026/B/7408870", "Office furniture for regional office", "Furniture", 50, 3.2e6, "2027-01-08"),
    ("HRY", "HRY/PWD/2026/1150", "CCTV surveillance for district offices", "Security", 50, 5.6e6, "2027-01-12"),
]

ALL_DOCS = ["PAN Card", "GST Certificate", "Audited Balance Sheet", "MII Declaration"]


def _docs(company: str, unsigned: str | None = None, forged: bool = False) -> list[dict]:
    docs = []
    for name in ALL_DOCS:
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
      "signatory_name": "Subhash Ghosh"}),
    (3, "Metro Valve Solutions", "AAPFM8842C", "27",
     {"declared_local_content_pct": 66, "quoted_price": 14_900_000, "directors": ["Harish Patil"],
      "signatory_name": "Harish Patil", "_forged": True}),
    (4, "Apex Global Traders", "XXXXX0000X", "27",
     {"declared_local_content_pct": 55, "quoted_price": 3_050_000, "directors": ["Nitin Shah"],
      "signatory_name": "Nitin Shah"}),
    (5, "Suraksha Vision Systems", "AAKCS1904R", "06",
     {"udyam_no": "UDYAM-HR-05-0098761", "declared_local_content_pct": 58, "quoted_price": 5_380_000,
      "directors": ["Gurpreet Singh", "Neha Malik"], "signatory_name": "Gurpreet Singh"}),
]


def gstin_for(pan: str, state: str) -> str:
    return f"{state}{pan}1Z{(sum(map(ord, pan)) % 9) + 1}"


def reset_and_seed(conn, with_scan: bool = True) -> dict:
    for table in ("findings", "clusters", "applications", "tenders", "portals", "audit_logs",
                  "notifications", "support_tickets", "users"):
        conn.execute(f"DELETE FROM {table}")
    conn.execute("DELETE FROM sqlite_sequence")

    users = {}
    for name, email, pw, role, org in [
        ("Ramesh Srinivasan", OFFICER_EMAIL, OFFICER_PASSWORD, "Procurement Officer", "CPCL Procurement"),
        ("Demo Bidder", BIDDER_EMAIL, BIDDER_PASSWORD, "Bidder", "Bharat Precision Systems"),
    ]:
        h, salt = hash_password(pw)
        cur = conn.execute(
            "INSERT INTO users (name, email, password_hash, salt, role, organization, created_at) VALUES (?,?,?,?,?,?,?)",
            (name, email, h, salt, role, org, now_iso()))
        users[role] = cur.lastrowid

    env_keys = portal_keys_from_env()
    for code, name, operator in PORTALS:
        key = env_keys.get(code, f"{code.lower()}-demo-key")
        conn.execute("INSERT INTO portals (code, name, operator, api_key_hash) VALUES (?,?,?,?)",
                     (code, name, operator, hash_api_key(key)))

    tender_ids = []
    for portal, no, title, cat, mlc, value, closing in TENDERS:
        cur = conn.execute(
            "INSERT INTO tenders (portal_code, tender_no, title, category, min_local_content_pct, estimated_value,"
            " closing_date) VALUES (?,?,?,?,?,?,?)", (portal, no, title, cat, mlc, value, closing))
        tender_ids.append(cur.lastrowid)

    actor = "seed"
    for t_idx, (emd_base, prices) in CARTEL_BIDS.items():
        portal = TENDERS[t_idx][0]
        for i, firm in enumerate(CARTEL):
            service.create_application(conn, {
                "tender_id": tender_ids[t_idx], "portal_code": portal,
                "company_name": firm["company_name"], "pan": firm["pan"],
                "gstin": gstin_for(firm["pan"], firm["state"]),
                "declared_local_content_pct": 61 + i * 3, "signatory_name": firm["signatory_name"],
                "directors": firm["directors"], "bidder_ip": CARTEL_IP, "device_fingerprint": CARTEL_DEVICE,
                "emd_instrument_no": f"EMD/SBI/2026/{emd_base + i}", "quoted_price": prices[i],
                "submitted_documents": _docs(firm["company_name"]),
            }, actor)

    for n, (t_idx, company, pan, state, extra) in enumerate(HONEST):
        extra = dict(extra)
        unsigned, forged = extra.pop("_unsigned", None), extra.pop("_forged", False)
        service.create_application(conn, {
            "tender_id": tender_ids[t_idx], "portal_code": TENDERS[t_idx][0],
            "company_name": company, "pan": pan, "gstin": gstin_for(pan, state),
            "bidder_ip": f"49.36.{20 + n * 17}.{100 + n * 9}", "device_fingerprint": f"fp-honest-{n:02d}",
            "emd_instrument_no": f"EMD/BOB/2026/{700000 + n * 5000}",
            "submitted_documents": _docs(company, unsigned=unsigned, forged=forged), **extra,
        }, actor, bidder_user_id=users["Bidder"] if n == 0 else None)

    scan = service.run_collusion_scan(conn, actor) if with_scan else None
    for title, body in [
        ("Welcome to PRO-cure", "One compliance service for GeM, CPPP, IREPS, state and PSU portals."),
        ("Cross-portal scan complete", "Run the scan from the Hub page to see linked bidders across portals."),
        ("New tender ingested", "CPCL/PUR/2026/0912: Gate valves for crude pipeline."),
    ]:
        service.notify(conn, None, title, body)
    return {"users": len(users), "portals": len(PORTALS), "tenders": len(tender_ids),
            "applications": len(CARTEL_BIDS) * len(CARTEL) + len(HONEST), "scan": scan,
            "demo_logins": {"officer": [OFFICER_EMAIL, OFFICER_PASSWORD], "bidder": [BIDDER_EMAIL, BIDDER_PASSWORD]},
            "portal_keys": "Set PORTAL_KEYS or use '<code>-demo-key', e.g. gem-demo-key"
            if not os.environ.get("PORTAL_KEYS") else "from PORTAL_KEYS"}
