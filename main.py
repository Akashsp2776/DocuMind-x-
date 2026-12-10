import os
import io
import json
import re
import sqlite3
import uuid
import traceback
from datetime import datetime, timezone
from typing import List, Tuple, Optional, TypedDict, Dict
from pydantic import BaseModel

from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Header, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
import fitz
from google import genai
from google.genai import types
from langgraph.graph import StateGraph, END

from auth import (
    init_db,
    register_user,
    authenticate_user,
    create_access_token,
    decode_token,
    insert_audit_log,
    get_audit_logs,
    get_conn,
)
import db_schema

# ---------- Env / API key bootstrap ----------
def _load_env_file(path: str) -> dict:
    env = {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                if "=" in line:
                    k, v = line.split("=", 1)
                    env[k.strip()] = v.strip().strip('"').strip("'")
    except FileNotFoundError:
        pass
    return env

_env_overrides = _load_env_file(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))
for _k, _v in _env_overrides.items():
    os.environ.setdefault(_k, _v)

init_db()
db_schema.init()

app = FastAPI(title="DocuMind-X - Enterprise BFSI Multi-Modal Document & Legacy Contract Auditor")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

SAMPLES_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "samples")
os.makedirs(SAMPLES_DIR, exist_ok=True)
app.mount("/samples", StaticFiles(directory=SAMPLES_DIR), name="samples")

api_key = os.getenv("GEMINI_API_KEY")
_client = None
MODEL = "gemini-3.5-flash-lite"
FALLBACK_MODELS = ["gemini-2.5-flash", "gemini-2.0-flash"]

if not api_key:
    print("WARNING: GEMINI_API_KEY is not set in backend environment or backend/.env. /analyze will return 500.")


def get_genai_client():
    global _client
    if _client is None:
        _client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
    return _client

SAMPLE_BFSI_PLAYBOOK = {
    "policies": [
        {
            "id": "RBI-DL-001",
            "title": "RBI Data Localization Mandate",
            "rule": "All customer PII and financial data must reside strictly on servers located in India. Offshore storage, replication, or mirroring (for example Singapore or Frankfurt) is HIGH RISK.",
            "risk_level": "HIGH",
        },
        {
            "id": "LC-002",
            "title": "Liability Cap",
            "rule": "Vendor liability cannot be capped below 100% of annual contract value. Any liability cap lower than 100% of annual contract value is HIGH RISK.",
            "risk_level": "HIGH",
        },
        {
            "id": "AR-003",
            "title": "Auto-Renewal Notice",
            "rule": "Contracts must require at least 60 days prior written notice for auto-renewal. Notice periods shorter than 60 days are MEDIUM RISK.",
            "risk_level": "MEDIUM",
        },
        {
            "id": "RC-004",
            "title": "Approved MSA Rate Card",
            "rates": [
                {"role": "Senior Cloud Architect", "rate_inr": 4500, "unit": "/hr", "max_hours_per_month": 40},
                {"role": "Security Compliance Audit", "rate_inr": 85000, "unit": "flat fee"},
                {"role": "API Integration Setup", "rate_inr": 120000, "unit": "one-time fee"},
            ],
        },
    ]
}

SYSTEM_INSTRUCTION = """You are DocuMind-X, an enterprise BFSI multi-modal document auditor.
You receive scanned or digital PDF pages as images with page numbers. Read all visible text, tables, stamps, signatures, and handwritten margin notes.
Cross-check the document against the embedded BFSI compliance playbook and approved rate card.
Output ONLY strict JSON with these exact keys:
- document_summary: string
- visual_detections: array of strings listing detected stamps, signatures, and handwritten notes with exact page numbers
- findings: array of objects {page: int, clause_or_item: string, risk_level: "HIGH"|"MEDIUM"|"LOW", issue: string, suggested_redline: string}
- leakage_amount_inr: number (total overbilled/duplicate rupees for invoice mode; 0 for contract mode)
No markdown fences, no extra text, valid JSON only."""

CONTRACT_RULES = """MODE: CONTRACT RISK AUDIT.
Audit clauses against:
1. RBI Data Localization Mandate - customer PII and financial data must reside strictly on servers in India; offshore storage/mirroring (e.g., Singapore, Frankfurt) is HIGH RISK.
2. Liability Cap - vendor liability cannot be capped below 100% of annual contract value; lower caps are HIGH RISK.
3. Auto-Renewal Notice - must require at least 60 days prior written notice; shorter periods are MEDIUM RISK.
4. Approved MSA Rate Card - Senior Cloud Architect ₹4,500/hr (max 40 hrs/month); Security Compliance Audit ₹85,000 flat fee; API Integration Setup ₹1,20,000 one-time fee."""

INVOICE_RULES = """MODE: INVOICE RECONCILIATION.
Reconcile every billed line item against the Approved MSA Rate Card:
- Senior Cloud Architect: ₹4,500/hr (max 40 hrs/month)
- Security Compliance Audit: ₹85,000 flat fee
- API Integration Setup: ₹1,20,000 one-time fee
Detect overbilling, wrong rates, excess hours, and duplicate charges.
leakage_amount_inr = total overbilled/duplicate rupees detected."""

PLAYBOOK_TEXT = json.dumps(SAMPLE_BFSI_PLAYBOOK, indent=2)

POLICY_KEYWORDS = {
    "RBI-DL-001": ["singapore", "frankfurt", "offshore", "mirror", "data localisation", "data localization"],
    "LC-002": ["liability", "cap", "capped", "₹50,000", "50,000"],
    "AR-003": ["auto-renew", "auto renew", "15 days", "notice"],
    "RC-004": ["senior cloud architect", "security compliance audit", "api integration", "rate card"],
}


class AnalyzeState(TypedDict, total=False):
    file_bytes: bytes
    mode: str
    file_name: str
    user_name: str
    employee_id: str
    bank_name: str
    user_role: str
    pages: List[Tuple[int, bytes]]
    text_layout: List[str]
    visual_elements: List[str]
    matched_policies: List[dict]
    gemini_response: dict
    final_result: dict
    langgraph_trace: List[str]
    error: Optional[str]


def coerce_finding(item: dict) -> dict:
    return {
        "page": int(item.get("page", 0) or 0),
        "clause_or_item": str(item.get("clause_or_item", "") or ""),
        "risk_level": str(item.get("risk_level", "LOW") or "LOW"),
        "issue": str(item.get("issue", "") or ""),
        "suggested_redline": str(item.get("suggested_redline", "") or ""),
    }


def ingest_vision_node(state: AnalyzeState) -> AnalyzeState:
    trace = list(state.get("langgraph_trace", []))
    trace.append("ingest_vision_node: started PDF ingestion at 150 DPI")
    content = state["file_bytes"]
    doc = fitz.open(stream=content, filetype="pdf")
    pages: List[Tuple[int, bytes]] = []
    text_layout: List[str] = []
    for index, page in enumerate(doc):
        pixmap = page.get_pixmap(matrix=fitz.Matrix(150 / 72, 150 / 72))
        pages.append((index + 1, pixmap.tobytes("png")))
        text_layout.append(f"[PAGE {index + 1}]\n{page.get_text()}")
    doc.close()

    visual_elements: List[str] = []
    full_text = "\n".join(text_layout)
    for kw in ["STAMP", "VERIFIED", "LEGACY", "SIGNATURE", "SIGNED", "HANDWRITTEN", "MARGIN", "FLAGGED"]:
        if re.search(kw, full_text, re.IGNORECASE):
            for i, t in enumerate(text_layout):
                if re.search(kw, t, re.IGNORECASE):
                    visual_elements.append(f"Page {i + 1}: detected '{kw}' indicator (stamp/signature/handwritten note)")
                    break

    trace.append(f"ingest_vision_node: ingested {len(pages)} pages, {len(visual_elements)} visual elements")
    return {
        **state,
        "pages": pages,
        "text_layout": text_layout,
        "visual_elements": visual_elements,
        "langgraph_trace": trace,
    }


def retrieve_policy_node(state: AnalyzeState) -> AnalyzeState:
    trace = list(state.get("langgraph_trace", []))
    trace.append("retrieve_policy_node: matching clauses against SAMPLE_BFSI_PLAYBOOK")
    mode = state["mode"]
    text_layout = state.get("text_layout", [])
    full_text = "\n".join(text_layout)
    matched: List[dict] = []

    for pol in SAMPLE_BFSI_PLAYBOOK["policies"]:
        pid = pol["id"]
        title = pol["title"]
        rule = pol.get("rule", pol.get("rates_summary", ""))
        risk = pol.get("risk_level", "LOW")
        hit = False
        matched_page: Optional[int] = None
        for kw in POLICY_KEYWORDS.get(pid, []):
            if kw.lower() in full_text.lower():
                hit = True
                for i, t in enumerate(text_layout):
                    if kw.lower() in t.lower():
                        matched_page = i + 1
                        break
                break
        if hit:
            matched.append({
                "policy_id": pid,
                "title": title,
                "rule": rule,
                "risk_level": risk,
                "matched_page": matched_page,
            })

    if mode == "invoice":
        matched.append({
            "policy_id": "RC-004",
            "title": "Approved MSA Rate Card",
            "rule": SAMPLE_BFSI_PLAYBOOK["policies"][3].get("rule", ""),
            "risk_level": "LOW",
            "matched_page": None,
        })

    trace.append(f"retrieve_policy_node: matched {len(matched)} policies")
    return {
        **state,
        "matched_policies": matched,
        "langgraph_trace": trace,
    }


def verify_and_score_node(state: AnalyzeState) -> AnalyzeState:
    trace = list(state.get("langgraph_trace", []))
    trace.append("verify_and_score_node: Gemini 3.5 Flash-Lite verification pass (temp=0.1)")
    mode = state["mode"]
    pages = state.get("pages", [])
    visual_elements = state.get("visual_elements", [])
    matched_policies = state.get("matched_policies", [])

    rules = CONTRACT_RULES if mode == "contract" else INVOICE_RULES
    prompt = (
        SYSTEM_INSTRUCTION
        + "\n\nPLAYBOOK:\n"
        + PLAYBOOK_TEXT
        + "\n\nMATCHED POLICIES:\n"
        + json.dumps(matched_policies, indent=2)
        + "\n\n"
        + rules
        + ("\n\nVISUAL ELEMENTS DETECTED:\n" + "\n".join(visual_elements) if visual_elements else "")
        + "\n\nReturn strict JSON only."
    )

    user_content = types.Content(role="user", parts=[types.Part.from_text(text=prompt)])
    for page_number, png_bytes in pages:
        user_content.parts.append(types.Part.from_bytes(data=png_bytes, mime_type="image/png"))
        user_content.parts.append(types.Part.from_text(text=f"[PAGE {page_number} of {len(pages)}]\n"))

    response = None
    last_error = None
    for _model in [MODEL] + FALLBACK_MODELS:
        try:
            response = get_genai_client().models.generate_content(
                model=_model,
                contents=[user_content],
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    temperature=0.1,
                ),
            )
            break
        except Exception as exc:
            last_error = exc
            traceback.print_exc()
            continue
    if response is None:
        raise last_error if last_error else RuntimeError("Gemini generate_content failed for all models")

    raw_text = response.text or "{}"
    cleaned = raw_text.strip()
    if cleaned.startswith("```json"):
        cleaned = cleaned.removeprefix("```json")
    if cleaned.endswith("```"):
        cleaned = cleaned.removesuffix("```")
    cleaned = cleaned.strip()

    try:
        result = json.loads(cleaned)
    except json.JSONDecodeError:
        # fallback: extract between first { and last }
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end != -1 and end > start:
            cleaned = cleaned[start : end + 1]
            try:
                result = json.loads(cleaned)
            except json.JSONDecodeError:
                result = {"document_summary": "", "visual_detections": visual_elements, "findings": [], "leakage_amount_inr": 0}
        else:
            result = {"document_summary": "", "visual_detections": visual_elements, "findings": [], "leakage_amount_inr": 0}

    findings = [coerce_finding(item) for item in result.get("findings", []) if isinstance(item, dict)]
    final_result = {
        "document_summary": str(result.get("document_summary", "") or ""),
        "visual_detections": [str(d) for d in result.get("visual_detections", [])] or visual_elements,
        "findings": findings,
        "leakage_amount_inr": float(result.get("leakage_amount_inr", 0) or 0),
    }

    trace.append("verify_and_score_node: verification complete")
    return {
        **state,
        "gemini_response": result,
        "final_result": final_result,
        "langgraph_trace": trace,
    }


def build_graph():
    builder = StateGraph(AnalyzeState)
    builder.add_node("ingest_vision_node", ingest_vision_node)
    builder.add_node("retrieve_policy_node", retrieve_policy_node)
    builder.add_node("verify_and_score_node", verify_and_score_node)
    builder.add_edge("ingest_vision_node", "retrieve_policy_node")
    builder.add_edge("retrieve_policy_node", "verify_and_score_node")
    builder.add_edge("verify_and_score_node", END)
    builder.set_entry_point("ingest_vision_node")
    return builder.compile()


GRAPH = build_graph()


# ---------------- Auth dependency ----------------
def get_current_user(authorization: Optional[str] = Header(None)) -> Optional[Dict]:
    if not authorization:
        return None
    parts = authorization.split()
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    return decode_token(parts[1])


def require_user(user: Optional[Dict] = Depends(get_current_user)) -> Dict:
    if not user:
        raise HTTPException(status_code=401, detail="Authentication required: Authorization: Bearer <token>")
    return user


# ---------------- Auth endpoints ----------------
class RegisterRequest(BaseModel):
    full_name: str
    employee_id: str
    email: str
    bank_name: str
    role: str
    password: str


class LoginRequest(BaseModel):
    identifier: str
    password: str


@app.post("/auth/register")
def auth_register(req: RegisterRequest):
    try:
        return register_user(
            full_name=req.full_name,
            employee_id=req.employee_id,
            email=req.email,
            bank_name=req.bank_name,
            role=req.role,
            password=req.password,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/auth/login")
def auth_login(req: LoginRequest):
    result = authenticate_user(req.identifier, req.password)
    if not result:
        raise HTTPException(status_code=401, detail="Invalid corporate email/employee ID or password")
    return result


@app.get("/auth/me")
def auth_me(user: Dict = Depends(require_user)):
    return {"user": user}


# ---------------- Analyze (protected) ----------------
@app.post("/analyze")
async def analyze(
    file: UploadFile = File(...),
    mode: str = Form("contract"),
    user_role: str = Form("Compliance Officer"),
    user_name: str = Form("Neha J M"),
    user: Dict = Depends(require_user),
):
    try:
        if not os.getenv("GEMINI_API_KEY"):
            raise HTTPException(
                status_code=500,
                detail="GEMINI_API_KEY not set in backend environment",
            )

        if mode not in ("contract", "invoice"):
            raise HTTPException(status_code=400, detail="mode must be 'contract' or 'invoice'")
        if not file.filename.lower().endswith(".pdf"):
            raise HTTPException(status_code=400, detail="only PDF files are supported")

        content = await file.read()
        try:
            fitz.open(stream=content, filetype="pdf").close()
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"invalid PDF: {exc}")

        officer_name = user.get("full_name") or user_name
        officer_role = user.get("role") or user_role
        employee_id = user.get("employee_id", "")
        bank_name = user.get("bank_name", "")

        initial_state: AnalyzeState = {
            "file_bytes": content,
            "mode": mode,
            "file_name": file.filename,
            "user_name": officer_name,
            "employee_id": employee_id,
            "bank_name": bank_name,
            "user_role": officer_role,
            "langgraph_trace": [],
        }

        final_state = GRAPH.invoke(initial_state)
        result = final_state.get("final_result", {})

        findings = result.get("findings", [])
        document_id = save_document_and_findings(
            user, file.filename, mode, len(content), result, final_state.get("langgraph_trace", []))

        return {
            "document_id": document_id,
            "document_summary": str(result.get("document_summary", "") or ""),
            "visual_detections": [str(d) for d in result.get("visual_detections", [])],
            "findings": findings,
            "leakage_amount_inr": float(result.get("leakage_amount_inr", 0) or 0),
        }
    except HTTPException:
        raise
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))


# ---------------- Audit logs (protected) ----------------
@app.get("/audit-logs")
def audit_logs(user: Dict = Depends(require_user)):
    return get_audit_logs()


@app.get("/health")
def health():
    return {"status": "ok"}


# ---------------- Persistence helpers ----------------
SEVERITY_WEIGHT = {"HIGH": 25, "MEDIUM": 12, "LOW": 5}


def _risk_score(findings: List[dict]) -> float:
    return min(100.0, sum(SEVERITY_WEIGHT.get(str(f.get("risk_level", "LOW")).upper(), 5) for f in findings))


def save_document_and_findings(user: Dict, filename: str, mode: str, file_size: int,
                               result: Dict, trace: List[str]) -> int:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    conn = get_conn()
    try:
        cur = conn.cursor()
        findings = result.get("findings", [])
        score = _risk_score(findings)
        doc_name = os.path.splitext(filename)[0]
        cur.execute(
            """
            INSERT INTO documents (user_id, document_name, original_filename, document_type, file_path,
                                   file_size, upload_status, processing_status, overall_risk_score,
                                   created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (user.get("sub"), doc_name, filename, mode, filename, file_size,
             "uploaded", "completed", score, now, now),
        )
        document_id = cur.lastrowid

        for f in findings:
            severity = str(f.get("risk_level", "LOW")).upper()
            cur.execute(
                """
                INSERT INTO audit_findings (document_id, policy_id, finding_title, finding_description,
                                            severity, risk_score, page_number, evidence_text,
                                            recommendation, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (document_id, None, f.get("clause_or_item", "Untitled finding")[:120],
                 f.get("issue", ""), severity,
                 SEVERITY_WEIGHT.get(severity, 5), f.get("page"),
                 f.get("clause_or_item", ""), f.get("suggested_redline", ""),
                 "open", now),
            )

        if mode == "invoice":
            leakage = float(result.get("leakage_amount_inr", 0) or 0)
            if leakage > 0:
                cur.execute(
                    """
                    INSERT INTO invoice_reconciliations (document_id, contract_reference, line_item,
                        contractual_amount, invoiced_amount, difference_amount, reconciliation_status,
                        notes, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (document_id, "MSA BFSI-2025-041", "Aggregate billing exceptions",
                     0.0, leakage, leakage, "mismatch",
                     f"Total leakage detected: INR {leakage:,.0f}", now),
                )

        cur.execute(
            "INSERT INTO audit_logs (id, timestamp, user_name, employee_id, bank_name, user_role, "
            "file_name, mode, findings_count, high_risk_count, leakage_inr, langgraph_trace, user_id, document_id) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (f"audit-{uuid.uuid4().hex[:8]}", now,
             user.get("full_name", ""), user.get("employee_id", ""), user.get("bank_name", ""),
             user.get("role", ""), filename, mode, len(findings),
             sum(1 for f in findings if str(f.get("risk_level", "")).upper() == "HIGH"),
             float(result.get("leakage_amount_inr", 0) or 0),
             json.dumps(trace), user.get("sub"), document_id),
        )
        conn.commit()
        return document_id
    finally:
        conn.close()


def get_document_bundle(document_id: int, user_id) -> Optional[Dict]:
    conn = get_conn()
    try:
        conn.row_factory = sqlite3.Row
        doc = conn.execute("SELECT * FROM documents WHERE id = ?", (document_id,)).fetchone()
        if not doc:
            return None
        owner = doc["user_id"]
        if owner is not None and user_id is not None and str(owner) != str(user_id):
            return None
        findings = [dict(r) for r in conn.execute(
            "SELECT * FROM audit_findings WHERE document_id = ? ORDER BY risk_score DESC, id", (document_id,))]
        recon = [dict(r) for r in conn.execute(
            "SELECT * FROM invoice_reconciliations WHERE document_id = ?", (document_id,))]
        return {"document": dict(doc), "findings": findings, "reconciliations": recon}
    finally:
        conn.close()


def get_dashboard_stats(user_id) -> Dict:
    conn = get_conn()
    try:
        conn.row_factory = sqlite3.Row
        total_docs = conn.execute(
            "SELECT COUNT(*) AS c FROM documents WHERE user_id IS NULL OR user_id = ?", (user_id,)).fetchone()["c"]
        total_findings = conn.execute(
            """SELECT COUNT(*) AS c FROM audit_findings f JOIN documents d ON f.document_id = d.id
               WHERE d.user_id IS NULL OR d.user_id = ?""", (user_id,)).fetchone()["c"]
        high_risk = conn.execute(
            """SELECT COUNT(*) AS c FROM audit_findings f JOIN documents d ON f.document_id = d.id
               WHERE (d.user_id IS NULL OR d.user_id = ?) AND UPPER(f.severity) = 'HIGH'""", (user_id,)).fetchone()["c"]
        leakage = conn.execute(
            """SELECT COALESCE(SUM(r.difference_amount), 0) AS s FROM invoice_reconciliations r
               JOIN documents d ON r.document_id = d.id WHERE d.user_id IS NULL OR d.user_id = ?""", (user_id,)).fetchone()["s"]
        by_severity = {"HIGH": 0, "MEDIUM": 0, "LOW": 0}
        for row in conn.execute(
                """SELECT UPPER(f.severity) AS sev, COUNT(*) AS c FROM audit_findings f
                   JOIN documents d ON f.document_id = d.id
                   WHERE d.user_id IS NULL OR d.user_id = ? GROUP BY sev""", (user_id,)):
            if row["sev"] in by_severity:
                by_severity[row["sev"]] = row["c"]
        recent_docs = [dict(r) for r in conn.execute(
            "SELECT id, document_name, original_filename, document_type, processing_status, "
            "overall_risk_score, created_at FROM documents WHERE user_id IS NULL OR user_id = ? "
            "ORDER BY id DESC LIMIT 10", (user_id,))]
        return {
            "total_documents": total_docs,
            "total_findings": total_findings,
            "high_risk_findings": high_risk,
            "total_leakage_inr": float(leakage),
            "findings_by_severity": by_severity,
            "recent_documents": recent_docs,
        }
    finally:
        conn.close()


# ---------------- Documents / dashboard / policies (protected) ----------------
@app.get("/documents")
def list_documents(user: Dict = Depends(require_user)):
    conn = get_conn()
    try:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT id, document_name, original_filename, document_type, upload_status, processing_status, "
            "overall_risk_score, file_size, created_at FROM documents "
            "WHERE user_id IS NULL OR user_id = ? ORDER BY id DESC", (user.get("sub"),)).fetchall()
        return {"documents": [dict(r) for r in rows]}
    finally:
        conn.close()


@app.get("/documents/{document_id}")
def document_detail(document_id: int, user: Dict = Depends(require_user)):
    bundle = get_document_bundle(document_id, user.get("sub"))
    if not bundle:
        raise HTTPException(status_code=404, detail="Document not found")
    return bundle


@app.get("/dashboard/stats")
def dashboard_stats(user: Dict = Depends(require_user)):
    return get_dashboard_stats(user.get("sub"))


@app.get("/policies")
def list_policies(user: Dict = Depends(require_user)):
    conn = get_conn()
    try:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT * FROM compliance_policies WHERE is_active = 1 ORDER BY risk_weight DESC").fetchall()
        return {"policies": [dict(r) for r in rows]}
    finally:
        conn.close()


@app.get("/documents/{document_id}/report")
def document_report(document_id: int, user: Dict = Depends(require_user)):
    bundle = get_document_bundle(document_id, user.get("sub"))
    if not bundle:
        raise HTTPException(status_code=404, detail="Document not found")
    return bundle

