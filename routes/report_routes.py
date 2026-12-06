"""PDF audit report download endpoint."""

from __future__ import annotations

from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException, Response

from auth import get_current_user
from db import log_audit, query_all
from reports import generate_audit_report
from routes.common import document_payload, require_document

router = APIRouter(prefix="/reports", tags=["reports"])


def _safe_filename(name: str, audit_id: int) -> str:
    cleaned = "".join(ch if ch.isalnum() or ch in " -_" else "_" for ch in (name or "document"))
    cleaned = "_".join(part for part in cleaned.split() if part)[:60] or "document"
    return f"DocuMindX_Audit_{audit_id}_{cleaned}.pdf"


@router.get("/{audit_id}/download")
def download_report(
    audit_id: int,
    user: Dict[str, Any] = Depends(get_current_user),
) -> Response:
    document = require_document(audit_id)
    if not document.get("audited_at"):
        raise HTTPException(
            status_code=404, detail="This document has not been audited yet, so there is no report."
        )
    findings: List[Dict[str, Any]] = query_all(
        """
        SELECT * FROM audit_findings WHERE document_id = ?
        ORDER BY CASE severity WHEN 'Critical' THEN 0 WHEN 'High' THEN 1
                 WHEN 'Medium' THEN 2 ELSE 3 END, risk_score DESC
        """,
        (audit_id,),
    )
    reconciliations: List[Dict[str, Any]] = query_all(
        "SELECT * FROM invoice_reconciliations WHERE document_id = ? ORDER BY id ASC", (audit_id,)
    )
    audit_meta = {
        "audited_at": document.get("audited_at"),
        "audited_by": document.get("audited_by") or user.get("full_name"),
        "risk_score": document.get("overall_risk_score"),
        "summary": document.get("summary"),
        "engine": document.get("engine"),
        "policy_references": sorted({f["policy_id"] for f in findings if f.get("policy_id")}),
    }
    pdf_bytes = generate_audit_report(
        document_payload(document), findings, reconciliations, audit_meta, user.get("full_name")
    )
    log_audit(
        user,
        "report_downloaded",
        f"Downloaded the PDF audit report for {document['document_name']}.",
        document_id=audit_id,
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{_safe_filename(document.get("document_name", ""), audit_id)}"',
            "Cache-Control": "no-store",
        },
    )
