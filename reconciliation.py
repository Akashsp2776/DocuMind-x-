"""Deterministic invoice vs contract reconciliation for DocuMind-X.

All arithmetic uses :class:`decimal.Decimal`. Gemini is never used for maths.
The approved rate card below is demonstration data for the Techthon MSA and is
clearly labelled as such in the UI and report.
"""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, List, Optional, Tuple

D = Decimal

# Demonstration MSA rate card (labelled as sample data in the UI).
RATE_CARD: Tuple[Dict[str, Any], ...] = (
    {
        "label": "Monthly Service Charge",
        "aliases": ("monthly service charge", "monthly service fee", "managed service fee"),
        "unit_rate": D("50000"),
        "basis": "fixed",
    },
    {
        "label": "Senior Cloud Architect",
        "aliases": ("senior cloud architect",),
        "unit_rate": D("4500"),
        "basis": "hour",
    },
    {
        "label": "Cloud Architect",
        "aliases": ("cloud architect",),
        "unit_rate": D("3800"),
        "basis": "hour",
    },
    {
        "label": "Security Compliance Audit",
        "aliases": ("security compliance audit", "compliance audit"),
        "unit_rate": D("85000"),
        "basis": "fixed",
    },
    {
        "label": "API Integration Setup",
        "aliases": ("api integration", "integration setup"),
        "unit_rate": D("120000"),
        "basis": "fixed",
    },
    {
        "label": "Managed Hosting",
        "aliases": ("managed hosting", "hosting services", "hosting"),
        "unit_rate": D("35000"),
        "basis": "month",
    },
    {
        "label": "Support & Maintenance",
        "aliases": ("support & maintenance", "support and maintenance", "annual support", "support"),
        "unit_rate": D("25000"),
        "basis": "month",
    },
)

AMOUNT_RE = re.compile(r"(?:₹|rs\.?|inr)\s*([0-9][0-9,]*(?:\.[0-9]{1,2})?)", re.IGNORECASE)
QTY_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(hours?|hrs?|units?|months?|licen[cs]es?|days?)", re.IGNORECASE)
SKIP_RE = re.compile(
    r"\b(sub[- ]?total|grand total|total|gst|igst|cgst|sgst|tax|amount payable|balance due|advance)\b",
    re.IGNORECASE,
)
CONTRACT_REF_RE = re.compile(
    r"(?:msa|master\s+service\s+agreement|contract|agreement|po|purchase\s+order)\s*"
    r"(?:no\.?|ref\.?|number|#)?\s*[:\-]?\s*([A-Z0-9][A-Z0-9/\-]{3,})",
    re.IGNORECASE,
)

Q2 = D("0.01")


def _money(value: Decimal) -> Decimal:
    return value.quantize(Q2)


def _to_decimal(raw: str) -> Decimal:
    try:
        return D(raw.replace(",", ""))
    except (InvalidOperation, AttributeError):
        return D("0")


def _clean_label(line: str, amount_text: str) -> str:
    label = line.replace(amount_text, " ")
    label = re.sub(r"(?:₹|rs\.?|inr)", " ", label, flags=re.IGNORECASE)
    label = re.sub(r"^[\s\-\u2022*0-9.)]+", " ", label)
    label = re.sub(r"[\s.:|\-]+$", " ", label)
    label = re.sub(r"\s+", " ", label).strip()
    return label[:120]


def _match_rate_card(label: str) -> Optional[Dict[str, Any]]:
    lowered = label.lower()
    best: Optional[Tuple[int, Dict[str, Any]]] = None
    for entry in RATE_CARD:
        for alias in entry["aliases"]:
            if alias in lowered:
                length = len(alias)
                if best is None or length > best[0]:
                    best = (length, entry)
    return best[1] if best else None


def extract_contract_reference(pages: List[Dict[str, Any]]) -> Optional[str]:
    for page in pages:
        match = CONTRACT_REF_RE.search(page.get("text") or "")
        if match:
            candidate = match.group(1).strip(" .,-")
            if any(ch.isdigit() for ch in candidate):
                return candidate
    return None


def extract_line_items(pages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Extract invoice lines that carry a currency amount."""
    items: List[Dict[str, Any]] = []
    for page in pages:
        for raw_line in (page.get("text") or "").splitlines():
            line = raw_line.strip()
            if not line:
                continue
            amount_match = AMOUNT_RE.search(line)
            if not amount_match:
                continue
            label = _clean_label(line, amount_match.group(0))
            if not label or SKIP_RE.search(label):
                continue
            amount = _to_decimal(amount_match.group(1))
            if amount <= 0:
                continue
            qty_match = QTY_RE.search(line)
            quantity = _to_decimal(qty_match.group(1)) if qty_match else None
            items.append(
                {
                    "line_item": label,
                    "invoiced_amount": _money(amount),
                    "quantity": quantity,
                    "raw_line": re.sub(r"\s+", " ", line)[:400],
                    "page_number": page.get("page"),
                }
            )
    return items


def reconcile(pages: List[Dict[str, Any]], contract_reference: Optional[str] = None) -> Dict[str, Any]:
    items = extract_line_items(pages)
    rows: List[Dict[str, Any]] = []
    seen: Dict[str, int] = {}

    for item in items:
        label = item["line_item"]
        invoiced: Decimal = item["invoiced_amount"]
        rate = _match_rate_card(label)
        status = "needs_review"
        explanation = "No approved rate-card entry matched this line; verify it against a signed change order."
        contractual = D("0")

        if rate is not None:
            unit_rate: Decimal = rate["unit_rate"]
            if rate["basis"] == "hour":
                quantity = item.get("quantity")
                if quantity is None:
                    contractual = unit_rate
                    status = "needs_review"
                    explanation = (
                        f"Hourly rate of {unit_rate} matched '{rate['label']}' but the quantity is not stated; "
                        "confirm billable hours before approving."
                    )
                else:
                    contractual = _money(unit_rate * quantity)
            else:
                contractual = _money(unit_rate)

            difference = _money(invoiced - contractual)
            if status != "needs_review":
                if difference == 0:
                    status = "matched"
                    explanation = f"Invoice amount matches the approved rate card for {rate['label']}."
                elif difference > 0:
                    status = "potential_unauthorized_charge"
                    explanation = (
                        f"Invoiced {invoiced} exceeds the approved contractual amount {contractual} by "
                        f"{difference}. Request a signed change order or a credit note."
                    )
                else:
                    status = "underbilled"
                    explanation = (
                        f"Invoice is below the contractual amount by {abs(difference)}; confirm no service "
                        "was omitted from the invoice."
                    )

        key = f"{label.lower()}|{invoiced}"
        if key in seen:
            status = "possible_duplicate"
            explanation = (
                f"This line appears more than once with the same amount ({invoiced}); "
                "treat as possible duplicate billing until proven otherwise."
            )
        seen[key] = seen.get(key, 0) + 1

        difference_amount = _money(invoiced - contractual)
        rows.append(
            {
                "contract_reference": contract_reference,
                "line_item": label,
                "contractual_amount": contractual,
                "invoiced_amount": invoiced,
                "difference_amount": difference_amount,
                "reconciliation_status": status,
                "explanation": explanation,
                "page_number": item.get("page_number"),
                "quantity": item.get("quantity"),
                "rate_card_item": (rate or {}).get("label"),
            }
        )

    invoice_total = _money(sum((r["invoiced_amount"] for r in rows), D("0")))
    contract_total = _money(sum((r["contractual_amount"] for r in rows), D("0")))
    difference_total = _money(invoice_total - contract_total)
    exceptions = [r for r in rows if r["reconciliation_status"] not in ("matched", "underbilled")]
    duplicates = [r for r in rows if r["reconciliation_status"] == "possible_duplicate"]
    unauthorized = [r for r in rows if r["reconciliation_status"] in ("potential_unauthorized_charge", "unapproved_charge")]
    exposure = _money(sum((max(r["difference_amount"], D("0")) for r in rows), D("0")))

    if not rows:
        overall = "no_line_items"
        recommendation = "No priced line items were detected; review the invoice manually or upload a machine-readable PDF."
    elif not exceptions:
        overall = "reconciled"
        recommendation = "All invoiced line items match the approved rate card. No action required."
    else:
        overall = "exceptions_found"
        recommendation = (
            f"Hold {exposure} in disputed charges pending a signed change order or credit note, "
            "and refer duplicate lines to accounts payable."
        )

    return {
        "contract_reference": contract_reference,
        "rows": rows,
        "summary": {
            "line_items": len(rows),
            "invoice_total": invoice_total,
            "contract_total": contract_total,
            "difference_total": difference_total,
            "exposure": exposure,
            "exceptions": len(exceptions),
            "duplicates": len(duplicates),
            "unauthorized_charges": len(unauthorized),
            "status": overall,
            "recommendation": recommendation,
            "rate_card_note": "Comparison uses the demonstration MSA rate card stored in reconciliation.py.",
        },
    }


def decimal_to_float(value: Any) -> Any:
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, dict):
        return {k: decimal_to_float(v) for k, v in value.items()}
    if isinstance(value, list):
        return [decimal_to_float(v) for v in value]
    return value


def reconciliation_findings(result: Dict[str, Any], policy: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    """Turn reconciliation exceptions into audit findings (no AI, pure arithmetic)."""
    findings: List[Dict[str, Any]] = []
    for row in result.get("rows", []):
        status = row["reconciliation_status"]
        if status not in ("potential_unauthorized_charge", "possible_duplicate", "unapproved_charge", "needs_review"):
            continue
        if status == "needs_review" and row["invoiced_amount"] <= 0:
            continue
        difference = float(row["difference_amount"])
        severity = "Medium"
        if status in ("potential_unauthorized_charge", "unapproved_charge"):
            severity = "High" if difference >= 10000 else "Medium"
        if status == "possible_duplicate":
            severity = "High"
        findings.append(
            {
                "finding_title": (
                    "Possible duplicate billing: " + row["line_item"]
                    if status == "possible_duplicate"
                    else "Unsupported invoice charge: " + row["line_item"]
                    if status != "needs_review"
                    else "Unmatched invoice line: " + row["line_item"]
                ),
                "finding_description": row["explanation"],
                "severity": severity,
                "risk_score": {"Critical": 30.0, "High": 20.0, "Medium": 10.0, "Low": 4.0}[severity],
                "policy_id": (policy or {}).get("policy_code", "BILL-009"),
                "policy_name": (policy or {}).get("policy_name", "Unauthorized Billing"),
                "policy_category": "Billing",
                "page_number": row.get("page_number"),
                "evidence_text": (
                    f"Invoice line: {row['line_item']} | invoiced {row['invoiced_amount']} | "
                    f"contractual {row['contractual_amount']} | difference {row['difference_amount']}"
                ),
                "recommendation": (
                    "Obtain a signed change order or credit note before releasing payment, and log the "
                    "exception with accounts payable."
                ),
                "corrective_clause": (
                    "No additional charges shall be invoiced unless expressly authorised by this Agreement "
                    "or a signed change order."
                ),
                "confidence": "high",
                "needs_verification": 1 if status == "needs_review" else 0,
                "status": "open",
            }
        )
    return findings
