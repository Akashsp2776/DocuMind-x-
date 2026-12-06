"""Compliance policy management endpoints (Admin writes, all roles read)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

import config
from auth import get_current_user, require_admin
from db import execute, get_conn, log_audit, query_all, query_one, utc_now

router = APIRouter(prefix="/policies", tags=["policies"])

CATEGORIES = (
    "Data Confidentiality",
    "Payment Terms",
    "Liability & Indemnity",
    "Termination",
    "Data Protection",
    "Record Retention",
    "Regulatory Compliance",
    "Unauthorized Billing",
)


class PolicyPayload(BaseModel):
    policy_code: Optional[str] = Field(default=None, max_length=40)
    policy_name: str = Field(min_length=3, max_length=160)
    category: str = Field(min_length=3, max_length=80)
    policy_description: str = Field(default="", max_length=4000)
    required_clause: str = Field(default="", max_length=4000)
    risk_weight: int = Field(default=50, ge=0, le=100)
    is_active: bool = True
    keywords: str = Field(default="", max_length=1000)


class PolicyUpdatePayload(BaseModel):
    """Partial update: the UI toggles activation with just {"is_active": false}."""

    policy_code: Optional[str] = Field(default=None, max_length=40)
    policy_name: Optional[str] = Field(default=None, min_length=3, max_length=160)
    category: Optional[str] = Field(default=None, min_length=3, max_length=80)
    policy_description: Optional[str] = Field(default=None, max_length=4000)
    required_clause: Optional[str] = Field(default=None, max_length=4000)
    risk_weight: Optional[int] = Field(default=None, ge=0, le=100)
    is_active: Optional[bool] = None
    keywords: Optional[str] = Field(default=None, max_length=1000)


def _policy_payload(row: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "id": row["id"],
        "policy_code": row.get("policy_code"),
        "policy_name": row.get("policy_name"),
        "category": row.get("category"),
        "policy_description": row.get("policy_description"),
        "required_clause": row.get("required_clause"),
        "risk_weight": row.get("risk_weight"),
        "is_active": bool(row.get("is_active", 1)),
        "keywords": row.get("keywords") or "",
        "is_sample": bool(row.get("is_sample", 1)),
        "created_at": row.get("created_at"),
        "updated_at": row.get("updated_at"),
    }


def _next_policy_code() -> str:
    existing = query_all("SELECT policy_code FROM compliance_policies")
    used = {row.get("policy_code") for row in existing}
    for index in range(1, 1000):
        candidate = f"DMX-{index:03d}"
        if candidate not in used:
            return candidate
    return "DMX-999"


@router.get("")
def list_policies(
    search: Optional[str] = None,
    category: Optional[str] = None,
    active_only: bool = False,
    user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    sql = "SELECT * FROM compliance_policies WHERE 1 = 1"
    params: List[Any] = []
    if search and search.strip():
        like = f"%{search.strip()}%"
        sql += " AND (policy_name LIKE ? OR policy_code LIKE ? OR policy_description LIKE ?)"
        params.extend([like, like, like])
    if category and category not in ("All", "all"):
        sql += " AND category = ?"
        params.append(category)
    if active_only:
        sql += " AND is_active = 1"
    sql += " ORDER BY policy_code ASC"
    policies = [_policy_payload(row) for row in query_all(sql, tuple(params))]
    return {
        "policies": policies,
        "count": len(policies),
        "categories": sorted({row.get("category") or "Other" for row in query_all("SELECT DISTINCT category FROM compliance_policies")}),
    }


@router.get("/{policy_id}")
def get_policy(policy_id: int, user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    row = query_one("SELECT * FROM compliance_policies WHERE id = ?", (policy_id,))
    if not row:
        raise HTTPException(status_code=404, detail="Policy not found.")
    return {"policy": _policy_payload(row)}


@router.post("", status_code=201)
def create_policy(
    payload: PolicyPayload,
    user: Dict[str, Any] = Depends(require_admin),
) -> Dict[str, Any]:
    code = (payload.policy_code or "").strip().upper() or _next_policy_code()
    if query_one("SELECT id FROM compliance_policies WHERE policy_code = ?", (code,)):
        raise HTTPException(status_code=409, detail=f"Policy code {code} already exists.")
    now = utc_now()
    conn = get_conn()
    try:
        with conn:
            cursor = conn.execute(
                """
                INSERT INTO compliance_policies
                    (policy_code, policy_name, category, policy_description, required_clause,
                     risk_weight, is_active, keywords, is_sample, created_by, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?)
                """,
                (
                    code,
                    payload.policy_name.strip(),
                    payload.category.strip(),
                    payload.policy_description.strip(),
                    payload.required_clause.strip(),
                    payload.risk_weight,
                    1 if payload.is_active else 0,
                    payload.keywords.strip(),
                    user.get("id"),
                    now,
                    now,
                ),
            )
            policy_id = cursor.lastrowid
    finally:
        conn.close()
    log_audit(user, "policy_created", f"Created compliance policy {code}.", details={"policy_id": policy_id})
    return {"policy": _policy_payload(query_one("SELECT * FROM compliance_policies WHERE id = ?", (policy_id,)))}


@router.put("/{policy_id}")
def update_policy(
    policy_id: int,
    payload: PolicyUpdatePayload,
    user: Dict[str, Any] = Depends(require_admin),
) -> Dict[str, Any]:
    existing = query_one("SELECT * FROM compliance_policies WHERE id = ?", (policy_id,))
    if not existing:
        raise HTTPException(status_code=404, detail="Policy not found.")
    code = (payload.policy_code or existing.get("policy_code") or "").strip().upper()
    clash = query_one(
        "SELECT id FROM compliance_policies WHERE policy_code = ? AND id != ?", (code, policy_id)
    )
    if clash:
        raise HTTPException(status_code=409, detail=f"Policy code {code} is already in use.")

    def pick(value: Any, column: str) -> Any:
        """Keep the stored value when the field is absent from the request."""
        if value is None:
            return existing.get(column)
        return value.strip() if isinstance(value, str) else value

    execute(
        """
        UPDATE compliance_policies
        SET policy_code = ?, policy_name = ?, category = ?, policy_description = ?,
            required_clause = ?, risk_weight = ?, is_active = ?, keywords = ?, updated_at = ?
        WHERE id = ?
        """,
        (
            code,
            pick(payload.policy_name, "policy_name"),
            pick(payload.category, "category"),
            pick(payload.policy_description, "policy_description") or "",
            pick(payload.required_clause, "required_clause") or "",
            payload.risk_weight if payload.risk_weight is not None else existing.get("risk_weight"),
            1 if (existing.get("is_active") if payload.is_active is None else payload.is_active) else 0,
            pick(payload.keywords, "keywords") or "",
            utc_now(),
            policy_id,
        ),
    )
    log_audit(user, "policy_updated", f"Updated compliance policy {code}.", details={"policy_id": policy_id})
    return {"policy": _policy_payload(query_one("SELECT * FROM compliance_policies WHERE id = ?", (policy_id,)))}


@router.delete("/{policy_id}")
def delete_policy(policy_id: int, user: Dict[str, Any] = Depends(require_admin)) -> Dict[str, Any]:
    existing = query_one("SELECT * FROM compliance_policies WHERE id = ?", (policy_id,))
    if not existing:
        raise HTTPException(status_code=404, detail="Policy not found.")
    # Findings keep their stored policy_id/policy_name copy, so history stays readable.
    execute("DELETE FROM compliance_policies WHERE id = ?", (policy_id,))
    log_audit(
        user,
        "policy_deleted",
        f"Deleted compliance policy {existing.get('policy_code')}.",
        details={"policy_id": policy_id},
    )
    return {"deleted": True, "policy_id": policy_id}
