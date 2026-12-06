"""Authentication, JWT handling and role based access control for DocuMind-X.

Passwords are hashed with PBKDF2-SHA256 in the same format the original project
used (``pbkdf2_sha256$rounds$salt$digest``) so existing accounts keep working.
"""

from __future__ import annotations

import hashlib
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

import config
from db import execute, query_all, query_one, utc_now

PBKDF2_ROUNDS = 200_000
MIN_PASSWORD_LENGTH = 8
_bearer = HTTPBearer(auto_error=False)

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


# --------------------------------------------------------------------------- #
# Passwords
# --------------------------------------------------------------------------- #
def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt.encode("utf-8"), PBKDF2_ROUNDS
    )
    return f"pbkdf2_sha256${PBKDF2_ROUNDS}${salt}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    if not stored or not password:
        return False
    try:
        parts = stored.split("$")
        if len(parts) == 4 and parts[0] == "pbkdf2_sha256":
            _, rounds, salt, digest = parts
            computed = hashlib.pbkdf2_hmac(
                "sha256", password.encode("utf-8"), salt.encode("utf-8"), int(rounds)
            )
            return secrets.compare_digest(computed.hex(), digest)
        if len(parts) == 2:  # legacy "salt$digest" format
            salt, digest = parts
            computed = hashlib.pbkdf2_hmac(
                "sha256", password.encode("utf-8"), salt.encode("utf-8"), PBKDF2_ROUNDS
            )
            return secrets.compare_digest(computed.hex(), digest)
    except (ValueError, TypeError):
        return False
    return False


# --------------------------------------------------------------------------- #
# Roles
# --------------------------------------------------------------------------- #
def normalize_role(value: Optional[str]) -> str:
    raw = (value or "").strip().lower()
    if raw in ("admin", "administrator"):
        return config.ROLE_ADMIN
    if raw == "auditor":
        return config.ROLE_AUDITOR
    if raw == "viewer":
        return config.ROLE_VIEWER
    if "admin" in raw or "compliance" in raw or "chief" in raw:
        return config.ROLE_ADMIN
    if "viewer" in raw or "read" in raw:
        return config.ROLE_VIEWER
    return config.ROLE_AUDITOR


def can_write(user: Dict[str, Any]) -> bool:
    return normalize_role(user.get("role_key") or user.get("role")) in (
        config.ROLE_ADMIN,
        config.ROLE_AUDITOR,
    )


def is_admin(user: Dict[str, Any]) -> bool:
    return normalize_role(user.get("role_key") or user.get("role")) == config.ROLE_ADMIN


# --------------------------------------------------------------------------- #
# Tokens
# --------------------------------------------------------------------------- #
def create_access_token(user: Dict[str, Any]) -> str:
    now = datetime.now(timezone.utc)
    expires = now + timedelta(minutes=config.ACCESS_TOKEN_EXPIRE_MINUTES)
    role_key = normalize_role(user.get("role_key") or user.get("role"))
    payload = {
        "sub": str(user["id"]),
        "email": user["email"],
        "full_name": user["full_name"],
        "employee_id": user.get("employee_id", ""),
        "bank_name": user.get("bank_name", ""),
        "role": role_key,
        "role_title": user.get("role", ""),
        "iat": int(now.timestamp()),
        "exp": int(expires.timestamp()),
    }
    return jwt.encode(payload, config.JWT_SECRET_KEY, algorithm=config.JWT_ALGORITHM)


def decode_token(token: str) -> Optional[Dict[str, Any]]:
    try:
        return jwt.decode(
            token, config.JWT_SECRET_KEY, algorithms=[config.JWT_ALGORITHM], leeway=10
        )
    except Exception:
        return None


# --------------------------------------------------------------------------- #
# User records
# --------------------------------------------------------------------------- #
def public_user(row: Dict[str, Any]) -> Dict[str, Any]:
    role_key = normalize_role(row.get("role_key") or row.get("role"))
    return {
        "id": row["id"],
        "full_name": row["full_name"],
        "employee_id": row.get("employee_id") or "",
        "email": row["email"],
        "bank_name": row.get("bank_name") or "",
        "role": row.get("role") or role_key,
        "role_key": role_key,
        "is_active": bool(row.get("is_active", 1)),
        "created_at": row.get("created_at"),
        "updated_at": row.get("updated_at"),
    }


def find_user_by_email(email: str) -> Optional[Dict[str, Any]]:
    return query_one("SELECT * FROM users WHERE LOWER(email) = LOWER(?)", (email.strip(),))


def find_user(user_id: int) -> Optional[Dict[str, Any]]:
    return query_one("SELECT * FROM users WHERE id = ?", (user_id,))


def _generate_employee_id() -> str:
    return f"DMX-{secrets.token_hex(3).upper()}"


def create_user(
    full_name: str,
    email: str,
    password: str,
    role: str = config.ROLE_AUDITOR,
    employee_id: Optional[str] = None,
    bank_name: Optional[str] = None,
    is_active: bool = True,
) -> Dict[str, Any]:
    """Validate and insert a user. Raises ValueError with a user facing message."""
    full_name = (full_name or "").strip()
    email = (email or "").strip().lower()
    if len(full_name) < 3:
        raise ValueError("Please enter your full name (at least 3 characters).")
    if not EMAIL_RE.match(email):
        raise ValueError("Please enter a valid email address.")
    if len(password or "") < MIN_PASSWORD_LENGTH:
        raise ValueError(f"Password must be at least {MIN_PASSWORD_LENGTH} characters long.")
    role_key = normalize_role(role)
    if find_user_by_email(email):
        raise ValueError("An account with this email already exists.")

    employee_id = (employee_id or "").strip() or _generate_employee_id()
    clash = query_one("SELECT id FROM users WHERE employee_id = ?", (employee_id,))
    if clash:
        employee_id = _generate_employee_id()

    now = utc_now()
    user_id = execute(
        """
        INSERT INTO users
            (full_name, employee_id, email, bank_name, role, role_key, password_hash,
             is_active, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            full_name,
            employee_id,
            email,
            (bank_name or "DocuMind-X Demo Bank").strip(),
            role_key,
            role_key,
            hash_password(password),
            1 if is_active else 0,
            now,
            now,
        ),
    )
    created = find_user(user_id)
    if not created:
        raise ValueError("Could not create the account. Please try again.")
    return created


def authenticate(email: str, password: str) -> Dict[str, Any]:
    """Return the user row or raise HTTPException with a clear message."""
    user = find_user_by_email(email or "")
    if not user or not verify_password(password or "", user["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.get("is_active", 1):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account has been deactivated. Contact your administrator.",
        )
    return user


def update_user(user_id: int, role: Optional[str] = None, is_active: Optional[bool] = None) -> Dict[str, Any]:
    user = find_user(user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    updates: List[str] = []
    params: List[Any] = []
    if role is not None:
        role_key = normalize_role(role)
        updates.extend(["role = ?", "role_key = ?"])
        params.extend([role_key, role_key])
    if is_active is not None:
        updates.append("is_active = ?")
        params.append(1 if is_active else 0)
    if not updates:
        return user
    updates.append("updated_at = ?")
    params.append(utc_now())
    params.append(user_id)
    execute(f"UPDATE users SET {', '.join(updates)} WHERE id = ?", params)
    refreshed = find_user(user_id)
    if not refreshed:
        raise HTTPException(status_code=404, detail="User not found.")
    return refreshed


def list_users() -> List[Dict[str, Any]]:
    return query_all(
        """
        SELECT u.*, (SELECT COUNT(*) FROM documents d WHERE d.user_id = u.id) AS document_count
        FROM users u ORDER BY u.created_at ASC
        """
    )


# --------------------------------------------------------------------------- #
# FastAPI dependencies
# --------------------------------------------------------------------------- #
def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer),
) -> Dict[str, Any]:
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Please sign in.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    payload = decode_token(credentials.credentials)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Your session has expired. Please sign in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        user_id = int(payload.get("sub", "0"))
    except (TypeError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid session token.")
    user = find_user(user_id)
    if not user:
        raise HTTPException(status_code=401, detail="Your account no longer exists.")
    if not user.get("is_active", 1):
        raise HTTPException(status_code=403, detail="This account has been deactivated.")
    return user


def require_roles(*allowed: str):
    allowed_keys = {normalize_role(role) for role in allowed}

    def dependency(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
        if normalize_role(user.get("role_key") or user.get("role")) not in allowed_keys:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Your role does not allow this action.",
            )
        return user

    return dependency


require_admin = require_roles(config.ROLE_ADMIN)
require_auditor = require_roles(config.ROLE_ADMIN, config.ROLE_AUDITOR)


# --------------------------------------------------------------------------- #
# Demo accounts (idempotent, never overwrites an existing email)
# --------------------------------------------------------------------------- #
DEMO_USERS: tuple = (
    ("Priya Nair", "admin@documind-x.demo", config.ROLE_ADMIN, "DMX-ADM-001"),
    ("Arjun Rao", "auditor@documind-x.demo", config.ROLE_AUDITOR, "DMX-AUD-002"),
    ("Meera Shah", "viewer@documind-x.demo", config.ROLE_VIEWER, "DMX-VIEW-003"),
)


def seed_demo_users() -> List[str]:
    created: List[str] = []
    for full_name, email, role, employee_id in DEMO_USERS:
        if find_user_by_email(email):
            continue
        try:
            create_user(
                full_name=full_name,
                email=email,
                password=config.DEMO_PASSWORD,
                role=role,
                employee_id=employee_id,
                bank_name="DocuMind-X Demo Bank",
            )
            created.append(email)
        except ValueError:
            continue
    return created
