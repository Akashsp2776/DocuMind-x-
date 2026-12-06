"""Authentication, session and user management endpoints."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

import config
from auth import (
    authenticate,
    create_access_token,
    create_user,
    get_current_user,
    list_users,
    normalize_role,
    public_user,
    require_admin,
    update_user,
)
from db import log_audit, query_one

router = APIRouter(prefix="/auth", tags=["auth"])


class RegisterPayload(BaseModel):
    full_name: str = Field(..., min_length=1, max_length=120)
    email: str = Field(..., min_length=5, max_length=200)
    password: str = Field(..., min_length=1, max_length=200)
    role: Optional[str] = None
    employee_id: Optional[str] = Field(default=None, max_length=40)
    bank_name: Optional[str] = Field(default=None, max_length=120)


class LoginPayload(BaseModel):
    # The sign-in form posts {identifier, password}; `email` is kept for API clients.
    email: Optional[str] = Field(default=None, max_length=200)
    identifier: Optional[str] = Field(default=None, max_length=200)
    password: str = Field(..., min_length=1, max_length=200)

    @property
    def login_id(self) -> str:
        return (self.identifier or self.email or "").strip()


class UserUpdatePayload(BaseModel):
    role: Optional[str] = None
    is_active: Optional[bool] = None


def permissions_for(user: Dict[str, Any]) -> Dict[str, bool]:
    role = normalize_role(user.get("role_key") or user.get("role"))
    is_admin = role == config.ROLE_ADMIN
    can_write = role in (config.ROLE_ADMIN, config.ROLE_AUDITOR)
    return {
        "can_manage_users": is_admin,
        "can_manage_policies": is_admin,
        "can_upload_documents": can_write,
        "can_run_audits": can_write,
        "can_delete_documents": can_write,
        "can_view_documents": True,
        "can_view_reports": True,
    }


def _session(user: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "access_token": create_access_token(user),
        "token_type": "bearer",
        "user": public_user(user),
        "permissions": permissions_for(user),
    }


@router.post("/register", status_code=201)
def register(payload: RegisterPayload) -> Dict[str, Any]:
    """Public registration. Admin accounts can never be self-created."""
    requested = normalize_role(payload.role) if payload.role else config.ROLE_AUDITOR
    if requested == config.ROLE_ADMIN:
        requested = config.ROLE_AUDITOR
    try:
        user = create_user(
            full_name=payload.full_name,
            email=payload.email,
            password=payload.password,
            role=requested,
            employee_id=payload.employee_id,
            bank_name=payload.bank_name,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    log_audit(user, "register", f"Account registered with role {requested}.")
    return _session(user)


@router.post("/login")
def login(payload: LoginPayload) -> Dict[str, Any]:
    identifier = payload.login_id
    if not identifier:
        raise HTTPException(status_code=422, detail="Email or employee ID is required.")
    email = identifier
    if "@" not in identifier:
        row = query_one(
            "SELECT email FROM users WHERE employee_id = ? COLLATE NOCASE",
            (identifier,),
        )
        if row:
            email = row["email"]
    user = authenticate(email, payload.password)
    log_audit(user, "login", "User signed in.")
    return _session(user)


@router.get("/me")
def me(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    return {"user": public_user(user), "permissions": permissions_for(user)}


@router.post("/logout")
def logout(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    log_audit(user, "logout", "User signed out.")
    return {"ok": True}


@router.get("/users")
def users(user: Dict[str, Any] = Depends(require_admin)) -> Dict[str, Any]:
    return {
        "users": [
            {**public_user(row), "document_count": int(row.get("document_count") or 0)}
            for row in list_users()
        ]
    }


@router.patch("/users/{user_id}")
def patch_user(
    user_id: int,
    payload: UserUpdatePayload,
    user: Dict[str, Any] = Depends(require_admin),
) -> Dict[str, Any]:
    if user_id == user.get("id"):
        if payload.is_active is False:
            raise HTTPException(status_code=400, detail="You cannot deactivate your own account.")
        if payload.role and normalize_role(payload.role) != config.ROLE_ADMIN:
            raise HTTPException(status_code=400, detail="You cannot remove your own administrator role.")
    updated = update_user(user_id, role=payload.role, is_active=payload.is_active)
    log_audit(
        user,
        "user_update",
        f"Updated account {updated['email']}.",
        details=payload.model_dump(exclude_none=True),
    )
    return {"user": public_user(updated)}
