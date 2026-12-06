"""Idempotent demo setup for DocuMind-X.

Creates (only when missing):
  * the three demo accounts - Admin / Auditor / Viewer
  * the sample compliance policies (handled by db.init_db)
  * two clearly labelled sample PDFs plus their document records

Run with:  python seed_demo.py

Safe to run repeatedly: existing users, policies and documents are never
overwritten. No audit findings are fabricated - judges can run a real audit
on the sample contract during the demonstration.
"""

from __future__ import annotations

from pathlib import Path
from textwrap import wrap
from typing import Dict, List

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

import config
from auth import seed_demo_users
from db import get_conn, init_db, query_one, utc_now


def _write_pdf(path: Path, title: str, lines: List[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    document = canvas.Canvas(str(path), pagesize=A4)
    width, height = A4
    y = height - 70
    document.setFont("Helvetica-Bold", 14)
    document.drawString(60, y, title)
    y -= 12
    document.setFont("Helvetica-Oblique", 8)
    document.drawString(60, y, "Sample document for DocuMind-X demonstration - not a legal instrument")
    y -= 24
    document.setFont("Helvetica", 9.5)
    for raw in lines:
        for piece in wrap(raw, 96) or [""]:
            if y < 60:
                document.showPage()
                y = height - 70
                document.setFont("Helvetica", 9.5)
            document.drawString(60, y, piece)
            y -= 13
        y -= 3
    document.showPage()
    document.save()


CONTRACT_LINES: List[str] = [
    "MASTER SERVICES AGREEMENT",
    "Contract Reference: VTL-MSA-2024-118",
    "Service Provider: Visionet Technologies Limited",
    "Client: Northbridge Retail Finance Limited",
    "Effective Date: 01 April 2024",
    "",
    "1. Scope of Services",
    "The Service Provider shall provide managed document processing, imaging and reconciliation services to the Client.",
    "",
    "2. Term and Renewal",
    "This Agreement commences on the Effective Date and continues for a period of 24 months. Thereafter this Agreement shall automatically renew for successive periods of 12 months unless either Party provides written notice of termination. The Client shall not terminate this Agreement for convenience prior to expiry of the then current term.",
    "",
    "3. Fees and Payment",
    "The Client shall pay a monthly service charge of INR 50,000 per month. Invoices shall be raised monthly and paid within 45 days of receipt of a valid invoice.",
    "",
    "4. Limitation of Liability",
    "The Service Provider's aggregate liability under this Agreement shall be unlimited for all claims arising out of or in connection with the Services.",
    "",
    "5. Indemnity",
    "The Client shall indemnify and hold harmless the Service Provider against all claims, losses, damages and expenses arising from or in connection with the Services.",
    "",
    "6. Subcontracting",
    "The Service Provider may subcontract any part of the Services to its affiliates and third party vendors without obtaining the prior written consent of the Client.",
    "",
    "7. Governing Law",
    "This Agreement shall be governed by the laws of the Republic of India and disputes shall be referred to arbitration in Mumbai.",
]

INVOICE_LINES: List[str] = [
    "TAX INVOICE",
    "Invoice No: INV-2024-0891",
    "Invoice Date: 30 April 2024",
    "Contract Reference: VTL-MSA-2024-118",
    "Bill To: Northbridge Retail Finance Limited",
    "",
    "Line items:",
    "1. Monthly Service Charge  Quantity 1  Rate INR 50,000  Amount INR 50,000",
    "2. Additional Service Fee  Quantity 1  Rate INR 15,000  Amount INR 15,000",
    "3. Payment Processing Fee  Quantity 1  Rate INR 4,500  Amount INR 4,500",
    "",
    "Sub Total: INR 69,500",
    "GST @ 18%: INR 12,510",
    "Total Amount Due: INR 82,010",
    "Payment Terms: Due on receipt",
]

SAMPLE_DOCUMENTS: List[Dict[str, str]] = [
    {
        "file_name": "sample_msa_contract.pdf",
        "title": "Master Services Agreement",
        "lines": CONTRACT_LINES,
        "document_name": "[Sample] Master Services Agreement - Northbridge Retail Finance",
        "document_type": "contract",
        "category": "Contracts",
    },
    {
        "file_name": "sample_invoice.pdf",
        "title": "Tax Invoice INV-2024-0891",
        "lines": INVOICE_LINES,
        "document_name": "[Sample] Tax Invoice INV-2024-0891 - April 2024",
        "document_type": "invoice",
        "category": "Invoices",
    },
]


def ensure_sample_pdfs() -> List[Dict[str, object]]:
    created: List[Dict[str, object]] = []
    for spec in SAMPLE_DOCUMENTS:
        path = config.SAMPLE_DIR / spec["file_name"]
        if not path.exists():
            _write_pdf(path, spec["title"], spec["lines"])
        created.append({**spec, "path": path})
    return created


def ensure_sample_documents(samples: List[Dict[str, object]]) -> List[str]:
    auditor = query_one(
        "SELECT * FROM users WHERE LOWER(email) = ?", ("auditor@documind-x.demo",)
    )
    owner_id = auditor["id"] if auditor else None
    added: List[str] = []
    now = utc_now()
    conn = get_conn()
    try:
        with conn:
            for sample in samples:
                exists = conn.execute(
                    "SELECT id FROM documents WHERE original_filename = ?",
                    (sample["file_name"],),
                ).fetchone()
                if exists:
                    continue
                path: Path = sample["path"]  # type: ignore[assignment]
                conn.execute(
                    """
                    INSERT INTO documents
                        (user_id, document_name, original_filename, document_type, category,
                         file_path, file_size, page_count, upload_status, processing_status,
                         overall_risk_score, summary, engine, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'stored', 'uploaded', NULL, NULL, NULL, ?, ?)
                    """,
                    (
                        owner_id,
                        sample["document_name"],
                        sample["file_name"],
                        sample["document_type"],
                        sample["category"],
                        str(path),
                        path.stat().st_size,
                        1,
                        now,
                        now,
                    ),
                )
                added.append(str(sample["document_name"]))
    finally:
        conn.close()
    return added


def main() -> None:
    config.ensure_dirs()
    init_result = init_db()
    created_users = seed_demo_users()
    samples = ensure_sample_pdfs()
    added_docs = ensure_sample_documents(samples)

    print("DocuMind-X demo setup complete")
    print(f"  database        : {init_result['database']}")
    print(f"  migrations      : {init_result.get('applied_migrations') or 'none'}")
    print(f"  backup          : {init_result.get('backup') or 'not required'}")
    print(f"  new accounts    : {', '.join(created_users) if created_users else 'already present'}")
    print(f"  sample PDFs     : {config.SAMPLE_DIR}")
    print(f"  new documents   : {len(added_docs)}")
    print("")
    print("Demo sign-in accounts (password: %s)" % config.DEMO_PASSWORD)
    for name, email, role, _employee in config.DEMO_ACCOUNTS:
        print(f"  {role:<8} {email:<28} {name}")


if __name__ == "__main__":
    main()
