# PRO-cure

One shared compliance and audit service for India's public procurement portals: GeM, CPPP (eProcure), IREPS, state portals and PSU buyers.

Each bid goes through 8 statutory checks. The hub keeps curable defects separate from fraud, and it finds **cartels that operate across portals**, which no single portal can see on its own. Every evaluation is written to a hash-chained, tamper-evident audit log.

Prototype for **Smart India Hackathon 2026** (problem owner: CPCL / Ministry of Petroleum & Natural Gas). Every government integration (ITD, GSTN, MCA21, EPFO, DigiLocker, the debarment list) is **simulated** with deterministic rules.

## Setup (Windows, PowerShell)

Requirements: Python 3.13 and Node.js 20 or newer.

**Terminal 1: backend**
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
$env:JWT_SECRET = "change-me-to-a-long-random-string"   # optional in dev
python -m uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```
On first start the database (`backend/gem_database.db`) is created and filled with demo data. API docs are at http://localhost:8000/docs.

**Terminal 2: frontend**
```powershell
cd frontend
npm install
npm run dev -- --port 3000
```
Open http://localhost:3000.

**Demo logins**
| Role | Email | Password |
|---|---|---|
| Procurement Officer | officer@cpcl.demo | Officer@123 |
| Bidder | bidder@demo.in | Bidder@123 |

**Portal API keys:** use `<code>-demo-key` (for example `gem-demo-key`), or set your own with `PORTAL_KEYS` (see `.env.example`).

To reset the demo data, log in as the officer and call `POST /api/v1/seed`. You can also delete `backend/gem_database.db` and restart the backend.

## 3-minute demo script for judges

1. **Home (0:00).** "Every portal checks bids on its own, mostly by hand. We are one shared service they all plug into." Point out the portal cards and the 8 checks.
2. **Hub (0:30).** Log in as the officer and open **Portal Hub**. The seed data already includes one scan: 1 cluster spanning GeM, IREPS and CPPP.
3. **Collusion (1:00).** Open **Collusion**. Three firms each looked clean on their own portal. Seen together, they share:
   - one IP address and one device,
   - consecutive SBI EMD numbers,
   - a common director, Rakesh Verma.
   They also took turns winning L1, one tender each (the dashed ring on the graph). Click a node to open that bid.
4. **Defect vs fraud (1:45).** Open **Dashboard** and click *Kaveri Engineering Works*. Its balance sheet is unsigned, so the result is **CURABLE**: "Request clarification", not disqualification. Upload any signed PDF as *Audited Balance Sheet*. The score jumps to 100 and the audit trail records the change.
5. **Live catch (2:15).** Open **Verify a Bid** and choose the preset **"Linked to cartel"**, then submit. The new bid scores **100 / LOW** by itself. Go back to the Hub and **Run cross-portal scan**. The cluster grows to 4 portals, and the new bid becomes **HIGH** risk.
6. **Audit (2:45).** On any bid, the audit trail shows "Chain verified". Print the audit certificate. If you edit one row of `audit_logs` in SQLite, the badge turns red.

## Architecture

```
Portals (GeM, CPPP, IREPS, HRY, CPCL) --X-Portal-Key--> POST /hub/ingest --+
Officer / bidder UI (Next.js) --JWT--> POST /compliance/verify -------------+
                                                                            v
                         compliance.py: 8 checks, CURABLE / MAJOR / CRITICAL, score, risk
                                                                            v
                    SQLite: applications, findings, clusters, audit_logs (hash chain)
                                                                            ^
                         collusion.py: graph over ALL portals -> clusters (POST /hub/collusion/scan)
```

| Backend file | Purpose |
|---|---|
| `main.py` | FastAPI routes, role-based access, uploads, portal ingest |
| `compliance.py` | 8 checks and the severity model (pure functions) |
| `collusion.py` | Cross-portal cartel detection (pure functions) |
| `service.py` | Database operations used by the routes |
| `audit.py` | Hash-chained audit log and chain verification |
| `auth.py` | Salted PBKDF2 passwords (standard library), JWT |
| `seed.py` | Demo data, including the cartel scenario |
| `assistant.py` | Rule-based "Ask GeMMy" assistant that answers from live data |

### Scoring
- Every bid starts at 100. Each finding deducts points:
  - **CURABLE** −5, for example an unsigned document or a missing document;
  - **MAJOR** −15, for example a Make in India shortfall, a GSTIN–PAN mismatch, or an EPFO default;
  - **CRITICAL** −50, for example debarment, a forged document, or collusion.
- Risk: **HIGH** if there is any CRITICAL finding or the score is below 50. **MEDIUM** for scores 50–74. **LOW** for 75 and above. The UI colours use exactly the same bands.
- Only CRITICAL findings recommend disqualification. A bid whose findings are all CURABLE gets "Request clarification".

### Collusion signals
These are detected between *different* companies (different PANs), across all portals:
- **Shared IP / device:** the same IP address or device fingerprint.
- **Consecutive EMDs:** EMD instrument numbers with the same prefix whose numbers differ by 5 or less.
- **Common director:** at least one director name in common.
- **Identical quote:** the same price on the same tender.
- **Bid rotation:** inside a linked group, 2 or more different members win L1 across 3 or more tenders.

## Main API (prefix `/api/v1`)
- **Auth:** `auth/signup`, `auth/login`, `auth/me` (GET, PUT)
- **Portals and tenders:** `portals`, `tenders`
- **Compliance:**
  - `compliance/verify`
  - `compliance/applications`, with filters `?portal=&risk=&status=&q=`
  - `compliance/applications/{id}`
  - `…/{id}/verdict` (officer only)
  - `…/{id}/audit`
  - `…/{id}/documents` (PDF upload)
- **Hub:** `hub/stats`, `hub/ingest`, `hub/collusion/scan` (officer only), `hub/collusion/clusters`
- **Other:** `notifications`, `support/tickets`, `assistant/chat`, `seed` (officer only)

## Known limits (prototype)
- Statutory checks are simulated. Production would call ITD, GSTN, MCA21, EPFO and DigiLocker through API Setu or a KYB vendor.
- Uploaded PDFs are hashed and stored. There is no OCR yet.
- The assistant uses rules, not an LLM.
