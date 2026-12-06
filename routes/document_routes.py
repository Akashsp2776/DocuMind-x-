"""Document upload, listing, preview and deletion endpoints."""

from __future__ import annotations

import uuid
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, List, Optional

import fitz
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse

import config
from auth import get_current_user, require_auditor
from db import execute, get_conn, log_audit, query_all, require_ok, utc_now  # noqa: F401
from routes.common import (
    clean_filename,
    document_payload,
    require_document,
    require_document_manager,
    resolve_document_path,
)

router = APIRouter(prefix="/documents", tags=["documents"])

SEVERITY_SQL_ORDER = (
    "CASE severity WHEN 'Critical' THEN 0 WHEN 'High' THEN 1 "
    "WHEN 'Medium' THEN 2 ELSE 3 END"
)


def _normalise_category(value: Optional[str]) -> str:
    if value:
        for category in config.DOCUMENT_CATEGORIES:
            if category.lower() == value.strip().lower():
                return category
    return "Other financial documents"


def _normalise_type(value: Optional[str], category: str) -> str:
    if value and value.strip().lower() in config.DOCUMENT_TYPES:
        return value.strip().lower()
    return "invoice" if category == "Invoices" else "contract"


def _relative_path(path: Path) -> str:
    try:
        return str(path.relative_to(config.BASE_DIR))
    except ValueError:
        return str(path)


def reconciliation_summary(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    contractual = sum((Decimal(str(row.get("contractual_amount") or 0)) for row in rows), Decimal("0"))
    invoiced = sum((Decimal(str(row.get("invoiced_amount") or 0)) for row in rows), Decimal("0"))
    difference = sum((Decimal(str(row.get("difference_amount") or 0)) for row in rows), Decimal("0"))
    exceptions = [
        row
        for row in rows
        if (row.get("reconciliation_status") or "").lower() not in {"matched", "underbilled"}
    ]
    return {
        "contract_reference": rows[0].get("contract_reference") if rows else None,
        "line_items": len(rows),
        "contractual_amount": float(contractual),
        "invoiced_amount": float(invoiced),
        "difference_amount": float(difference),
        "exceptions": len(exceptions),
        "status": "exceptions_found" if exceptions else ("matched" if rows else "not_run"),
    }


@router.post("/upload", status_code=201)
async def upload_document(
    file: UploadFile = File(...),
    document_name: Optional[str] = Form(default=None),
    category: Optional[str] = Form(default=None),
    document_type: Optional[str] = Form(default=None),
    user: Dict[str, Any] = Depends(require_auditor),
) -> Dict[str, Any]:
    original = clean_filename(file.filename or "document.pdf")
    if Path(original).suffix.lower() not in config.ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail="Only PDF documents are supported.")
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="The uploaded file is empty.")
    if len(content) > config.MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"The file is larger than the {config.MAX_UPLOAD_MB} MB limit.",
        )
    if not content.startswith(b"%PDF"):
        raise HTTPException(status_code=400, detail="The file is not a valid PDF document.")

    config.ensure_dirs()
    destination = config.UPLOAD_DIR / f"{uuid.uuid4().hex}.pdf"
    page_count = 0
    try:
        destination.write_bytes(content)
        with fitz.open(destination) as pdf:
            page_count = pdf.page_count
    except Exception as exc:  # pragma: no cover - corrupt PDF handling
        destination.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail=f"Could not read the PDF file: {exc}") from exc

    resolved_category = _normalise_category(category)
    resolved_type = _normalise_type(document_type, resolved_category)
    name = (document_name or Path(original).stem).strip()[:200] or Path(original).stem
    now = utc_now()
    document_id = execute(
        """
        INSERT INTO documents
            (user_id, document_name, original_filename, document_type, category, file_path,
             file_size, page_count, upload_status, processing_status, overall_risk_score,
             created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'uploaded', 'pending', 0, ?, ?)
        """,
        (
            user.get("id"),
            name,
            original,
            resolved_type,
            resolved_category,
            _relative_path(destination),
            len(content),
            page_count,
            now,
            now,
        ),
    )
    log_audit(
        user,
        "document_upload",
        f"Uploaded {name} ({resolved_category}, {page_count} page(s)).",
        document_id=document_id,
        details={"file_size": len(content), "category": resolved_category, "type": resolved_type},
    )
    return {"document": document_payload(require_document(document_id))}


@router.get("")
def list_documents(
    search: Optional[str] = None,
    category: Optional[str] = None,
    status: Optional[str] = None,
    document_type: Optional[str] = None,
    limit: int = Query(default=200, ge=1, le=500),
    user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    sql = "SELECT * FROM documents WHERE 1 = 1"
    params: List[Any] = []
    if search and search.strip():
        like = f"%{search.strip()}%"
        sql += " AND (document_name LIKE ? OR original_filename LIKE ?)"
        params.extend([like, like])
    if category and category not in ("All", "all"):
        sql += " AND category = ?"
        params.append(category)
    if status and status not in ("All", "all"):
        sql += " AND processing_status = ?"
        params.append(status)
    if document_type and document_type not in ("All", "all"):
        sql += " AND document_type = ?"
        params.append(document_type)
    sql += " ORDER BY datetime(created_at) DESC, id DESC LIMIT ?"
    params.append(limit)
    documents = [document_payload(row) for row in query_all(sql, tuple(params))]
    return {"documents": documents, "count": len(documents)}


@router.get("/{document_id}")
def get_document(
    document_id: int,
    user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    document = require_document(document_id)
    findings = query_all(
        f"SELECT * FROM audit_findings WHERE document_id = ? ORDER BY {SEVERITY_SQL_ORDER}, risk_score DESC",
        (document_id,),
    )
    rows = query_all(
        "SELECT * FROM invoice_reconciliations WHERE document_id = ? ORDER BY id ASC",
        (document_id,),
    )
    return {
        "document": document_payload(document),
        "findings": findings,
        "reconciliation": {"rows": rows, "summary": reconciliation_summary(rows)},
    }


@router.get("/{document_id}/file")
def preview_document_file(
    document_id: int,
    user: Dict[str, Any] = Depends(get_current_user),
) -> FileResponse:
    document = require_document(document_id)
    path = resolve_document_path(document)
    if not path or not path.exists():
        raise HTTPException(status_code=404, detail="The stored PDF is not available.")
    return FileResponse(
        path,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{clean_filename(document["original_filename"])}"'},
    )


@router.delete("/{document_id}")
def delete_document(
    document_id: int,
    user: Dict[str, Any] = Depends(require_auditor),
) -> Dict[str, Any]:
    document = require_document(document_id)
    require_document_manager(user, document)
    path = resolve_document_path(document)
    conn = get_conn()
    try:
        with conn:
            conn.execute("DELETE FROM audit_findings WHERE document_id = ?", (document_id,))
            conn.execute("DELETE FROM invoice_reconciliations WHERE document_id = ?", (document_id,))
            conn.execute("DELETE FROM documents WHERE id = ?", (document_id,))
    finally:
        conn.close()
    if path and path.exists():
        path.unlink(missing_ok=True)
    log_audit(
        user,
        "document_delete",
        f"Deleted document {document['document_name']} and its audit records.",
        document_id=None,
        details={"document_id": document_id, "document_name": document["document_name"]},
    )
    return {"ok": True, "deleted": document_id}
