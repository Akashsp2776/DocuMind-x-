import os
import sqlite3
import hashlib
import secrets
import json
from datetime import datetime, timezone, timedelta
from typing import Optional, Dict, List, Any

import jwt

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "documind.db")
SECRET_KEY = os.environ.get("DOCUMIND_JWT_SECRET", "documind-dev-secret-change-in-production")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_HOURS = 24


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                employee_id TEXT UNIQUE NOT NULL,
                email TEXT UNIQUE NOT NULL,
                bank_name TEXT NOT NULL,
                role TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS audit_logs (
                id TEXT PRIMARY KEY,
                timestamp TEXT NOT NULL,
                user_name TEXT NOT NULL,
                employee_id TEXT NOT NULL,
                bank_name TEXT NOT NULL,
                user_role TEXT NOT NULL,
                file_name TEXT NOT NULL,
                mode TEXT NOT NULL,
                findings_count INTEGER NOT NULL,
                high_risk_count INTEGER NOT NULL,
                leakage_inr REAL NOT NULL,
                langgraph_trace TEXT NOT NULL
            )
            """
        )
        conn.commit()

        count = cur.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"]
        if count == 0:
            now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            seed_users = [
                {
                    "full_name": "Neha J M",
                    "employee_id": "KFB-CMP-104",
                    "email": "compliance@karnatakafinserve.in",
                    "bank_name": "Karnataka FinServe Bank Ltd.",
                    "role": "Chief Compliance Officer",
                    "password": "BankAudit@2026",
                },
                {
                    "full_name": "Mohit Sai Kishan G",
                    "employee_id": "KFB-PRC-209",
                    "email": "procurement@karnatakafinserve.in",
                    "bank_name": "Karnataka FinServe Bank Ltd.",
                    "role": "Procurement & Billing Auditor",
                    "password": "BankAudit@2026",
                },
            ]
            for u in seed_users:
                register_user(
                    full_name=u["full_name"],
                    employee_id=u["employee_id"],
                    email=u["email"],
                    bank_name=u["bank_name"],
                    role=u["role"],
                    password=u["password"],
                    created_at=now,
                    conn=conn,
                )
    finally:
        conn.close()


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 200_000)
    return f"pbkdf2_sha256$200000${salt}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, rounds, salt, digest = stored.split("$")
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), int(rounds))
        return secrets.compare_digest(dk.hex(), digest)
    except Exception:
        return False


def create_access_token(user: Dict[str, Any]) -> str:
    now = datetime.now(timezone.utc)
    exp = now + timedelta(hours=ACCESS_TOKEN_EXPIRE_HOURS)
    payload = {
        "sub": str(user["id"]),
        "employee_id": user["employee_id"],
        "email": user["email"],
        "full_name": user["full_name"],
        "bank_name": user["bank_name"],
        "role": user["role"],
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def decode_token(token: str) -> Optional[Dict[str, Any]]:
    try:
        return jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except Exception:
        return None


def _row_to_user(row) -> Dict[str, Any]:
    return {
        "id": row["id"],
        "full_name": row["full_name"],
        "employee_id": row["employee_id"],
        "email": row["email"],
        "bank_name": row["bank_name"],
        "role": row["role"],
        "created_at": row["created_at"],
    }


def register_user(full_name, employee_id, email, bank_name, role, password, created_at=None, conn=None):
    own_conn = False
    if conn is None:
        conn = get_conn()
        own_conn = True
    try:
        cur = conn.cursor()
        pw_hash = hash_password(password)
        ts = created_at or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        cur.execute(
            """
            INSERT INTO users (full_name, employee_id, email, bank_name, role, password_hash, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (full_name, employee_id, email, bank_name, role, pw_hash, ts),
        )
        conn.commit()
        row = cur.execute("SELECT * FROM users WHERE employee_id = ?", (employee_id,)).fetchone()
        return {"user": _row_to_user(row), "token": create_access_token(_row_to_user(row))}
    except sqlite3.IntegrityError as exc:
        raise ValueError("Email or Employee ID already registered")
    finally:
        if own_conn:
            conn.close()


def authenticate_user(identifier: str, password: str) -> Optional[Dict[str, Any]]:
    conn = get_conn()
    try:
        cur = conn.cursor()
        row = cur.execute(
            "SELECT * FROM users WHERE email = ? OR employee_id = ?",
            (identifier, identifier),
        ).fetchone()
        if not row:
            return None
        if not verify_password(password, row["password_hash"]):
            return None
        user = _row_to_user(row)
        return {"user": user, "token": create_access_token(user)}
    finally:
        conn.close()


def insert_audit_log(entry: Dict[str, Any], conn=None) -> str:
    own_conn = False
    if conn is None:
        conn = get_conn()
        own_conn = True
    try:
        cur = conn.cursor()
        log_id = entry["id"]
        cur.execute(
            """
            INSERT INTO audit_logs (id, timestamp, user_name, employee_id, bank_name, user_role,
                                    file_name, mode, findings_count, high_risk_count, leakage_inr, langgraph_trace)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                log_id,
                entry["timestamp"],
                entry["user_name"],
                entry.get("employee_id", ""),
                entry.get("bank_name", ""),
                entry["user_role"],
                entry["file_name"],
                entry["mode"],
                entry["findings_count"],
                entry["high_risk_count"],
                entry["leakage_inr"],
                json.dumps(entry.get("langgraph_trace", [])),
            ),
        )
        conn.commit()
        return log_id
    finally:
        if own_conn:
            conn.close()


def get_audit_logs() -> List[Dict[str, Any]]:
    import json

    conn = get_conn()
    try:
        cur = conn.cursor()
        rows = cur.execute(
            "SELECT * FROM audit_logs ORDER BY timestamp DESC"
        ).fetchall()
        result = []
        for row in rows:
            result.append(
                {
                    "id": row["id"],
                    "timestamp": row["timestamp"],
                    "user_name": row["user_name"],
                    "employee_id": row["employee_id"],
                    "bank_name": row["bank_name"],
                    "user_role": row["user_role"],
                    "file_name": row["file_name"],
                    "mode": row["mode"],
                    "findings_count": row["findings_count"],
                    "high_risk_count": row["high_risk_count"],
                    "leakage_inr": row["leakage_inr"],
                    "langgraph_trace": json.loads(row["langgraph_trace"] or "[]"),
                }
            )
        return result
    finally:
        conn.close()
