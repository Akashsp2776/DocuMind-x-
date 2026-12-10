# Project memory

## Product intent & audience

- **DocuMind-X**: AI-powered document audit platform for BFSI (banking/financial services) compliance workflows. Analyzes contracts/invoices, detects risks, and recommends redlines.
- End users: compliance officers at financial firms (e.g., demo tenant "Karnataka FinServe"). Primary demo audience; must be demo-ready.
- Core flows: login → dashboard → new audit (PDF upload, contract-vs-invoice mode) → audit report (risk score, findings, redlines, invoice reconciliation) → documents list, audit history, policy playbook.

## Brand personality & voice

- Professional, trustworthy, compliance-grade fintech tone in UI copy and summaries.
- Clear, actionable messaging for audit findings (severity, evidence, recommended redline).

## Visual design & UX direction

- Built with **Vite + React** (frontend), FastAPI backend.
- Login/registration screen with prefilled demo credentials hint (`compliance@karnatakafinserve.in` / `BankAudit@2026`).
- Dashboard: stat cards (documents, findings, high-risk items, billing leakage), severity breakdown, recent documents, audit activity table.
- New Audit page: drag-and-drop PDF upload, workflow-mode selection, live workflow status indicator.
- Audit report: risk score, AI summary, visual detections (stamps/signatures/margin notes), findings with redlines, invoice reconciliation table, Print/PDF button.
- Audit history shows LangGraph trace chips; per-document report page exists.
- UX principle: no dead buttons — every control wired to real APIs.
- Graceful error states: e.g., uploads without a Gemini key show a clear "API key not set" message.

## Decisions, constraints & rationale

- **Backend preserved as-is**: FastAPI + LangGraph (3 workflow nodes) + Gemini + SQLite; frontend was missing and was built against existing APIs.
- **SQLite migrations are non-destructive**: backup created before schema changes; original backup kept (`documind.db.backup-20261206-122601`); schema creation runs automatically at backend startup, backing up only when a table is missing (avoid backup file pileup).
- Added tables: documents, audit findings, compliance policies, invoice reconciliations. Seeded 4 BFSI policies (RBI data localization, liability cap, auto-renewal, MSA rate card).
- Every completed audit persists: document, findings (severity, page, evidence, redline), invoice leakage reconciliation, audit log entry.
- Protected endpoints added: dashboard stats, documents list, document detail, policies, per-document report.
- Gemini client initialized lazily so backend starts before API key is set.
- Fixed token/user-id type mismatch: token stores user id as string, DB as integer — ownership checks normalize the comparison.
- Resolved a dynamic-import warning in App.jsx for a clean build.
- **Pre-demo requirement**: real Gemini API key must be set in `.env` (matching `.env.example`).
- Demo account exists in seeded data.

## Open questions & assumptions

- Assumed the existing backend's API contracts and user data were correct as found; frontend was built to match them.
- Real Gemini analysis untested without the user's API key — end-to-end AI results pending key setup.
- Demo tenant data (Karnataka FinServe) assumed sufficient for the demo; no feedback received yet on UI design preferences or branding beyond what was built.