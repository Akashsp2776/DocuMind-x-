"""Audit execution, audit history and invoice reconciliation endpoints."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

import fitz
from fastapi import APIRouter, Depends, HTTPException, Query

import config
from ai_engine import run_audit, score_findings
from auth import get_current_user, require_auditor
from db import execute, get_conn, log_audit, query_all, query_one, utc_now
from reconciliation import extract_contract_reference, reconcile, reconciliation_findings
from routes.common import (
    document_payload,
    require_document,
    require_document_manager,
    resolve_document_path,
)
from routes.document_routes import reconciliation_summary

router = APIRouter(prefix="/audits", tags=["audits"])
recon_router = APIRouter(prefix="/reconciliation", tags=["reconciliation"])

SEVERITIES = ("Critical", "High", "Medium", "Low")
SEVERITY_ORDER_SQL = (
    "CASE severity WHEN 'Critical' THEN 0 WHEN 'High' THEN 1 "
    "WHEN 'Medium' THEN 2 ELSE 3 END"
)


def _trace_text(trace: Optional[List[Any]]) -> str:
    """Flatten the LangGraph node trace into one log-friendly string."""
    parts: List[str] = []
    for step in trace or []:
        if isinstance(step, dict):
            label = step.get("node") or step.get("name") or step.get("step") or "node"
            detail = step.get("detail") or step.get("summary") or step.get("status") or ""
            parts.append(f"{label}:{detail}" if detail else str(label))
        else:
            parts.append(str(step))
    return " -> ".join(parts)


def _severity_counts(findings: List[Dict[str, Any]]) -> Dict[str, int]:
    counts = {severity: 0 for severity in SEVERITIES}
    for finding in findings:
        severity = finding.get("severity")
        counts[severity if severity in counts else "Low"] += 1
    return counts


def _findings_for(document_id: int) -> List[Dict[str, Any]]:
    return query_all(
        f"SELECT * FROM audit_findings WHERE document_id = ? ORDER BY {SEVERITY_ORDER_SQL}, risk_score DESC",
        (document_id,),
    )


def _recon_rows(document_id: int) -> List[Dict[str, Any]]:
    return query_all(
        "SELECT * FROM invoice_reconciliations WHERE document_id = ? ORDER BY id ASC",
        (document_id,),
    )


def _recon_payload(document_id: int, engine_result: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    rows = _recon_rows(document_id)
    payload: Dict[str, Any] = {"rows": rows, "summary": reconciliation_summary(rows)}
    if engine_result:
        payload["engine_summary"] = engine_result.get("summary")
        payload["contract_reference"] = engine_result.get("contract_reference")
    return payload


def _insert_finding(conn, document_id: int, finding: Dict[str, Any], now: str) -> None:
    severity = finding.get("severity") if finding.get("severity") in SEVERITIES else "Low"
    page = finding.get("page_number")
    conn.execute(
        """
        INSERT INTO audit_findings
            (document_id, policy_id, policy_name, policy_category, finding_title,
             finding_description, severity, risk_score, page_number, evidence_text,
             recommendation, corrective_clause, confidence, needs_verification,
             status, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            document_id,
            finding.get("policy_id"),
            finding.get("policy_name"),
            finding.get("policy_category"),
            finding.get("finding_title") or "Compliance finding",
            finding.get("finding_description") or "",
            severity,
            float(finding.get("risk_score") or 0),
            int(page) if page else None,
            finding.get("evidence_text"),
            finding.get("recommendation"),
            finding.get("corrective_clause"),
            finding.get("confidence"),
            1 if finding.get("needs_verification") else 0,
            finding.get("status") or "open",
            now,
        ),
    )


def _insert_recon_row(conn, document_id: int, row: Dict[str, Any], now: str) -> None:
    conn.execute(
        """
        INSERT INTO invoice_reconciliations
            (document_id, contract_reference, line_item, quantity, unit_rate,
             contractual_amount, invoiced_amount, difference_amount,
             reconciliation_status, explanation, notes, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            document_id,
            row.get("contract_reference"),
            row.get("line_item") or "Line item",
            float(row.get("quantity") or 0),
            float(row.get("unit_rate") or 0),
            float(row.get("contractual_amount") or 0),
            float(row.get("invoiced_amount") or 0),
            float(row.get("difference_amount") or 0),
            row.get("reconciliation_status") or "pending",
            row.get("explanation"),
            row.get("notes"),
            now,
        ),
    )


def _persist_audit(
    document: Dict[str, Any],
    user: Dict[str, Any],
    result: Dict[str, Any],
    findings: List[Dict[str, Any]],
    recon_result: Optional[Dict[str, Any]],
) -> tuple:
    now = utc_now()
    if findings:
        score, explanation = score_findings(findings)
    else:
        score, explanation = 0.0, "No compliance findings were detected in this document."
    conn = get_conn()
    try:
        with conn:
            conn.execute("DELETE FROM audit_findings WHERE document_id = ?", (document["id"],))
            for finding in findings:
                _insert_finding(conn, document["id"], finding, now)
            conn.execute("DELETE FROM invoice_reconciliations WHERE document_id = ?", (document["id"],))
            if recon_result:
                for row in recon_result.get("rows") or []:
                    _insert_recon_row(conn, document["id"], row, now)
            conn.execute(
                """
                UPDATE documents
                SET processing_status = 'completed', overall_risk_score = ?, summary = ?,
                    engine = ?, audited_at = ?, audited_by = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    score,
                    result.get("summary"),
                    result.get("engine"),
                    now,
                    user.get("id"),
                    now,
                    document["id"],
                ),
            )
    finally:
        conn.close()
    return score, explanation


def _mark_failed(document_id: int) -> None:
    execute(
        "UPDATE documents SET processing_status = 'failed', updated_at = ? WHERE id = ?",
        (utc_now(), document_id),
    )


def _execute_audit(document: Dict[str, Any], user: Dict[str, Any]) -> Dict[str, Any]:
    path = resolve_document_path(document)
    if not path or not path.exists():
        raise HTTPException(
            status_code=400,
            detail="The stored PDF for this document is missing. Please upload it again.",
        )
    execute(
        "UPDATE documents SET processing_status = 'processing', updated_at = ? WHERE id = ?",
        (utc_now(), document["id"]),
    )
    try:
        result = run_audit(document, str(path))
        findings: List[Dict[str, Any]] = list(result.get("findings") or [])
        recon_result: Optional[Dict[str, Any]] = None
        if (document.get("document_type") or "contract") == "invoice":
            pages = result.get("pages") or []
            recon_result = reconcile(pages, extract_contract_reference(pages))
            policy = query_one(
                "SELECT * FROM compliance_policies WHERE policy_code = ?", ("BILL-009",)
            )
            findings.extend(reconciliation_findings(recon_result, policy))
        score, explanation = _persist_audit(document, user, result, findings, recon_result)
    except HTTPException:
        _mark_failed(document["id"])
        raise
    except Exception as exc:  # pragma: no cover - defensive
        _mark_failed(document["id"])
        log_audit(
            user,
            "audit_failed",
            f"Audit failed for {document['document_name']}: {exc}",
            document_id=document["id"],
        )
        raise HTTPException(status_code=502, detail=f"The audit could not be completed: {exc}") from exc

    severity = _severity_counts(findings)
    log_audit(
        user,
        "audit_run",
        f"AI audit completed for {document['document_name']} with risk score {score}.",
        document_id=document["id"],
        details={"risk_score": score, "findings": len(findings), "engine": result.get("engine")},
        legacy={
            "file_name": document.get("original_filename") or "",
            "mode": result.get("engine") or "",
            "findings_count": len(findings),
            "high_risk_count": severity["Critical"] + severity["High"],
            "langgraph_trace": _trace_text(result.get("trace")),
        },
    )
    refreshed = require_document(document["id"])
    return {
        "audit": {
            "document_id": document["id"],
            "risk_score": refreshed.get("overall_risk_score") or score,
            "score_explanation": explanation,
            "summary": refreshed.get("summary"),
            "engine": refreshed.get("engine"),
            "model": result.get("model"),
            "audited_at": refreshed.get("audited_at"),
            "severity_counts": severity,
            "findings_count": len(findings),
            "trace": result.get("trace") or [],
            "warnings": result.get("warnings") or [],
            "policies_retrieved": result.get("policies") or [],
            "gemini_configured": config.GEMINI_ENABLED,
        },
        "document": document_payload(refreshed),
        "findings": _findings_for(document["id"]),
        "reconciliation": _recon_payload(document["id"], recon_result),
    }


@router.post("/run/{document_id}")
def run_document_audit(
    document_id: int,
    user: Dict[str, Any] = Depends(require_auditor),
) -> Dict[str, Any]:
    document = require_document(document_id)
    require_document_manager(user, document)
    return _execute_audit(document, user)


@router.get("")
def list_audits(
    search: Optional[str] = None,
    severity: Optional[str] = None,
    status: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    limit: int = Query(default=100, ge=1, le=300),
    user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    sql = "SELECT * FROM documents WHERE audited_at IS NOT NULL"
    params: List[Any] = []
    if search and search.strip():
        like = f"%{search.strip()}%"
        sql += " AND (document_name LIKE ? OR original_filename LIKE ?)"
        params.extend([like, like])
    if severity and severity not in ("All", "all"):
        sql += " AND EXISTS (SELECT 1 FROM audit_findings f WHERE f.document_id = documents.id AND f.severity = ?)"
        params.append(severity)
    if status and status not in ("All", "all"):
        sql += " AND processing_status = ?"
        params.append(status)
    if date_from:
        sql += " AND substr(audited_at, 1, 10) >= ?"
        params.append(date_from)
    if date_to:
        sql += " AND substr(audited_at, 1, 10) <= ?"
        params.append(date_to)
    sql += " ORDER BY datetime(audited_at) DESC, id DESC LIMIT ?"
    params.append(limit)

    audits: List[Dict[str, Any]] = []
    for row in query_all(sql, tuple(params)):
        counts = _severity_counts(_findings_for(row["id"]))
        audits.append(
            {
                **document_payload(row),
                "severity_counts": counts,
                "findings_count": sum(counts.values()),
                "audit_date": row.get("audited_at"),
            }
        )
    return {"audits": audits, "count": len(audits)}


@router.get("/{audit_id}")
def get_audit(
    audit_id: int,
    user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    document = require_document(audit_id)
    if not document.get("audited_at"):
        raise HTTPException(status_code=404, detail="No audit has been run for this document yet.")
    findings = _findings_for(audit_id)
    score, explanation = (
        score_findings(findings)
        if findings
        else (float(document.get("overall_risk_score") or 0), "No findings were recorded.")
    )
    policy_codes = sorted({f["policy_id"] for f in findings if f.get("policy_id")})
    return {
        "audit": {
            "document_id": audit_id,
            "risk_score": document.get("overall_risk_score") or score,
            "score_explanation": explanation,
            "summary": document.get("summary"),
            "engine": document.get("engine"),
            "audited_at": document.get("audited_at"),
            "audited_by": document.get("audited_by"),
            "severity_counts": _severity_counts(findings),
            "findings_count": len(findings),
            "policy_references": policy_codes,
        },
        "document": document_payload(document),
        "findings": findings,
        "reconciliation": _recon_payload(audit_id),
    }


@router.get("/{audit_id}/findings")
def get_audit_findings(
    audit_id: int,
    user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    require_document(audit_id)
    findings = _findings_for(audit_id)
    return {
        "findings": findings,
        "severity_counts": _severity_counts(findings),
        "count": len(findings),
    }


def _extract_pages(path: Path) -> List[Dict[str, Any]]:
    pages: List[Dict[str, Any]] = []
    with fitz.open(path) as pdf:
        for index, page in enumerate(pdf):
            pages.append({"page_number": index + 1, "text": page.get_text("text") or ""})
    return pages


@recon_router.post("/run/{document_id}")
def run_reconciliation(
    document_id: int,
    user: Dict[str, Any] = Depends(require_auditor),
) -> Dict[str, Any]:
    document = require_document(document_id)
    require_document_manager(user, document)
    path = resolve_document_path(document)
    if not path or not path.exists():
        raise HTTPException(
            status_code=400,
            detail="The stored PDF for this document is missing. Please upload it again.",
        )
    try:
        pages = _extract_pages(path)
    except Exception as exc:  # pragma: no cover - corrupt PDF
        raise HTTPException(status_code=400, detail=f"Could not read the PDF: {exc}") from exc

    result = reconcile(pages, extract_contract_reference(pages))
    policy = query_one("SELECT * FROM compliance_policies WHERE policy_code = ?", ("BILL-009",))
    findings = reconciliation_findings(result, policy)
    now = utc_now()
    conn = get_conn()
    try:
        with conn:
            conn.execute("DELETE FROM invoice_reconciliations WHERE document_id = ?", (document_id,))
            for row in result.get("rows") or []:
                _insert_recon_row(conn, document_id, row, now)
            conn.execute(
                "DELETE FROM audit_findings WHERE document_id = ? AND policy_id = ?",
                (document_id, "BILL-009"),
            )
            for finding in findings:
                _insert_finding(conn, document_id, finding, now)
            stored = [
                {"severity": row["severity"], "risk_score": row["risk_score"]}
                for row in conn.execute(
                    "SELECT severity, risk_score FROM audit_findings WHERE document_id = ?",
                    (document_id,),
                ).fetchall()
            ]
            if document.get("audited_at") and stored:
                score, _ = score_findings(stored)
                conn.execute(
                    "UPDATE documents SET overall_risk_score = ?, updated_at = ? WHERE id = ?",
                    (score, now, document_id),
                )
            else:
                conn.execute("UPDATE documents SET updated_at = ? WHERE id = ?", (now, document_id))
    finally:
        conn.close()

    log_audit(
        user,
        "reconciliation_run",
        f"Invoice reconciliation completed for {document['document_name']}.",
        document_id=document_id,
        details={
            "exceptions": result.get("summary", {}).get("exceptions", 0),
            "difference": str(result.get("summary", {}).get("difference_amount", 0)),
        },
    )
    return {
        "document": document_payload(require_document(document_id)),
        "reconciliation": _recon_payload(document_id, result),
    }


@recon_router.get("/{document_id}")
def get_reconciliation(
    document_id: int,
    user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    document = require_document(document_id)
    return {
        "document": document_payload(document),
        "reconciliation": _recon_payload(document_id),
    }
