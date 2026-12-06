"""End-to-end backend tests for DocuMind-X.

Run with:  python -m pytest tests -q
Every test uses an isolated temporary SQLite database (see conftest.py).
"""

from __future__ import annotations

import io

import fitz


def _pdf_bytes(text: str = "SERVICE AGREEMENT\n\nClause 1. Payment due within 30 days.") -> bytes:
    document = fitz.open()
    page = document.new_page()
    page.insert_text((60, 90), text, fontsize=11)
    buffer = io.BytesIO()
    document.save(buffer)
    document.close()
    return buffer.getvalue()


# --------------------------------------------------------------------------- #
# System health
# --------------------------------------------------------------------------- #
def test_health_and_database_health(client):
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    database = client.get("/api/health/database")
    assert database.status_code == 200
    body = database.json()
    assert body["status"] == "ok"
    assert body["integrity_check"] == "ok"
    assert body["initialised"] is True
    assert body["writable"] is True
    assert body["tables"]["users"] >= 3
    assert body["tables"]["documents"] >= 2
    assert body["tables"]["compliance_policies"] >= 4


# --------------------------------------------------------------------------- #
# Authentication and RBAC
# --------------------------------------------------------------------------- #
def test_login_returns_token_user_and_permissions(client):
    response = client.post(
        "/api/auth/login",
        json={"email": "auditor@documind-x.demo", "password": "DocuMind@2026"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["access_token"]
    assert body["user"]["role_key"] == "Auditor"
    assert body["permissions"]["can_run_audits"] is True
    assert body["permissions"]["can_manage_users"] is False
    assert "password" not in body["user"] and "password_hash" not in body["user"]


def test_login_accepts_identifier_payload(client):
    """The sign-in form posts {identifier, password}; this contract must keep working."""
    response = client.post(
        "/api/auth/login",
        json={"identifier": "auditor@documind-x.demo", "password": "DocuMind@2026"},
    )
    assert response.status_code == 200
    assert response.json()["access_token"]

    missing = client.post("/api/auth/login", json={"password": "DocuMind@2026"})
    assert missing.status_code == 422


def test_invalid_credentials_rejected(client):
    response = client.post("/api/auth/login", json={"email": "auditor@documind-x.demo", "password": "wrong-password"})
    assert response.status_code == 401


def test_protected_endpoints_require_token(client):
    assert client.get("/api/documents").status_code == 401
    assert client.get("/api/dashboard/stats").status_code == 401


def test_registration_never_creates_admin(client):
    response = client.post(
        "/api/auth/register",
        json={
            "full_name": "Escalation Attempt",
            "email": "escalation@example.com",
            "password": "StrongPass@123",
            "role": "Admin",
        },
    )
    assert response.status_code == 201
    assert response.json()["user"]["role_key"] == "Auditor"


def test_viewer_cannot_upload_or_manage_policies(client, viewer_headers):
    upload = client.post(
        "/api/documents/upload",
        headers=viewer_headers,
        files={"file": ("blocked.pdf", _pdf_bytes(), "application/pdf")},
    )
    assert upload.status_code == 403

    policy = client.post(
        "/api/policies",
        headers=viewer_headers,
        json={"policy_name": "Should fail", "required_clause": "n/a"},
    )
    assert policy.status_code == 403


def test_admin_only_user_management(client, auditor_headers, admin_headers):
    assert client.get("/api/auth/users", headers=auditor_headers).status_code == 403
    users = client.get("/api/auth/users", headers=admin_headers)
    assert users.status_code == 200
    assert len(users.json()["users"]) >= 3


# --------------------------------------------------------------------------- #
# Documents
# --------------------------------------------------------------------------- #
def test_upload_validate_and_delete_document(client, auditor_headers):
    bad = client.post(
        "/api/documents/upload",
        headers=auditor_headers,
        files={"file": ("notes.txt", b"not a pdf", "text/plain")},
    )
    assert bad.status_code == 400

    created = client.post(
        "/api/documents/upload",
        headers=auditor_headers,
        files={"file": ("vendor-msa.pdf", _pdf_bytes(), "application/pdf")},
        data={"document_name": "Vendor MSA", "category": "Contracts", "document_type": "contract"},
    )
    assert created.status_code == 201, created.text
    document = created.json()["document"]
    assert document["document_name"] == "Vendor MSA"
    assert document["upload_status"] in {"uploaded", "stored"}
    assert document["processing_status"] == "pending"

    listed = client.get("/api/documents", headers=auditor_headers, params={"search": "Vendor MSA"})
    assert listed.status_code == 200
    assert any(item["id"] == document["id"] for item in listed.json()["documents"])

    removed = client.delete(f"/api/documents/{document['id']}", headers=auditor_headers)
    assert removed.status_code == 200
    assert client.get(f"/api/documents/{document['id']}", headers=auditor_headers).status_code == 404


# --------------------------------------------------------------------------- #
# Audit pipeline, persistence and reporting
# --------------------------------------------------------------------------- #
def _sample_documents(client, headers):
    documents = client.get("/api/documents", headers=headers).json()["documents"]
    contract = next(item for item in documents if item["document_type"] == "contract")
    invoice = next(item for item in documents if item["document_type"] == "invoice")
    return contract, invoice


def test_audit_persists_findings_and_report_downloads(client, auditor_headers):
    contract, _ = _sample_documents(client, auditor_headers)
    response = client.post(f"/api/audits/run/{contract['id']}", headers=auditor_headers)
    assert response.status_code == 200, response.text

    body = response.json()
    assert body["audit"]["risk_score"] > 0
    assert body["findings"], "expected explainable findings"
    for finding in body["findings"]:
        assert finding["severity"] in {"Critical", "High", "Medium", "Low"}
        assert finding["finding_title"]
        assert finding["policy_id"]
        assert finding["recommendation"]

    # Stored results are readable again without re-running the model
    detail = client.get(f"/api/audits/{contract['id']}", headers=auditor_headers)
    assert detail.status_code == 200
    assert detail.json()["audit"]["risk_score"] == body["audit"]["risk_score"]

    findings = client.get(f"/api/audits/{contract['id']}/findings", headers=auditor_headers)
    assert findings.status_code == 200
    assert len(findings.json()["findings"]) == len(body["findings"])

    history = client.get("/api/audits", headers=auditor_headers)
    assert history.status_code == 200
    # Audit history rows are document rows: `id` is the audited document id.
    assert any(item["id"] == contract["id"] for item in history.json()["audits"])

    report = client.get(f"/api/reports/{contract['id']}/download", headers=auditor_headers)
    assert report.status_code == 200
    assert report.headers["content-type"] == "application/pdf"
    assert report.content.startswith(b"%PDF")
    assert len(report.content) > 2000


def test_reconciliation_uses_decimal_arithmetic(client, auditor_headers):
    _, invoice = _sample_documents(client, auditor_headers)
    response = client.post(f"/api/reconciliation/run/{invoice['id']}", headers=auditor_headers)
    assert response.status_code == 200, response.text

    reconciliation = response.json()["reconciliation"]
    rows = reconciliation["rows"]
    assert rows, "expected invoice line items"
    for row in rows:
        expected = round(float(row["invoiced_amount"]) - float(row["contractual_amount"]), 2)
        assert round(float(row["difference_amount"]), 2) == expected
        assert row["reconciliation_status"]

    stored = client.get(f"/api/reconciliation/{invoice['id']}", headers=auditor_headers)
    assert stored.status_code == 200
    assert len(stored.json()["reconciliation"]["rows"]) == len(rows)


# --------------------------------------------------------------------------- #
# Policies and dashboard
# --------------------------------------------------------------------------- #
def test_policy_crud_and_preserved_codes(client, admin_headers):
    listed = client.get("/api/policies", headers=admin_headers)
    assert listed.status_code == 200
    codes = {policy["policy_code"] for policy in listed.json()["policies"]}
    assert {"RBI-DL-001", "LC-002", "AR-003", "RC-004"}.issubset(codes)

    created = client.post(
        "/api/policies",
        headers=admin_headers,
        json={
            "policy_code": "TEST-900",
            "policy_name": "Test retention policy",
            "category": "Record Retention",
            "policy_description": "Eight year retention rule used by the test suite.",
            "required_clause": "Records must be retained for eight years.",
            "risk_weight": 6,
        },
    )
    assert created.status_code in {200, 201}, created.text
    policy_id = created.json()["policy"]["id"]

    updated = client.put(f"/api/policies/{policy_id}", headers=admin_headers, json={"is_active": False})
    assert updated.status_code == 200
    assert updated.json()["policy"]["is_active"] == 0

    deleted = client.delete(f"/api/policies/{policy_id}", headers=admin_headers)
    assert deleted.status_code == 200


def test_dashboard_reflects_database_records(client, auditor_headers):
    stats = client.get("/api/dashboard/stats", headers=auditor_headers)
    assert stats.status_code == 200
    body = stats.json()

    documents = client.get("/api/documents", headers=auditor_headers).json()["count"]
    assert body["totals"]["documents"] == documents
    assert body["totals"]["audited"] >= 1
    assert body["totals"]["findings"] >= 1
    assert set(body["severity"]) == {"Critical", "High", "Medium", "Low"}
    assert body["has_data"] is True
    assert body["generated_at"]
