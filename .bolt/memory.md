# Project memory

## Product intent & audience

- **DocuMind-X**: AI-powered document audit platform for BFSI (banking/financial services) compliance workflows. Analyzes contracts/invoices, detects risks, and recommends redlines.
- End users: compliance officers at financial firms (e.g., demo tenant "Karnataka FinServe"). Primary demo audience; must be demo-ready.
- Core flows: landing page → sign in/register → dashboard → new audit (PDF upload, contract-vs-invoice mode) → audit report (risk score, findings, redlines, invoice reconciliation) → documents list, audit history, policy playbook.

## Brand personality & voice

- Professional, trustworthy, compliance-grade fintech tone in UI copy and summaries.
- Clear, actionable messaging for audit findings (severity, evidence, recommended redline).

## Visual design & UX direction

- Built with **Vite + React** (frontend), FastAPI backend.
- **Public landing page** is the app's first screen (default route): dark professional hero, "BFSI + AI Track" badge, capability sections (multi-modal vision ingestion, LangGraph workflow, compliance policy engine, invoice leakage reconciliation), 3-step "how it works" walkthrough, bottom CTA.
- Header of landing page has **Sign In / Register buttons top-right** (collapse into a mobile menu); repeated in hero and CTA. Tapping either opens the auth screen with the matching tab pre-selected; auth screen has a "Back to website" link.
- Auth screen: login/registration with prefilled demo credentials hint (`compliance@karnatakafinserve.in` / `BankAudit@2026`).
- Dashboard: stat cards (documents, findings, high-risk items, billing leakage), severity breakdown, recent documents, audit activity table.
- New Audit page: drag-and-drop PDF upload, workflow-mode selection, live workflow status indicator.
- Audit report: risk score, AI summary, visual detections (stamps/signatures/margin notes), findings with redlines, invoice reconciliation table, Print/PDF button.
- Audit history shows LangGraph trace chips; per-document report page exists.
- UX principle: no dead buttons — every control wired to real APIs.
- Graceful error states: e.g., uploads without a Gemini key show a clear "API key not set" message.

## Decisions, constraints & rationale

- **Backend preserved as-is**: FastAPI + LangGraph (3 workflow nodes) + Gemini + SQLite; frontend was built against existing APIs.
- **Auth flow restructured** (user request): landing page shown first; sign-in/register reachable only via its buttons, with starting tab passed to the auth screen. User wants a marketing front page before the app.
- **SQLite migrations are non-destructive**: backup created before schema changes; original backup kept (`documind.db.backup-20261206-122601`); schema creation runs at backend startup, backing up only when a table is missing (avoid backup file pileup).
- Added tables: documents, audit findings, compliance policies, invoice reconciliations. Seeded 4 BFSI policies (RBI data localization, liability cap, auto-renewal, MSA rate card).
- Every completed audit persists: document, findings (severity, page, evidence, redline), invoice leakage reconciliation, audit log entry.
- Protected endpoints: dashboard stats, documents list, document detail, policies, per-document report.
- Gemini client initialized lazily so backend starts before API key is set.
- Fixed token/user-id type mismatch: token stores user id as string, DB as integer — ownership checks normalize the comparison.
- Resolved a dynamic-import warning in App.jsx for a clean build.
- **Pre-demo requirement**: real Gemini API key must be set in `.env` (matching `.env.example`); backend must run (`uvicorn main:app --port 8001`).
- Demo account exists in seeded data.

## Open questions & assumptions

- Assumed the existing backend's API contracts and user data were correct as found; frontend was built to match them.
- Real Gemini analysis untested without the user's API key — end-to-end AI results pending key setup.
- Demo tenant data (Karnataka FinServe) assumed sufficient; no user feedback yet on landing-page design/branding beyond what was built.