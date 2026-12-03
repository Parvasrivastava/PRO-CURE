# PRO-cure

One shared compliance and audit service for India's public procurement portals: GeM, CPPP (eProcure), IREPS, Haryana, Odisha and PSU buyers such as CPCL.

Only agency staff sign in. Bids arrive through officer upload or the portal ingest API. Each bid is checked against its portal's rule pack, documents are stored encrypted and read by AI, and the hub finds **cartels that operate across portals**. Every action is written to a hash-chained, tamper-evident audit log.

Prototype for **Smart India Hackathon 2026** (problem owner: CPCL / Ministry of Petroleum & Natural Gas). Every government integration (ITD, GSTN, MCA21, EPFO, DigiLocker, the debarment list) is **simulated** with deterministic rules.

## Setup (Windows, PowerShell)

Requirements: Python 3.13 and Node.js 20 or newer.

**Terminal 1: backend**
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python make_env.py        # once: creates backend\.env with random JWT_SECRET and VAULT_KEY
python -m uvicorn main:app --host 127.0.0.1 --port 8000 --reload
```
Then, optionally, paste your Gemini key after `GEMINI_API_KEY=` in `backend\.env` and restart.

On first start the database (`backend/gem_database.db`) is created and filled with demo data. A database from the earlier version of this project is rebuilt from the seed.

**Terminal 2: frontend**
```powershell
cd frontend
npm install
npm run dev -- --port 3000
```
Open http://localhost:3000. If the backend is not on port 8000, set `$env:BACKEND_URL = "http://localhost:8001"` before `npm run dev`.

## Environment variables
Read from real environment variables or from the git-ignored `backend/.env`. See `.env.example`.

| Variable | Required | Meaning |
|---|---|---|
| `JWT_SECRET` | yes | Signs sessions and document links (32+ characters) |
| `VAULT_KEY` | yes | 32 random bytes, base64. Encrypts documents and PII. **If you lose it, the encrypted data cannot be read.** |
| `GEMINI_API_KEY` | no | Without it the AI features run in deterministic mock mode and the UI shows **AI offline (mock)** |
| `GEMINI_MODEL` | no | Default `gemini-3.5-flash` |
| `GEMINI_FALLBACK_MODEL` | no | Default `gemini-3.5-flash-lite`, used when the main model is overloaded; `none` disables it |
| `GEMINI_BACKEND` | no | `aistudio` (default) or `vertex` |
| `VERTEX_PROJECT`, `VERTEX_LOCATION`, `VERTEX_ACCESS_TOKEN` | no | For Vertex AI with an access token; without a token, `vertex` uses `GEMINI_API_KEY` in express mode |
| `PORTAL_KEYS` | no | `CODE:key` pairs for the ingest API; default `<code>-demo-key` |
| `ENABLE_API_DOCS` | no | `1` turns on `/docs` (off by default) |

## Demo logins
Demo data only. All demo accounts share one authenticator key:

**`JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP`** (add it to any authenticator app as a time-based key)

Or print the current code:
```powershell
cd backend; .\.venv\Scripts\python.exe -c "import pyotp, seed; print(pyotp.TOTP(seed.DEMO_TOTP_SECRET).now())"
```

| Role | Email | Password | Agency |
|---|---|---|---|
| Procurement Officer | officer@cpcl.demo | Officer@123 | CPCL / MoPNG |
| Auditor (read-only) | auditor@cpcl.demo | Auditor@123 | CPCL / MoPNG |
| Procurement Officer | officer@nr.demo | Officer@123 | Northern Railway |
| Super Admin | admin@procure.demo | SuperAdmin@123 | PRO-cure Administration |

To reset the demo data, sign in as the Super Admin and call `POST /api/v1/seed`, or delete `backend/gem_database.db` and `backend/vault/` and restart.

## 3-minute demo script for judges
Sign in as **officer@cpcl.demo** before you start.

1. **Access (0:00).** Show the login page: no signup, no bidder accounts, a 6-digit code on every sign-in, lockout after 5 failures.
2. **Hub and collusion (0:25).** Open **Portal Hub**, then **Collusion**. Three firms that each looked clean on their own portal share one IP and device, consecutive SBI EMD numbers and a director, Rakesh Verma, and took turns winning L1.
3. **Bid router (0:55).** Open **Verify a Bid**, paste `CPCL/PUR/2026/0912` and detect. Point out the rule pack: required documents, 60% local content, Integrity Pact, cited sources.
4. **Live catch (1:15).** Choose the preset **Linked to cartel** and submit. The bid scores **100 / LOW** by itself. Go to the Hub and **Run cross-portal scan**: the cluster now spans GeM, IREPS, CPPP and CPCL, and the new bid is **HIGH** risk.
5. **AI + human review (1:45).** Open **Review**, pick *Orient Flow Controls* and **View PDF**. The certificate says 35% local content, the bid declared 42%. The AI only flags it; **Override** needs written remarks, recomputes the score and records your name. (To keep the finding, use **Accept**.)
6. **Defect vs fraud (2:15).** On the Dashboard open *Kaveri Engineering Works*: an unsigned balance sheet is **CURABLE** (score 95). Upload `samples/kaveri_balance_sheet_signed.pdf` as *Audited Balance Sheet*: the score becomes 100.
7. **Chat and audit (2:40).** Ask GeMMy "What is the MII minimum local content?" and show the citation. On any bid, the audit trail shows **Chain verified**. If you edit one row of `audit_logs` in SQLite, the badge turns red.

Other sample files in `samples/`: a PAN card with a wrong number (upload it on the **Clean MSE** bid to get a PAN mismatch). Regenerate them with `python samples.py`.

## Architecture

```
Portals (GeM, CPPP, IREPS, HRY, ODISHA, CPCL) --X-Portal-Key--> POST /hub/ingest --+
Officer UI (Next.js) --JWT + TOTP session--> bids/resolve, compliance/verify ------+
                                                                                    v
        portals/ rule pack --> compliance.py: 8 statutory checks + portal checks --> score, risk
        PDF --> vault.py (AES-256-GCM) --> gemini_client.py (extract) --> ai_checks.py (flags only)
                                                                                    v
              SQLite: agencies, applications (PII encrypted), findings, audit_logs (hash chain)
                                                                                    ^
                          collusion.py: graph over ALL portals --> clusters
```

| Backend file | Purpose |
|---|---|
| `main.py` | Routes, sessions, role and agency enforcement |
| `auth.py` | Passwords, TOTP, JWT, lockout settings, signed links |
| `vault.py` | File and field encryption, keyed search hashes |
| `portals/` | `registry.json` (bid ID patterns) and `rules/<CODE>.json` (rule packs) |
| `compliance.py` | Rule engine and scoring (pure functions) |
| `gemini_client.py` | The only module that calls Gemini; retries, fallback, cache, mock |
| `ai_checks.py` | Compares AI-read fields with declared data |
| `service.py` | Database operations, agency scoping, review queue |
| `collusion.py` | Cross-portal cartel detection |
| `assistant.py`, `knowledge/` | Ask GeMMy: TF-IDF retrieval, grounded answers, offline fallback |
| `audit.py` | Hash-chained audit log |
| `seed.py`, `samples.py` | Demo data and sample PDFs |

### Security model
- **Roles:** Super Admin manages agencies and accounts and cannot read bids. Procurement Officers evaluate. Auditors are read-only and see the audit log.
- **Agency isolation** is enforced on every query. The collusion scan runs across all agencies; members of a cluster at other agencies appear only as "restricted".
- **Sessions:** TOTP on every sign-in, 15-minute idle tokens with refresh, server-side logout, 15-minute lockout after 5 failures. Anonymous requests get 401 on everything except `/` and `/auth/login`; portal ingest needs its API key and a signed document link is itself a short-lived credential (2 minutes).
- **At rest:** documents are AES-256-GCM with a per-file key wrapped by `VAULT_KEY`; PAN, GSTIN, directors, signatory, finding evidence, AI output and cluster details are encrypted in SQLite. Plaintext files are never written to disk. Company names and bid prices are not encrypted.
- **AI privacy:** with a Gemini key, uploaded PDFs are sent to Google for extraction. The chatbot receives rule text and your agency's scores and findings, never files, PANs, GSTINs or director names. Results are cached by file hash.

### Scoring
- Every bid starts at 100: **CURABLE** −5, **MAJOR** −15, **CRITICAL** −50. **INFO** (low AI confidence) deducts nothing and only sends the bid to review.
- Risk: **HIGH** if there is any CRITICAL finding or the score is below 50, **MEDIUM** for 50–74, **LOW** from 75.
- The AI never sets a score. Overridden findings stop counting; **Reject** also rejects the supporting document and asks for clarification.

## Main API (prefix `/api/v1`)
- **Auth:** `auth/login`, `auth/first-login`, `auth/refresh`, `auth/logout`, `auth/me`
- **Admin:** `admin/agencies`, `admin/users`
- **Bids:** `bids/resolve`, `portals/{code}/rules`, `tenders`, `compliance/verify`, `compliance/applications[/{id}]`, `…/verdict`, `…/audit`, `…/documents`
- **Documents:** `documents/{id}`, `documents/{id}/link`, `documents/{id}/extract`
- **Review:** `review`, `findings/{id}/review`
- **Hub:** `hub/stats`, `hub/ingest`, `hub/collusion/scan`, `hub/collusion/clusters`
- **Other:** `audit`, `ai/status`, `assistant/chat`, `notifications`, `support/tickets`, `seed`

## Known limits (prototype)
- Statutory checks are simulated. Production would call ITD, GSTN, MCA21, EPFO and DigiLocker.
- Bid ID patterns and rule packs are configurable examples, not official specifications.
- The offline mock reader only reads simple text PDFs; scanned documents need Gemini.
- Authenticator setup shows a key and `otpauth://` link, not a QR image.
- Keys live in a `.env` file; production would use a key management service.
