"""SQLite persistence layer for DocuMind-X.

Responsibilities:
  * open connections with foreign keys enabled and sane timeouts
  * create the schema on first run
  * apply *safe additive* migrations to an existing database (never drop data)
  * take a timestamped backup before any migration
  * seed compliance policies and report database health

All writes go through short transactions so a crash cannot leave a half-written
audit behind.
"""

from __future__ import annotations

import json
import shutil
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple

import config

SCHEMA_VERSION = 2
_lock = threading.RLock()
_ready = False

TABLES = (
    "users",
    "documents",
    "audit_findings",
    "compliance_policies",
    "invoice_reconciliations",
    "audit_logs",
)


def utc_now() -> str:
    """ISO-8601 UTC timestamp used for every created_at/updated_at column."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


# --------------------------------------------------------------------------- #
# Connections and query helpers
# --------------------------------------------------------------------------- #
def get_conn() -> sqlite3.Connection:
    config.ensure_dirs()
    conn = sqlite3.connect(str(config.DB_PATH), timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 10000")
    return conn


def query_all(sql: str, params: Sequence[Any] = ()) -> List[Dict[str, Any]]:
    conn = get_conn()
    try:
        return [dict(row) for row in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()


def query_one(sql: str, params: Sequence[Any] = ()) -> Optional[Dict[str, Any]]:
    conn = get_conn()
    try:
        row = conn.execute(sql, params).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def execute(sql: str, params: Sequence[Any] = ()) -> int:
    """Run a single statement inside a transaction and return lastrowid."""
    conn = get_conn()
    try:
        with conn:
            cursor = conn.execute(sql, params)
            return int(cursor.lastrowid or 0)
    finally:
        conn.close()


def execute_many(sql: str, rows: Sequence[Sequence[Any]]) -> None:
    if not rows:
        return
    conn = get_conn()
    try:
        with conn:
            conn.executemany(sql, rows)
    finally:
        conn.close()


def scalar(sql: str, params: Sequence[Any] = (), default: Any = 0) -> Any:
    conn = get_conn()
    try:
        row = conn.execute(sql, params).fetchone()
        if row is None or row[0] is None:
            return default
        return row[0]
    finally:
        conn.close()


# --------------------------------------------------------------------------- #
# Schema
# --------------------------------------------------------------------------- #
SCHEMA_DDL: Tuple[str, ...] = (
    """
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        full_name TEXT NOT NULL,
        employee_id TEXT UNIQUE NOT NULL,
        email TEXT UNIQUE NOT NULL,
        bank_name TEXT NOT NULL,
        role TEXT NOT NULL,
        role_key TEXT NOT NULL DEFAULT 'Auditor',
        password_hash TEXT NOT NULL,
        is_active INTEGER NOT NULL DEFAULT 1,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS documents (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
        document_name TEXT NOT NULL,
        original_filename TEXT NOT NULL,
        document_type TEXT NOT NULL DEFAULT 'contract',
        category TEXT NOT NULL DEFAULT 'Other financial documents',
        file_path TEXT,
        file_size INTEGER,
        page_count INTEGER NOT NULL DEFAULT 0,
        upload_status TEXT NOT NULL DEFAULT 'uploaded',
        processing_status TEXT NOT NULL DEFAULT 'pending',
        overall_risk_score REAL NOT NULL DEFAULT 0,
        summary TEXT,
        engine TEXT,
        audited_at TEXT,
        audited_by INTEGER,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS audit_findings (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
        policy_id TEXT,
        policy_name TEXT,
        policy_category TEXT,
        finding_title TEXT NOT NULL,
        finding_description TEXT NOT NULL,
        severity TEXT NOT NULL,
        risk_score REAL NOT NULL DEFAULT 0,
        page_number INTEGER,
        evidence_text TEXT,
        recommendation TEXT,
        corrective_clause TEXT,
        confidence TEXT,
        needs_verification INTEGER NOT NULL DEFAULT 0,
        status TEXT NOT NULL DEFAULT 'open',
        created_at TEXT NOT NULL
    )
    """,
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
        keywords TEXT,
        is_sample INTEGER NOT NULL DEFAULT 1,
        created_by INTEGER,
        created_at TEXT NOT NULL,
        updated_at TEXT
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS invoice_reconciliations (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
        contract_reference TEXT,
        line_item TEXT NOT NULL,
        quantity REAL,
        unit_rate REAL,
        contractual_amount REAL NOT NULL DEFAULT 0,
        invoiced_amount REAL NOT NULL DEFAULT 0,
        difference_amount REAL NOT NULL DEFAULT 0,
        reconciliation_status TEXT NOT NULL DEFAULT 'pending',
        explanation TEXT,
        notes TEXT,
        created_at TEXT NOT NULL
    )
    """,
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
        findings_count INTEGER NOT NULL DEFAULT 0,
        high_risk_count INTEGER NOT NULL DEFAULT 0,
        leakage_inr REAL NOT NULL DEFAULT 0,
        langgraph_trace TEXT NOT NULL DEFAULT '',
        user_id INTEGER,
        document_id INTEGER,
        action TEXT,
        description TEXT,
        details TEXT
    )
    """,
)

INDEX_DDL: Tuple[str, ...] = (
    "CREATE INDEX IF NOT EXISTS idx_documents_user ON documents(user_id)",
    "CREATE INDEX IF NOT EXISTS idx_documents_status ON documents(processing_status)",
    "CREATE INDEX IF NOT EXISTS idx_documents_created ON documents(created_at)",
    "CREATE INDEX IF NOT EXISTS idx_findings_document ON audit_findings(document_id)",
    "CREATE INDEX IF NOT EXISTS idx_findings_severity ON audit_findings(severity)",
    "CREATE INDEX IF NOT EXISTS idx_reconciliation_document ON invoice_reconciliations(document_id)",
    "CREATE INDEX IF NOT EXISTS idx_audit_logs_timestamp ON audit_logs(timestamp)",
    "CREATE UNIQUE INDEX IF NOT EXISTS idx_policies_code ON compliance_policies(policy_code)",
)

# Additive migrations: (column, DDL type/default). Existing rows are preserved.
MIGRATIONS: Dict[str, Tuple[Tuple[str, str], ...]] = {
    "users": (
        ("role_key", "TEXT"),
        ("is_active", "INTEGER NOT NULL DEFAULT 1"),
        ("updated_at", "TEXT"),
    ),
    "documents": (
        ("category", "TEXT NOT NULL DEFAULT 'Other financial documents'"),
        ("page_count", "INTEGER NOT NULL DEFAULT 0"),
        ("summary", "TEXT"),
        ("engine", "TEXT"),
        ("audited_at", "TEXT"),
        ("audited_by", "INTEGER"),
    ),
    "audit_findings": (
        ("policy_name", "TEXT"),
        ("policy_category", "TEXT"),
        ("corrective_clause", "TEXT"),
        ("confidence", "TEXT"),
        ("needs_verification", "INTEGER NOT NULL DEFAULT 0"),
    ),
    "compliance_policies": (
        ("keywords", "TEXT"),
        ("is_sample", "INTEGER NOT NULL DEFAULT 1"),
        ("created_by", "INTEGER"),
        ("updated_at", "TEXT"),
    ),
    "invoice_reconciliations": (
        ("quantity", "REAL"),
        ("unit_rate", "REAL"),
        ("explanation", "TEXT"),
    ),
    "audit_logs": (
        ("user_id", "INTEGER"),
        ("document_id", "INTEGER"),
        ("action", "TEXT"),
        ("description", "TEXT"),
        ("details", "TEXT"),
    ),
}

DEFAULT_POLICIES: Tuple[Dict[str, Any], ...] = (
    {
        "policy_code": "RBI-DL-001",
        "policy_name": "Data Localization & Confidentiality",
        "category": "Data Protection",
        "policy_description": (
            "Payment system data, cardholder data and customer records must be stored and "
            "processed only within India. Cross-border mirroring requires prior written "
            "approval and regulatory reporting."
        ),
        "required_clause": (
            "The Vendor shall store, process and mirror all Cardholder Data, customer records "
            "and transaction logs exclusively within India. Any cross-border transfer requires "
            "the Bank's prior written approval and applicable RBI reporting."
        ),
        "risk_weight": 9.0,
        "keywords": (
            "data localization, offshore, singapore, frankfurt, mirroring, cross-border, "
            "cloud region, data residency, outside india, overseas, storage location"
        ),
    },
    {
        "policy_code": "LC-002",
        "policy_name": "Liability Cap & Indemnity",
        "category": "Liability",
        "policy_description": (
            "Vendor liability for breach, negligence or data loss must not be capped below the "
            "total contract value, and indemnity must survive termination."
        ),
        "required_clause": (
            "The Vendor's aggregate liability shall not be limited to fees paid in the preceding "
            "three months and shall include direct losses, regulatory penalties and costs of "
            "remediation. Indemnity obligations survive termination."
        ),
        "risk_weight": 8.0,
        "keywords": (
            "liability, limitation of liability, aggregate liability, cap, indemnity, "
            "indemnify, hold harmless, consequential damages, three months, fees paid"
        ),
    },
    {
        "policy_code": "AR-003",
        "policy_name": "Auto-Renewal & Termination Notice",
        "category": "Termination",
        "policy_description": (
            "Auto-renewal is permitted only with at least 60 days written termination notice and "
            "no termination penalty for convenience."
        ),
        "required_clause": (
            "Either party may terminate this Agreement for convenience with sixty (60) days prior "
            "written notice. Auto-renewal shall not exceed twelve (12) months without the Bank's "
            "written consent."
        ),
        "risk_weight": 6.0,
        "keywords": (
            "auto-renewal, automatically renew, renewal term, termination notice, thirty days, "
            "45 days, notice period, termination for convenience, lock-in"
        ),
    },
    {
        "policy_code": "RC-004",
        "policy_name": "Approved Rate Card & Billing",
        "category": "Billing",
        "policy_description": (
            "Invoices must match the approved MSA rate card. Additional, duplicated or "
            "unapproved charges require written change-order approval."
        ),
        "required_clause": (
            "All fees shall be strictly in accordance with Annexure A (Rate Card). No additional "
            "charges shall be invoiced without a signed change order."
        ),
        "risk_weight": 8.0,
        "keywords": (
            "rate card, annexure a, invoice, billing, additional charge, professional services, "
            "change order, fees, overbilling, duplicate"
        ),
    },
    {
        "policy_code": "CONF-005",
        "policy_name": "Confidentiality & Non-Disclosure",
        "category": "Confidentiality",
        "policy_description": (
            "Confidential information must be protected for at least five years after termination "
            "with defined exceptions and breach notification duties."
        ),
        "required_clause": (
            "The Vendor shall protect Confidential Information using industry standard controls, "
            "notify the Bank of any breach within 24 hours and maintain confidentiality for five "
            "(5) years following termination."
        ),
        "risk_weight": 7.0,
        "keywords": (
            "confidentiality, confidential information, non-disclosure, nda, breach notification, "
            "trade secret, proprietary information"
        ),
    },
    {
        "policy_code": "DPDP-006",
        "policy_name": "Data Protection & Privacy Obligations",
        "category": "Data Protection",
        "policy_description": (
            "Personal data must be processed lawfully with consent, purpose limitation, "
            "retention limits and breach reporting aligned to the DPDP Act 2023."
        ),
        "required_clause": (
            "The Vendor shall process Personal Data solely for the purposes of this Agreement, "
            "implement reasonable security safeguards, report personal data breaches without "
            "undue delay and delete or return data on termination."
        ),
        "risk_weight": 8.0,
        "keywords": (
            "personal data, data protection, privacy, dpdp, consent, data subject, "
            "data breach, delete or return, purpose limitation"
        ),
    },
    {
        "policy_code": "RET-007",
        "policy_name": "Record Retention & Audit Rights",
        "category": "Records",
        "policy_description": (
            "Contract and transaction records must be retained for the regulatory period and be "
            "available for inspection by the Bank and its regulators."
        ),
        "required_clause": (
            "The Vendor shall retain all records relating to the Services for a period of eight "
            "(8) years and shall permit the Bank, its auditors and regulators to inspect such "
            "records on reasonable notice."
        ),
        "risk_weight": 5.0,
        "keywords": (
            "record retention, retain records, audit rights, inspection, regulators, "
            "books of account, eight years"
        ),
    },
    {
        "policy_code": "REG-008",
        "policy_name": "Regulatory Compliance & Subcontracting",
        "category": "Regulatory",
        "policy_description": (
            "The Vendor must comply with applicable BFSI regulation, disclose subcontractors and "
            "flow down obligations to them."
        ),
        "required_clause": (
            "The Vendor shall comply with all applicable laws and regulations, obtain the Bank's "
            "written consent before subcontracting material services and flow down these "
            "obligations to its subcontractors."
        ),
        "risk_weight": 7.0,
        "keywords": (
            "regulatory compliance, applicable law, subcontractor, sub-contract, flow down, "
            "rbi, sebi, compliance, statutory"
        ),
    },
    {
        "policy_code": "BILL-009",
        "policy_name": "Unauthorized Billing & Duplicate Invoicing",
        "category": "Billing",
        "policy_description": (
            "Charges not supported by the contract, duplicated line items or repeated periods "
            "must be flagged before payment release."
        ),
        "required_clause": (
            "The Vendor shall not invoice any charge that is not expressly authorised by this "
            "Agreement or an approved change order, and shall not submit duplicate invoices for "
            "the same service period."
        ),
        "risk_weight": 8.0,
        "keywords": (
            "unauthorized charge, additional service fee, duplicate invoice, repeated billing, "
            "billing error, overcharge, credit note, reconciliation"
        ),
    },
)


# --------------------------------------------------------------------------- #
# Migration / initialisation helpers
# --------------------------------------------------------------------------- #
def _table_exists(conn: sqlite3.Connection, table: str) -> bool:
    row = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table,)
    ).fetchone()
    return row is not None


def _columns(conn: sqlite3.Connection, table: str) -> set:
    if not _table_exists(conn, table):
        return set()
    return {row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}


def pending_migrations() -> List[str]:
    """Return human readable list of schema changes still required."""
    if not config.DB_PATH.exists() or config.DB_PATH.stat().st_size == 0:
        return []
    needed: List[str] = []
    conn = get_conn()
    try:
        for table, columns in MIGRATIONS.items():
            existing = _columns(conn, table)
            if not existing:
                needed.append(f"create:{table}")
                continue
            for name, _ddl in columns:
                if name not in existing:
                    needed.append(f"{table}.{name}")
    finally:
        conn.close()
    return needed


def backup_database(reason: str = "manual") -> Optional[str]:
    """Copy the live database before a migration; keep the ten most recent backups."""
    if not config.DB_PATH.exists() or config.DB_PATH.stat().st_size == 0:
        return None
    config.BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    target = config.BACKUP_DIR / f"documind.db.backup-{stamp}-{reason}.db"
    shutil.copy2(config.DB_PATH, target)
    backups = sorted(
        config.BACKUP_DIR.glob("documind.db.backup-*"), key=lambda p: p.stat().st_mtime
    )
    for old in backups[:-10]:
        try:
            old.unlink()
        except OSError:
            pass
    return str(target)


def _seed_policies(conn: sqlite3.Connection) -> None:
    now = utc_now()
    for policy in DEFAULT_POLICIES:
        conn.execute(
            """
            INSERT OR IGNORE INTO compliance_policies
                (policy_code, policy_name, category, policy_description, required_clause,
                 risk_weight, is_active, keywords, is_sample, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, 1, ?, 1, ?, ?)
            """,
            (
                policy["policy_code"],
                policy["policy_name"],
                policy["category"],
                policy["policy_description"],
                policy["required_clause"],
                policy["risk_weight"],
                policy["keywords"],
                now,
                now,
            ),
        )
        # Fill keywords for policies that pre-date the column without touching edits.
        conn.execute(
            """
            UPDATE compliance_policies SET keywords = ?
            WHERE policy_code = ? AND (keywords IS NULL OR TRIM(keywords) = '')
            """,
            (policy["keywords"], policy["policy_code"]),
        )
        conn.execute(
            """
            UPDATE compliance_policies SET updated_at = created_at
            WHERE policy_code = ? AND (updated_at IS NULL OR updated_at = '')
            """,
            (policy["policy_code"],),
        )


def init_db() -> Dict[str, Any]:
    """Create or safely extend the database. Idempotent and safe to call on every boot."""
    global _ready
    with _lock:
        config.ensure_dirs()
        existed = config.DB_PATH.exists() and config.DB_PATH.stat().st_size > 0
        needed = pending_migrations() if existed else []
        backup_path = backup_database("pre-migration") if needed else None

        conn = get_conn()
        try:
            conn.execute("PRAGMA journal_mode = WAL")
            for ddl in SCHEMA_DDL:
                conn.execute(ddl)

            for table, columns in MIGRATIONS.items():
                existing = _columns(conn, table)
                for name, ddl in columns:
                    if name not in existing:
                        conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}")

            for index in INDEX_DDL:
                conn.execute(index)

            # Backfill new columns from legacy values (never overwrites user data).
            conn.execute(
                """
                UPDATE users SET role_key = CASE
                    WHEN role_key IS NOT NULL AND TRIM(role_key) <> '' THEN role_key
                    WHEN LOWER(role) LIKE '%admin%' OR LOWER(role) LIKE '%compliance%'
                         OR LOWER(role) LIKE '%chief%' THEN 'Admin'
                    WHEN LOWER(role) LIKE '%viewer%' OR LOWER(role) LIKE '%read%' THEN 'Viewer'
                    ELSE 'Auditor' END
                """
            )
            conn.execute(
                "UPDATE users SET is_active = 1 WHERE is_active IS NULL"
            )
            conn.execute(
                "UPDATE users SET updated_at = created_at WHERE updated_at IS NULL OR updated_at = ''"
            )
            conn.execute(
                """
                UPDATE documents SET category = CASE
                    WHEN category IS NOT NULL AND TRIM(category) <> '' THEN category
                    WHEN document_type = 'invoice' THEN 'Invoices'
                    ELSE 'Contracts' END
                """
            )
            conn.commit()

            _seed_policies(conn)
            conn.commit()
            conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
            conn.commit()
        finally:
            conn.close()

        _ready = True
        return {
            "database": str(config.DB_PATH),
            "existed": existed,
            "applied_migrations": needed,
            "backup": backup_path,
            "schema_version": SCHEMA_VERSION,
        }


def is_ready() -> bool:
    return _ready


# --------------------------------------------------------------------------- #
# Audit trail
# --------------------------------------------------------------------------- #
def log_audit(
    user: Optional[Dict[str, Any]],
    action: str,
    description: str,
    document_id: Optional[int] = None,
    details: Optional[Dict[str, Any]] = None,
    legacy: Optional[Dict[str, Any]] = None,
) -> str:
    """Append an entry to audit_logs, filling the legacy columns too."""
    log_id = uuid.uuid4().hex
    legacy = legacy or {}
    user = user or {}
    payload = json.dumps(details, default=str) if details else None
    execute(
        """
        INSERT INTO audit_logs
            (id, timestamp, user_name, employee_id, bank_name, user_role, file_name, mode,
             findings_count, high_risk_count, leakage_inr, langgraph_trace,
             user_id, document_id, action, description, details)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            log_id,
            utc_now(),
            user.get("full_name") or "System",
            user.get("employee_id") or "",
            user.get("bank_name") or "",
            user.get("role") or user.get("role_key") or "",
            legacy.get("file_name", ""),
            legacy.get("mode", ""),
            int(legacy.get("findings_count", 0) or 0),
            int(legacy.get("high_risk_count", 0) or 0),
            float(legacy.get("leakage_inr", 0) or 0),
            legacy.get("langgraph_trace", ""),
            user.get("id"),
            document_id,
            action,
            description,
            payload,
        ),
    )
    return log_id


def db_health() -> Dict[str, Any]:
    """Health snapshot used by /api/health/database and the admin panel."""
    conn = get_conn()
    try:
        integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        counts = {table: conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] for table in TABLES}
    finally:
        conn.close()

    size = config.DB_PATH.stat().st_size if config.DB_PATH.exists() else 0
    backups = (
        sorted(config.BACKUP_DIR.glob("documind.db.backup-*"), key=lambda p: p.stat().st_mtime)
        if config.BACKUP_DIR.exists()
        else []
    )
    return {
        "status": "ok" if integrity == "ok" else "error",
        "integrity_check": integrity,
        "path": str(config.DB_PATH),
        "size_bytes": size,
        "schema_version": version,
        "tables": counts,
        "last_backup": str(backups[-1]) if backups else None,
        "initialised": _ready,
    }
