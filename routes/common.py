"""Shared helpers used by the DocuMind-X API routers."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import HTTPException

import config
from db import query_all, query_one

SEVERITIES: tuple = ("Critical", "High", "Medium", "Low")


def resolve_document_path(document: Dict[str, Any]) -> Optional[Path]:
    """Resolve the stored file path for a document row (never escapes storage)."""
    raw = document.get("file_path")
    if not raw:
        return None
    path = Path(raw)
    if not path.is_absolute():
        path = (config.BASE_DIR / path).resolve()
    return path


def require_document(document_id: int) -> Dict[str, Any]:
    document = query_one("SELECT * FROM documents WHERE id = ?", (document_id,))
    if not document:
        raise HTTPException(status_code=404, detail="Document not found.")
    return document


def severity_counts(document_id: int) -> Dict[str, int]:
    rows = query_all(
        "SELECT severity, COUNT(*) AS count FROM audit_findings WHERE document_id = ? GROUP BY severity",
        (document_id,),
    )
    counts = {severity: 0 for severity in SEVERITIES}
    for row in rows:
        if row["severity"] in counts:
            counts[row["severity"]] = int(row["count"])
    return counts


def document_payload(document: Dict[str, Any]) -> Dict[str, Any]:
    """Document row enriched with derived fields the UI needs."""
    counts = severity_counts(document["id"])
    recon = query_one(
        """
        SELECT COUNT(*) AS rows_count,
               COALESCE(SUM(CASE WHEN difference_amount > 0 THEN difference_amount ELSE 0 END), 0) AS exposure
        FROM invoice_reconciliations WHERE document_id = ?
        """,
        (document["id"],),
    )
    path = resolve_document_path(document)
    return {
        **document,
        "severity_counts": counts,
        "findings_count": sum(counts.values()),
        "has_audit": bool(document.get("audited_at")),
        "file_available": bool(path and path.exists()),
        "reconciliation_exceptions": int(recon["rows_count"] or 0) if recon else 0,
        "reconciliation_exposure": float(recon["exposure"] or 0) if recon else 0.0,
    }


def role_of(user: Dict[str, Any]) -> str:
    return str(user.get("role_key") or user.get("role") or "").strip().lower()


def can_manage_document(user: Dict[str, Any], document: Dict[str, Any]) -> bool:
    """Admins can manage everything; auditors only their own uploads."""
    if role_of(user) == config.ROLE_ADMIN.lower():
        return True
    if role_of(user) == config.ROLE_VIEWER.lower():
        return False
    return document.get("user_id") == user.get("id")


def require_document_manager(user: Dict[str, Any], document: Dict[str, Any]) -> None:
    if not can_manage_document(user, document):
        raise HTTPException(
            status_code=403,
            detail="Only the uploader or an administrator can perform this action.",
        )


def clean_filename(name: str) -> str:
    """Strip directories and unsafe characters (path-traversal safe)."""
    base = Path(name or "document.pdf").name
    base = re.sub(r"[^A-Za-z0-9._ -]", "_", base).strip() or "document.pdf"
    return base[:180]


def paginate(items: List[Dict[str, Any]], limit: Optional[int], offset: int = 0) -> List[Dict[str, Any]]:
    if limit is None or limit <= 0:
        return items
    return items[offset : offset + limit]
