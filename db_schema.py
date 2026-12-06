"""Safe, additive schema extension for DocuMind-X.

Creates documents, audit_findings, compliance_policies and invoice_reconciliations
tables and seeds the compliance policy playbook. Existing tables (users, audit_logs)
and their rows are never touched. Runs automatically at backend startup.
"""
import json
import sqlite3
from datetime import datetime, timezone

from auth import get_conn, DB_PATH


def _backup() -> str:
    ts = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    path = f"{DB_PATH}.backup-{ts}"
    src = sqlite3.connect(DB_PATH)
    dst = sqlite3.connect(path)
    with dst:
        src.backup(dst)
    src.close()
    dst.close()
    return path


def _table_columns(conn: sqlite3.Connection, table: str) -> list:
    return [row["name"] for row in conn.execute(f"PRAGMA table_info({table})")]


def _add_column_if_missing(conn: sqlite3.Connection, table: str, column: str, ddl: str) -> None:
    if column not in _table_columns(conn, table):
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {ddl}")


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


SEED_POLICIES = [
    {
        "policy_code": "RBI-DL-001",
        "policy_name": "RBI Data Localization Mandate",
        "category": "Data Residency",
        "policy_description": (
            "All customer PII and financial data must reside strictly on servers located in India. "
            "Offshore storage, replication, or mirroring (e.g. Singapore, Frankfurt) is HIGH RISK."
        ),
        "required_clause": "Data localization / data residency clause restricting storage to India",
        "risk_weight": 40,
        "is_active": 1,
    },
    {
        "policy_code": "LC-002",
        "policy_name": "Liability Cap Floor",
        "category": "Liability",
        "policy_description": (
            "Vendor liability cannot be capped below 100% of annual contract value. "
            "Any cap lower than 100% of annual contract value is HIGH RISK."
        ),
        "required_clause": "Liability clause with cap >= 100% of annual contract value",
        "risk_weight": 35,
        "is_active": 1,
    },
    {
        "policy_code": "AR-003",
        "policy_name": "Auto-Renewal Notice Period",
        "category": "Term & Renewal",
        "policy_description": (
            "Contracts must require at least 60 days prior written notice for auto-renewal. "
            "Notice periods shorter than 60 days are MEDIUM RISK."
        ),
        "required_clause": "Auto-renewal clause with >= 60 days notice",
        "risk_weight": 15,
        "is_active": 1,
    },
    {
        "policy_code": "RC-004",
        "policy_name": "Approved MSA Rate Card",
        "category": "Billing",
        "policy_description": (
            "Senior Cloud Architect INR 4,500/hr (max 40 hrs/month); Security Compliance Audit "
            "INR 85,000 flat fee; API Integration Setup INR 1,20,000 one-time fee."
        ),
        "required_clause": "Fees strictly per Approved MSA Rate Card (Annexure A)",
        "risk_weight": 10,
        "is_active": 1,
    },
]


def init_schema() -> None:
    backup_path = _backup()
    print(f"[db_schema] backup written: {backup_path}")

    conn = get_conn()
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS documents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                document_name TEXT NOT NULL,
                original_filename TEXT NOT NULL,
                document_type TEXT NOT NULL DEFAULT 'contract',
                file_path TEXT,
                file_size INTEGER,
                upload_status TEXT NOT NULL DEFAULT 'uploaded',
                processing_status TEXT NOT NULL DEFAULT 'pending',
                overall_risk_score REAL NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS audit_findings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                document_id INTEGER NOT NULL,
                policy_id TEXT,
                finding_title TEXT NOT NULL,
                finding_description TEXT NOT NULL,
                severity TEXT NOT NULL,
                risk_score REAL NOT NULL DEFAULT 0,
                page_number INTEGER,
                evidence_text TEXT,
                recommendation TEXT,
                status TEXT NOT NULL DEFAULT 'open',
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS compliance_policies (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                policy_code TEXT UNIQUE NOT NULL,
                policy_name TEXT NOT NULL,
                category TEXT NOT NULL,
                policy_description TEXT NOT NULL,
                required_clause TEXT,
                risk_weight REAL NOT NULL DEFAULT 0,
                is_active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS invoice_reconciliations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                document_id INTEGER NOT NULL,
                contract_reference TEXT,
                line_item TEXT NOT NULL,
                contractual_amount REAL NOT NULL DEFAULT 0,
                invoiced_amount REAL NOT NULL DEFAULT 0,
                difference_amount REAL NOT NULL DEFAULT 0,
                reconciliation_status TEXT NOT NULL DEFAULT 'pending',
                notes TEXT,
                created_at TEXT NOT NULL
            )
            """
        )

        # Light extension of the existing audit_logs table (additive only).
        _add_column_if_missing(conn, "audit_logs", "user_id", "user_id INTEGER")
        _add_column_if_missing(conn, "audit_logs", "document_id", "document_id INTEGER")

        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_findings_document ON audit_findings(document_id)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_reconciliation_document ON invoice_reconciliations(document_id)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_documents_user ON documents(user_id)"
        )

        now = _now()
        for policy in SEED_POLICIES:
            conn.execute(
                """
                INSERT INTO compliance_policies
                    (policy_code, policy_name, category, policy_description, required_clause, risk_weight, is_active, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(policy_code) DO UPDATE SET
                    policy_name = excluded.policy_name,
                    policy_description = excluded.policy_description,
                    is_active = 1
                """,
                (
                    policy["policy_code"],
                    policy["policy_name"],
                    policy["category"],
                    policy["policy_description"],
                    policy["required_clause"],
                    policy["risk_weight"],
                    policy["is_active"],
                    now,
                ),
            )

        conn.commit()
    finally:
        conn.close()
    print("[db_schema] schema ready")


def log_action(user_id, action: str, description: str, document_id=None) -> None:
    conn = get_conn()
    try:
        conn.execute(
            "INSERT INTO audit_logs (id, timestamp, user_name, employee_id, bank_name, user_role, "
            "file_name, mode, findings_count, high_risk_count, leakage_inr, langgraph_trace, user_id, document_id) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                f"evt-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S%f')}",
                _now(),
                "system",
                "",
                "",
                "system",
                "-",
                "activity",
                0,
                0,
                0,
                json.dumps([]),
                user_id,
                document_id,
            ),
        )
        conn.commit()
    finally:
        conn.close()


def log_action(user_id, action: str, description: str, document_id=None) -> None:
    conn = get_conn()
    try:
        conn.execute(
            "INSERT INTO audit_logs (id, timestamp, user_name, employee_id, bank_name, user_role, "
            "file_name, mode, findings_count, high_risk_count, leakage_inr, langgraph_trace, user_id, document_id) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                f"evt-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S%f')}",
                _now(),
                "system",
                "",
                "",
                "system",
                "-",
                "activity",
                0,
                0,
                0,
                json.dumps([]),
                user_id,
                document_id,
            ),
        )
        conn.commit()
    finally:
        conn.close()
