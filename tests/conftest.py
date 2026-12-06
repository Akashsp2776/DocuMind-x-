"""Pytest fixtures: every test run uses an isolated SQLite database and upload dir."""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

_TMP = Path(tempfile.mkdtemp(prefix="documind-tests-"))
os.environ.setdefault("DATABASE_PATH", str(_TMP / "documind.db"))
os.environ.setdefault("UPLOAD_DIR", str(_TMP / "uploads"))
os.environ.setdefault("SAMPLE_DIR", str(_TMP / "samples"))
os.environ.setdefault("BACKUP_DIR", str(_TMP / "backups"))
os.environ.setdefault("JWT_SECRET_KEY", "test-secret-key-not-for-production")
os.environ.pop("GEMINI_API_KEY", None)


@pytest.fixture(scope="session")
def client():
    from fastapi.testclient import TestClient

    import seed_demo
    import main

    seed_demo.main()
    with TestClient(main.app) as test_client:
        yield test_client


@pytest.fixture(scope="session")
def admin_headers(client):
    response = client.post(
        "/api/auth/login",
        json={"email": "admin@documind-x.demo", "password": "DocuMind@2026"},
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture(scope="session")
def auditor_headers(client):
    response = client.post(
        "/api/auth/login",
        json={"email": "auditor@documind-x.demo", "password": "DocuMind@2026"},
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture(scope="session")
def viewer_headers(client):
    response = client.post(
        "/api/auth/login",
        json={"email": "viewer@documind-x.demo", "password": "DocuMind@2026"},
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}
