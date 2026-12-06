"""System, health and dashboard endpoints (all values come from SQLite)."""

from __future__ import annotations

import importlib.util
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Query

import config
from auth import get_current_user, require_admin
from db import db_health, query_all, query_one, utc_now

router = APIRouter(tags=["system"])

SEVERITIES = ("Critical", "High", "Medium", "Low")


def _num(value: Any, default: float = 0) -> float:
    try:
        if value is None:
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def _int(value: Any, default: int = 0) -> int:
    return int(_num(value, default))


@router.get("/health")
def health() -> Dict[str, Any]:
    database_ok = True
    database_error: Optional[str] = None
    try:
        query_one("SELECT 1 AS ok")
    except Exception as exc:  # pragma: no cover - defensive
        database_ok = False
        database_error = str(exc)
    return {
        "status": "ok" if database_ok else "degraded",
        "app": config.APP_NAME,
        "tagline": config.APP_TAGLINE,
        "version": config.APP_VERSION,
        "database": database_ok,
        "database_error": database_error,
        "gemini_configured": config.GEMINI_ENABLED,
        "gemini_model": config.GEMINI_MODEL,
        "langgraph_available": importlib.util.find_spec("langgraph") is not None,
        "timestamp": utc_now(),
    }


@router.get("/health/database")
def health_database() -> Dict[str, Any]:
    snapshot = db_health()
    snapshot["writable"] = True
    return snapshot


@router.get("/config")
def public_config() -> Dict[str, Any]:
    """Non-secret runtime configuration for the sign-in screen."""
    return {
        "app": config.APP_NAME,
        "tagline": config.APP_TAGLINE,
        "organisation": config.APP_ORGANISATION,
        "version": config.APP_VERSION,
        "gemini_configured": config.GEMINI_ENABLED,
        "gemini_model": config.GEMINI_MODEL,
        "max_upload_mb": config.MAX_UPLOAD_MB,
        "roles": list(config.ROLES),
        "categories": list(config.DOCUMENT_CATEGORIES),
        "document_types": list(config.DOCUMENT_TYPES),
        "demo_password": config.DEMO_PASSWORD if config.DEMO_USERS_VISIBLE else None,
    }


@router.get("/dashboard/stats")
def dashboard_stats(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    totals = query_one(
        """
        SELECT COUNT(*) AS total_documents,
               COALESCE(SUM(CASE WHEN processing_status = 'completed' THEN 1 ELSE 0 END), 0) AS audited,
               COALESCE(SUM(CASE WHEN processing_status IN ('pending', 'processing') THEN 1 ELSE 0 END), 0) AS pending,
               COALESCE(SUM(CASE WHEN processing_status = 'failed' THEN 1 ELSE 0 END), 0) AS failed,
               COALESCE(SUM(CASE WHEN document_type = 'invoice' THEN 1 ELSE 0 END), 0) AS invoices,
               COALESCE(AVG(CASE WHEN processing_status = 'completed' THEN overall_risk_score END), 0) AS average_risk
        FROM documents
        """
    ) or {}

    severity_rows = query_all(
        "SELECT severity, COUNT(*) AS count FROM audit_findings GROUP BY severity"
    )
    severity = {name: 0 for name in SEVERITIES}
    for row in severity_rows:
        if row["severity"] in severity:
            severity[row["severity"]] = _int(row["count"])
    findings_total = sum(severity.values())

    recon = query_one(
        """
        SELECT COUNT(DISTINCT document_id) AS documents,
               COUNT(*) AS rows_count,
               COALESCE(SUM(difference_amount), 0) AS net_difference,
               COALESCE(SUM(CASE WHEN difference_amount > 0 THEN difference_amount ELSE 0 END), 0) AS exposure,
               COALESCE(SUM(CASE WHEN reconciliation_status NOT IN ('matched', 'underbilled') THEN 1 ELSE 0 END), 0) AS exceptions
        FROM invoice_reconciliations
        """
    ) or {}

    policy_stats = query_one(
        "SELECT COUNT(*) AS total, COALESCE(SUM(is_active), 0) AS active FROM compliance_policies"
    ) or {}
    user_stats = query_one(
        "SELECT COUNT(*) AS total, COALESCE(SUM(is_active), 0) AS active FROM users"
    ) or {}

    since = (datetime.now(timezone.utc) - timedelta(days=13)).strftime("%Y-%m-%d")
    doc_activity = {
        row["day"]: _int(row["count"])
        for row in query_all(
            "SELECT substr(created_at, 1, 10) AS day, COUNT(*) AS count FROM documents "
            "WHERE substr(created_at, 1, 10) >= ? GROUP BY day",
            (since,),
        )
    }
    audit_activity = {
        row["day"]: _int(row["count"])
        for row in query_all(
            "SELECT substr(audited_at, 1, 10) AS day, COUNT(*) AS count FROM documents "
            "WHERE audited_at IS NOT NULL AND substr(audited_at, 1, 10) >= ? GROUP BY day",
            (since,),
        )
    }
    activity: List[Dict[str, Any]] = []
    today = datetime.now(timezone.utc).date()
    for offset in range(13, -1, -1):
        day = (today - timedelta(days=offset)).isoformat()
        activity.append(
            {"date": day, "documents": doc_activity.get(day, 0), "audits": audit_activity.get(day, 0)}
        )

    return {
        "totals": {
            "documents": _int(totals.get("total_documents")),
            "audited": _int(totals.get("audited")),
            "pending": _int(totals.get("pending")),
            "failed": _int(totals.get("failed")),
            "invoices": _int(totals.get("invoices")),
            "findings": findings_total,
            "average_risk": round(_num(totals.get("average_risk")), 1),
        },
        "severity": severity,
        "reconciliation": {
            "documents": _int(recon.get("documents")),
            "rows": _int(recon.get("rows_count")),
            "exceptions": _int(recon.get("exceptions")),
            "exposure": round(_num(recon.get("exposure")), 2),
            "net_difference": round(_num(recon.get("net_difference")), 2),
        },
        "policies": {"total": _int(policy_stats.get("total")), "active": _int(policy_stats.get("active"))},
        "users": {"total": _int(user_stats.get("total")), "active": _int(user_stats.get("active"))},
        "activity": activity,
        "findings_by_category": [
            {"category": row["category"] or "Uncategorised", "count": _int(row["count"])}
            for row in query_all(
                "SELECT COALESCE(NULLIF(policy_category, ''), 'Uncategorised') AS category, "
                "COUNT(*) AS count FROM audit_findings GROUP BY category ORDER BY count DESC"
            )
        ],
        "recent_documents": query_all(
            "SELECT id, document_name, original_filename, category, document_type, "
            "processing_status, overall_risk_score, file_size, created_at, audited_at "
            "FROM documents ORDER BY datetime(created_at) DESC, id DESC LIMIT 6"
        ),
        "recent_audits": query_all(
            "SELECT id, document_name, category, document_type, overall_risk_score, "
            "audited_at, audited_by, engine, summary FROM documents "
            "WHERE audited_at IS NOT NULL ORDER BY datetime(audited_at) DESC, id DESC LIMIT 6"
        ),
        "critical_alerts": query_all(
            "SELECT f.id, f.document_id, f.finding_title, f.severity, f.risk_score, "
            "f.policy_code, f.page_number, f.created_at, d.document_name "
            "FROM audit_findings f JOIN documents d ON d.id = f.document_id "
            "WHERE f.severity IN ('Critical', 'High') "
            "ORDER BY f.risk_score DESC, f.id DESC LIMIT 6"
        ),
        "engine_usage": [
            {"engine": row["engine"] or "unknown", "count": _int(row["count"])}
            for row in query_all(
                "SELECT engine, COUNT(*) AS count FROM documents WHERE engine IS NOT NULL GROUP BY engine"
            )
        ],
        "has_data": _int(totals.get("total_documents")) > 0,
        "generated_at": utc_now(),
    }


@router.get("/audit-logs")
def audit_logs(
    limit: int = Query(default=50, ge=1, le=200),
    action: Optional[str] = None,
    user: Dict[str, Any] = Depends(require_admin),
) -> Dict[str, Any]:
    sql = (
        "SELECT id, timestamp, user_id, user_name, user_role, action, description, "
        "document_id, file_name, mode FROM audit_logs"
    )
    params: List[Any] = []
    if action:
        sql += " WHERE action = ?"
        params.append(action)
    sql += " ORDER BY datetime(timestamp) DESC, rowid DESC LIMIT ?"
    params.append(limit)
    rows = query_all(sql, tuple(params))
    return {"logs": rows, "count": len(rows)}
