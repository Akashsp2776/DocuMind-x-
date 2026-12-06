# DocuMind-X

**Multi-Modal Intelligent Document & Legacy Contract Auditor**
Visionet Talent Quest Techthon 2026 — BFSI + AI track

DocuMind-X ingests contract and invoice PDFs, retrieves the applicable compliance policies
from SQLite, runs a Gemini + LangGraph audit workflow, persists explainable findings and
risk scores, reconciles invoice line items against contract pricing with exact `Decimal`
arithmetic, and produces a downloadable PDF audit report.

---

## 1. Architecture

| Layer | Technology |
| --- | --- |
| Frontend | React 19 + Vite + Tailwind CSS (dark navy enterprise UI) |
| Backend | Python + FastAPI (REST) |
| Database | SQLite (auto-created, auto-migrated on startup) |
| AI | Google Gemini (`google-genai`) inside a LangGraph workflow |
| PDF parsing | PyMuPDF (`fitz`) — text extraction, page images for scanned pages |
| Reports | ReportLab PDF generation |
| Auth | JWT (HS256) + bcrypt-style PBKDF2 password hashing, role-based access |

Audit pipeline (LangGraph nodes, mirrored 1:1 by `ai_engine.py` when LangGraph is absent):

```
ingest_vision_node  -> extract text / render pages / pull financial lines
retrieve_policy_node-> keyword-scored retrieval from compliance_policies
verify_and_score_node-> Gemini structured JSON findings -> validated, scored, persisted
```

If `GEMINI_API_KEY` is not configured the API does **not** crash and does **not** fabricate AI
output: the response carries `engine: "rules_fallback"` and a visible warning in the UI, and the
deterministic rules engine produces clearly labelled findings.

---

## 2. Quick start (Windows laptop)

### 2.1 Backend (FastAPI + SQLite + Gemini)

```bat
cd DocuMind-x-
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt

REM optional but required for real Gemini analysis
set GEMINI_API_KEY=your_key_here
set JWT_SECRET_KEY=change-me-to-a-long-random-string

REM optional: create demo accounts + sample PDFs (idempotent, never overwrites data)
python seed_demo.py

python -m uvicorn main:app --reload --port 8001
```

`main.py` also works directly (`python main.py`) and serves the built React app from `./dist`
together with the API, so a single process can host the whole product on port 8001.

The SQLite database is created automatically at `documind.db` (or `DATABASE_PATH`), existing
files are backed up to `backups/` before any migration, and schema upgrades are additive only.

### 2.2 Frontend (React + Vite dev server)

```bat
cd DocuMind-x-
npm install
npm run dev
```

Open http://localhost:5173. Vite proxies `/api` to `http://127.0.0.1:8001`
(override with `VITE_API_BASE_URL` or the `VITE_PROXY_TARGET` variable in `vite.config.js`).

### 2.3 Production-style single process

```bat
npm run build
python -m uvicorn main:app --host 0.0.0.0 --port 8001
```

Open http://localhost:8001 — FastAPI serves `dist/` plus the REST API.

---

## 3. Demo accounts

Created by `python seed_demo.py` (idempotent). Password for all three: `DocuMind@2026`
(override with `DEMO_PASSWORD`; rotate before any real deployment).

| Role | Email | Name |
| --- | --- | --- |
| Admin | `admin@documind-x.demo` | Priya Nair |
| Auditor | `auditor@documind-x.demo` | Arjun Rao |
| Viewer | `viewer@documind-x.demo` | Meera Shah |

Public registration always creates an **Auditor** — it can never mint an Admin.

Role permissions:

* **Admin** — users, compliance policies, all audits/documents, system activity.
* **Auditor** — upload documents, run audits, run reconciliation, download reports.
* **Viewer** — read-only: view documents, findings and reports; cannot upload, edit policies or delete.

---

## 4. Demo sequence for judges

1. Open the app and sign in as `auditor@documind-x.demo` / `DocuMind@2026`.
2. **Dashboard** — KPI cards, risk distribution, audit activity and recent findings come from SQLite.
3. **Documents → Upload** — drag the sample contract PDF from `samples/` (or any PDF).
4. **New Audit** — pick the document, click *Run AI audit*; the LangGraph trace shows
   ingestion → policy retrieval → Gemini verification.
5. **Audit report view** — findings with severity, risk score, policy reference, page number,
   evidence snippet, recommendation and suggested corrective clause.
6. **Audit history** — persisted audits, searchable and filterable; open any audit without re-running AI.
7. **Download PDF report** — branded ReportLab report generated from the stored audit.
8. **Reconciliation** — run it on the sample invoice to see contract vs invoiced amounts,
   `Decimal` differences and "Potential unauthorized charge" flags.
9. **Policies** — admin-only CRUD; `RBI-DL-001`, `LC-002`, `AR-003`, `RC-004` are preserved and
   clearly labelled sample policies, not legal advice.

---

## 5. REST API

| Area | Endpoints |
| --- | --- |
| Auth | `POST /api/auth/register`, `POST /api/auth/login`, `GET /api/auth/me`, `GET /api/auth/users`, `PATCH /api/auth/users/{id}` |
| Documents | `POST /api/documents/upload`, `GET /api/documents`, `GET /api/documents/{id}`, `GET /api/documents/{id}/file`, `DELETE /api/documents/{id}` |
| Audits | `POST /api/audits/run/{document_id}`, `GET /api/audits`, `GET /api/audits/{id}`, `GET /api/audits/{id}/findings` |
| Policies | `GET /api/policies`, `POST /api/policies`, `PUT /api/policies/{id}`, `DELETE /api/policies/{id}` |
| Reconciliation | `POST /api/reconciliation/run/{document_id}`, `GET /api/reconciliation/{document_id}` |
| Reports | `GET /api/reports/{audit_id}/download` |
| Dashboard | `GET /api/dashboard/stats` |
| System | `GET /api/health`, `GET /api/health/database` |

Every route except `/api/health*` and `/api/auth/login|register` requires
`Authorization: Bearer <jwt>`; ownership and role checks are enforced server-side.

---

## 6. Configuration

Copy `.env.example` to `.env` (never commit `.env`).

| Variable | Purpose |
| --- | --- |
| `GEMINI_API_KEY` | Enables real Gemini analysis. Without it the UI shows the labelled rules fallback. |
| `GEMINI_MODEL` | Default `gemini-2.5-flash`; fallbacks via `GEMINI_FALLBACK_MODELS`. |
| `JWT_SECRET_KEY` | Token signing secret. A development default is used when unset — set it in any shared deployment. |
| `JWT_EXPIRE_MINUTES` | Token lifetime (default 720). |
| `DATABASE_PATH` | SQLite file path (default `./documind.db`). |
| `UPLOAD_DIR` / `BACKUP_DIR` / `SAMPLE_DIR` | Controlled storage directories. |
| `MAX_UPLOAD_MB` | Upload size limit (default 20 MB, PDF only). |
| `CORS_ORIGINS` | Comma-separated allowed origins. |
| `DEMO_MODE` / `DEMO_PASSWORD` | Seed script behaviour and demo password. |

---

## 7. Tests

```bat
python -m pytest tests -q      REM backend: auth, RBAC, upload, audit, recon, reports, dashboard
npm run build                  REM frontend production build
```

`tests/conftest.py` points every run at an isolated temporary SQLite database, so tests never
touch your local `documind.db`.

---

## 8. Troubleshooting

* **"Gemini is not configured"** — set `GEMINI_API_KEY` and restart; audits still work with the
  labelled rules engine meanwhile.
* **401 on every call** — token expired (`JWT_EXPIRE_MINUTES`) or `JWT_SECRET_KEY` changed; sign in again.
* **Port already in use** — use `--port 8002` and set `VITE_PROXY_TARGET=http://127.0.0.1:8002`.
* **Database errors** — delete nothing: check `GET /api/health/database`; the app backs up and
  re-initialises missing tables automatically on startup.
* **Scanned PDF with no text** — PyMuPDF renders pages as images for the multimodal Gemini call;
  if the key is absent the finding is marked *requires manual verification* rather than invented.
