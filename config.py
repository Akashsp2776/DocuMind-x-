"""Central configuration for DocuMind-X.

Values are read from the environment (or a local .env file that is never committed).
The module never crashes when an optional value such as GEMINI_API_KEY is missing:
callers can inspect ``gemini_configured`` and surface a clear configuration error.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Dict, List

BASE_DIR = Path(__file__).resolve().parent


def _load_dotenv() -> None:
    """Load KEY=VALUE pairs from .env without overriding real environment values."""
    for candidate in (BASE_DIR / ".env", BASE_DIR / "backend" / ".env"):
        if not candidate.is_file():
            continue
        try:
            for raw in candidate.read_text(encoding="utf-8").splitlines():
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                key = key.strip()
                value = value.strip().strip('"').strip("'")
                if key and key not in os.environ:
                    os.environ[key] = value
        except OSError:
            continue


_load_dotenv()

APP_NAME = "DocuMind-X"
APP_TAGLINE = "Multi-Modal Intelligent Document & Legacy Contract Auditor"
APP_ORGANISATION = "Visionet Talent Quest Techthon 2026 - BFSI + AI Track"
APP_VERSION = "2.0.0"

DB_PATH = Path(os.getenv("DATABASE_PATH", str(BASE_DIR / "documind.db"))).resolve()
UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", str(BASE_DIR / "storage" / "uploads"))).resolve()
BACKUP_DIR = Path(os.getenv("BACKUP_DIR", str(BASE_DIR / "backups"))).resolve()
SAMPLE_DIR = Path(os.getenv("SAMPLE_DIR", str(BASE_DIR / "samples"))).resolve()
STATIC_DIR = Path(os.getenv("STATIC_DIR", str(BASE_DIR / "dist"))).resolve()

JWT_SECRET_KEY = (os.getenv("JWT_SECRET_KEY") or os.getenv("DOCUMIND_JWT_SECRET") or "").strip()
JWT_SECRET_IS_DEFAULT = not JWT_SECRET_KEY
if not JWT_SECRET_KEY:
    # Development fallback only: tokens stay valid across restarts but must be
    # replaced with a real secret before any shared deployment.
    JWT_SECRET_KEY = "documind-x-development-secret-change-before-deploy"
JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("JWT_EXPIRE_MINUTES", "720"))

GEMINI_API_KEY = (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()
GEMINI_FALLBACK_MODELS: List[str] = [
    m.strip()
    for m in os.getenv("GEMINI_FALLBACK_MODELS", "gemini-2.0-flash,gemini-1.5-flash").split(",")
    if m.strip()
]
GEMINI_ENABLED = bool(GEMINI_API_KEY)
GEMINI_TIMEOUT_SECONDS = int(os.getenv("GEMINI_TIMEOUT_SECONDS", "90"))

MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "20"))
MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024
MAX_AUDIT_PAGES = int(os.getenv("MAX_AUDIT_PAGES", "12"))
MAX_IMAGE_PAGES = int(os.getenv("MAX_IMAGE_PAGES", "4"))
ALLOWED_EXTENSIONS = {".pdf"}

DEFAULT_CORS = (
    "http://localhost:5173,http://127.0.0.1:5173,"
    "http://localhost:4173,http://127.0.0.1:4173,"
    "http://localhost:8000,http://127.0.0.1:8000,"
    "http://localhost:8001,http://127.0.0.1:8001"
)
CORS_ORIGINS = [o.strip() for o in os.getenv("CORS_ORIGINS", DEFAULT_CORS).split(",") if o.strip()]

ROLE_ADMIN = "Admin"
ROLE_AUDITOR = "Auditor"
ROLE_VIEWER = "Viewer"
ROLES = (ROLE_ADMIN, ROLE_AUDITOR, ROLE_VIEWER)

DOCUMENT_CATEGORIES = ("Contracts", "Invoices", "Agreements", "Other financial documents")
DOCUMENT_TYPES = ("contract", "invoice")

DEMO_PASSWORD = os.getenv("DEMO_PASSWORD", "DocuMind@2026")
DEMO_MODE = os.getenv("DEMO_MODE", "true").strip().lower() in {"1", "true", "yes"}
DEMO_ACCOUNTS = (
    ("Priya Nair", "admin@documind-x.demo", ROLE_ADMIN, "DMX-ADM-001"),
    ("Arjun Rao", "auditor@documind-x.demo", ROLE_AUDITOR, "DMX-AUD-002"),
    ("Meera Shah", "viewer@documind-x.demo", ROLE_VIEWER, "DMX-VIEW-003"),
)


def ensure_dirs() -> None:
    """Create every runtime directory the application writes to."""
    for directory in (DB_PATH.parent, UPLOAD_DIR, BACKUP_DIR, SAMPLE_DIR):
        directory.mkdir(parents=True, exist_ok=True)


def config_status() -> Dict[str, object]:
    """Non-secret configuration snapshot for the health endpoint and UI banners."""
    return {
        "gemini_configured": GEMINI_ENABLED,
        "gemini_model": GEMINI_MODEL,
        "jwt_secret_is_default": JWT_SECRET_IS_DEFAULT,
        "database_path": str(DB_PATH),
        "upload_dir": str(UPLOAD_DIR),
        "max_upload_mb": MAX_UPLOAD_MB,
    }
