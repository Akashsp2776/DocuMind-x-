"""Gemini + LangGraph auditing engine for DocuMind-X.

Pipeline (LangGraph state machine):

    ingest_vision_node -> retrieve_policy_node -> verify_and_score_node

* ``ingest_vision_node`` extracts per-page text with PyMuPDF and renders page
  images for scanned pages so Gemini can read them visually.
* ``retrieve_policy_node`` retrieves the applicable compliance policies from
  SQLite with an explainable keyword match (no vector store is claimed).
* ``verify_and_score_node`` asks Gemini for structured JSON findings, validates
  every page reference and evidence quote, then computes a deterministic risk
  score from the severity weights.

If ``GEMINI_API_KEY`` is missing or the API call fails, the same node runs a
deterministic rules engine and clearly labels the result as such. Findings are
never invented silently: anything that cannot be verified is flagged for manual
verification.
"""

from __future__ import annotations

import base64
import json
import re
import time
from typing import Any, Dict, List, Optional, Tuple, TypedDict

import config
from db import query_all

SEVERITY_WEIGHTS = {"Critical": 30.0, "High": 20.0, "Medium": 10.0, "Low": 4.0}
SEVERITY_ORDER = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3}
SEVERITY_ALIASES = {
    "critical": "Critical",
    "severe": "Critical",
    "high": "High",
    "medium": "Medium",
    "moderate": "Medium",
    "low": "Low",
    "informational": "Low",
    "info": "Low",
}

try:  # LangGraph is a hard product requirement but never crash the API without it.
    from langgraph.graph import END, START, StateGraph

    LANGGRAPH_AVAILABLE = True
except Exception:  # pragma: no cover - defensive
    LANGGRAPH_AVAILABLE = False


class AuditState(TypedDict, total=False):
    document: Dict[str, Any]
    file_path: str
    pages: List[Dict[str, Any]]
    page_images: List[Dict[str, str]]
    text: str
    policies: List[Dict[str, Any]]
    findings: List[Dict[str, Any]]
    summary: str
    risk_score: float
    score_explanation: str
    engine: str
    model: Optional[str]
    warnings: List[str]
    trace: List[Dict[str, Any]]


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _normalise_whitespace(value: str) -> str:
    return re.sub(r"\s+", " ", value or "").strip()


def _severity(value: Any) -> str:
    return SEVERITY_ALIASES.get(str(value or "").strip().lower(), "Medium")


def _policy_keywords(policy: Dict[str, Any]) -> List[str]:
    raw = policy.get("keywords") or ""
    keywords = [k.strip().lower() for k in re.split(r"[,;]", raw) if k.strip()]
    if not keywords:
        words = re.findall(r"[a-zA-Z]{5,}", f"{policy.get('policy_name', '')} {policy.get('category', '')}")
        keywords = sorted({w.lower() for w in words})[:8]
    return keywords


def _excerpt(text: str, match: re.Match, width: int = 260) -> str:
    start = max(0, match.start() - 80)
    end = min(len(text), match.end() + width)
    return _normalise_whitespace(text[start:end])


def _finding(
    *,
    title: str,
    description: str,
    severity: str,
    policy: Optional[Dict[str, Any]],
    page_number: Optional[int],
    evidence: str,
    recommendation: str,
    corrective_clause: Optional[str] = None,
    confidence: str = "medium",
    needs_verification: bool = False,
    category: Optional[str] = None,
) -> Dict[str, Any]:
    severity = _severity(severity)
    return {
        "finding_title": title,
        "finding_description": description,
        "severity": severity,
        "risk_score": SEVERITY_WEIGHTS[severity],
        "policy_id": (policy or {}).get("policy_code"),
        "policy_name": (policy or {}).get("policy_name"),
        "policy_category": (policy or {}).get("category") or category,
        "page_number": page_number,
        "evidence_text": evidence,
        "recommendation": recommendation,
        "corrective_clause": corrective_clause,
        "confidence": confidence,
        "needs_verification": 1 if needs_verification else 0,
        "status": "open",
    }


def score_findings(findings: List[Dict[str, Any]]) -> Tuple[float, str]:
    """Deterministic 0-100 risk score with an auditable explanation."""
    counts = {level: 0 for level in SEVERITY_WEIGHTS}
    for finding in findings:
        counts[_severity(finding.get("severity"))] += 1
    raw = sum(SEVERITY_WEIGHTS[level] * counts[level] for level in SEVERITY_WEIGHTS)
    score = min(100.0, round(raw, 1))
    parts = [f"{counts[level]} {level}" for level in ("Critical", "High", "Medium", "Low") if counts[level]]
    explanation = (
        "Risk score = sum of severity weights (Critical 30, High 20, Medium 10, Low 4), capped at 100. "
        + ("Findings: " + ", ".join(parts) + "." if parts else "No findings were raised.")
    )
    return score, explanation


# --------------------------------------------------------------------------- #
# Node 1: ingestion (text + page images)
# --------------------------------------------------------------------------- #
def ingest_vision_node(state: AuditState) -> AuditState:
    started = time.time()
    trace = list(state.get("trace") or [])
    file_path = state["file_path"]
    pages: List[Dict[str, Any]] = []
    images: List[Dict[str, str]] = []
    warnings = list(state.get("warnings") or [])

    try:
        import fitz  # PyMuPDF

        with fitz.open(file_path) as pdf:
            total_pages = pdf.page_count
            limit = min(total_pages, config.MAX_AUDIT_PAGES)
            for index in range(limit):
                page = pdf.load_page(index)
                text = page.get_text("text") or ""
                pages.append(
                    {
                        "page": index + 1,
                        "text": text,
                        "char_count": len(text.strip()),
                        "is_scanned": len(text.strip()) < 80,
                    }
                )
                # Render sparse (scanned) pages and the first two pages for vision.
                if len(images) < config.MAX_IMAGE_PAGES and (len(text.strip()) < 400 or index < 2):
                    pixmap = page.get_pixmap(matrix=fitz.Matrix(1.6, 1.6))
                    images.append(
                        {
                            "page": str(index + 1),
                            "mime_type": "image/png",
                            "data": base64.b64encode(pixmap.tobytes("png")).decode("ascii"),
                        }
                    )
            if total_pages > limit:
                warnings.append(
                    f"Document has {total_pages} pages; the first {limit} pages were analysed."
                )
    except Exception as exc:  # corrupted or encrypted PDF
        warnings.append(f"PDF extraction failed: {exc}")
        pages = []

    text = "\n\n".join(f"[Page {p['page']}]\n{p['text']}" for p in pages if p["text"].strip())
    trace.append(
        {
            "node": "ingest_vision_node",
            "status": "completed",
            "detail": f"{len(pages)} page(s) parsed, {len(images)} page image(s) prepared for vision",
            "duration_ms": int((time.time() - started) * 1000),
        }
    )
    return {**state, "pages": pages, "page_images": images, "text": text, "trace": trace, "warnings": warnings}


# --------------------------------------------------------------------------- #
# Node 2: explainable policy retrieval
# --------------------------------------------------------------------------- #
def retrieve_policy_node(state: AuditState) -> AuditState:
    started = time.time()
    trace = list(state.get("trace") or [])
    text_lower = (state.get("text") or "").lower()
    document_type = (state.get("document") or {}).get("document_type", "contract")

    policies = query_all(
        "SELECT * FROM compliance_policies WHERE is_active = 1 ORDER BY risk_weight DESC, policy_code"
    )
    scored: List[Dict[str, Any]] = []
    for policy in policies:
        keywords = _policy_keywords(policy)
        matched = [kw for kw in keywords if kw and kw in text_lower]
        score = len(matched) * float(policy.get("risk_weight") or 1)
        if document_type == "invoice" and (policy.get("category") or "").lower() == "billing":
            score += 50  # billing policies always apply to invoices
        scored.append({**policy, "matched_keywords": matched, "retrieval_score": round(score, 2)})

    matched_policies = [p for p in scored if p["retrieval_score"] > 0]
    matched_policies.sort(key=lambda p: p["retrieval_score"], reverse=True)
    if not matched_policies:
        matched_policies = scored[:4]
    else:
        # Always keep the top four policies for cross-checks such as liability.
        for policy in scored[:3]:
            if policy not in matched_policies:
                matched_policies.append(policy)
    matched_policies = matched_policies[:6]

    trace.append(
        {
            "node": "retrieve_policy_node",
            "status": "completed",
            "detail": f"{len(matched_policies)} applicable policy(ies) retrieved from SQLite",
            "policies": [p["policy_code"] for p in matched_policies],
            "duration_ms": int((time.time() - started) * 1000),
        }
    )
    return {**state, "policies": matched_policies, "trace": trace}


# --------------------------------------------------------------------------- #
# Node 3a: Gemini verification
# --------------------------------------------------------------------------- #
def _build_prompt(document: Dict[str, Any], policies: List[Dict[str, Any]], text: str) -> str:
    policy_block = "\n".join(
        f"- [{p['policy_code']}] {p['policy_name']} ({p['category']}): {p['policy_description']}\n"
        f"  Required clause: {p.get('required_clause') or 'n/a'}"
        for p in policies
    )
    excerpt = text[:24000]
    return f"""You are a senior BFSI contract compliance auditor reviewing a document for a bank.

DOCUMENT: {document.get('document_name')}
TYPE: {document.get('document_type')}
CATEGORY: {document.get('category')}

APPLICABLE COMPLIANCE POLICIES (retrieved from the bank's policy library):
{policy_block}

DOCUMENT TEXT (page markers included):
{excerpt}

TASK
Identify compliance problems: missing contract clauses, non-standard clauses, regulatory
concerns, confidentiality risks, payment-term risks, liability risks, indemnity risks,
termination risks, data-protection concerns, unusual contractual language and potential
billing irregularities.

STRICT RULES
1. Every finding must cite evidence copied verbatim from the document text above.
2. page_number must be the page where the evidence appears. If you are not certain, use null.
3. Never invent clauses, amounts, page numbers or policy codes. Only use the policy codes listed.
4. If a required clause appears to be missing, say so explicitly, leave evidence empty and
   set "needs_verification": true.
5. If the document is an invoice, also flag charges that are not clearly supported.

Return ONLY JSON in this shape:
{{
  "executive_summary": "3-5 sentence summary of the compliance posture",
  "findings": [
    {{
      "title": "short finding title",
      "description": "what is wrong and why it matters",
      "severity": "Critical | High | Medium | Low",
      "policy_code": "one of the policy codes above",
      "page_number": 1,
      "evidence": "verbatim quote from the document",
      "recommendation": "specific corrective action",
      "corrective_clause": "suggested contract language",
      "confidence": "high | medium | low",
      "needs_verification": false
    }}
  ]
}}
Return an empty findings array if the document fully complies. Do not add commentary outside JSON."""


def _gemini_verify(
    document: Dict[str, Any],
    policies: List[Dict[str, Any]],
    text: str,
    page_images: List[Dict[str, str]],
) -> Tuple[Dict[str, Any], str]:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=config.GEMINI_API_KEY)
    prompt = _build_prompt(document, policies, text)
    contents: List[Any] = [prompt]
    for image in page_images[: config.MAX_IMAGE_PAGES]:
        contents.append(
            types.Part.from_bytes(
                data=base64.b64decode(image["data"]), mime_type=image.get("mime_type", "image/png")
            )
        )

    models = [config.GEMINI_MODEL] + [m for m in config.GEMINI_FALLBACK_MODELS if m != config.GEMINI_MODEL]
    last_error: Optional[Exception] = None
    for model in models:
        try:
            response = client.models.generate_content(
                model=model,
                contents=contents,
                config=types.GenerateContentConfig(
                    temperature=0.1,
                    response_mime_type="application/json",
                    max_output_tokens=8192,
                ),
            )
            raw = (response.text or "").strip()
            if not raw:
                raise RuntimeError("Gemini returned an empty response")
            return json.loads(raw), model
        except Exception as exc:  # try the next model, keep the last error
            last_error = exc
    raise RuntimeError(f"Gemini request failed: {last_error}")


def _validate_gemini_findings(
    payload: Dict[str, Any], policies: List[Dict[str, Any]], pages: List[Dict[str, Any]]
) -> List[Dict[str, Any]]:
    policy_map = {p["policy_code"]: p for p in policies}
    page_text = {p["page"]: p["text"] for p in pages}
    findings: List[Dict[str, Any]] = []
    for raw in payload.get("findings") or []:
        if not isinstance(raw, dict):
            continue
        title = str(raw.get("title") or "").strip()
        description = str(raw.get("description") or "").strip()
        if not title or not description:
            continue
        policy_code = str(raw.get("policy_code") or "").strip()
        policy = policy_map.get(policy_code)
        if policy is None:
            for candidate in policies:
                if candidate["policy_code"].lower() == policy_code.lower():
                    policy = candidate
                    break
        evidence = _normalise_whitespace(str(raw.get("evidence") or ""))
        page_number: Optional[int] = None
        needs_verification = bool(raw.get("needs_verification"))
        try:
            candidate_page = int(raw.get("page_number"))
            if 1 <= candidate_page <= max(1, len(pages)):
                page_number = candidate_page
            else:
                needs_verification = True
        except (TypeError, ValueError):
            needs_verification = True

        if evidence:
            haystack = _normalise_whitespace(page_text.get(page_number or 0, "")).lower()
            if page_number is None:
                haystack = _normalise_whitespace(" ".join(page_text.values())).lower()
            probe = evidence[:120].lower()
            if probe and probe not in haystack:
                needs_verification = True  # quote could not be located verbatim
        else:
            needs_verification = True

        findings.append(
            _finding(
                title=title[:200],
                description=description,
                severity=raw.get("severity"),
                policy=policy,
                page_number=page_number,
                evidence=evidence[:1200],
                recommendation=str(raw.get("recommendation") or "Review the clause with the business owner.").strip(),
                corrective_clause=(str(raw.get("corrective_clause") or "").strip() or None),
                confidence=str(raw.get("confidence") or "medium").lower(),
                needs_verification=needs_verification,
            )
        )
    return findings


# --------------------------------------------------------------------------- #
# Node 3b: deterministic rules engine (used when Gemini is unavailable)
# --------------------------------------------------------------------------- #
RULES: Tuple[Dict[str, Any], ...] = (
    {
        "code": "RBI-DL-001",
        "pattern": r"(singapore|frankfurt|offshore|outside india|overseas|eu-central|us-east|data cent(er|re) located)",
        "title": "Data stored or mirrored outside India",
        "severity": "Critical",
        "description": "The document indicates that data may be stored or mirrored outside India, which conflicts with the data localisation requirement.",
        "recommendation": "Require India-only storage and processing, and obtain a signed data localisation addendum before go-live.",
        "clause": "The Vendor shall store, process and mirror all customer data exclusively within India. Any cross-border transfer requires the Bank's prior written approval and applicable regulatory reporting.",
    },
    {
        "code": "LC-002",
        "pattern": r"(aggregate liability[^.\n]{0,120}(limited to|shall not exceed)|liability[^.\n]{0,80}(three|3) \(?3?\)? months|fees paid in the preceding)",
        "title": "Liability cap set below contract value",
        "severity": "High",
        "description": "Liability is capped at fees paid in a short preceding period, exposing the Bank to unrecoverable breach and regulatory penalties.",
        "recommendation": "Negotiate a liability cap of at least the total contract value and include indemnity for regulatory penalties and data breach costs.",
        "clause": "The Vendor's aggregate liability shall not be limited to fees paid in the preceding three months and shall include direct losses, regulatory penalties and remediation costs.",
    },
    {
        "code": "AR-003",
        "pattern": r"(automatically renew|auto[- ]renew|renewal term of)",
        "title": "Auto-renewal with a short termination window",
        "severity": "Medium",
        "description": "The contract renews automatically and the termination notice window is shorter than the 60 days required by policy.",
        "recommendation": "Align the non-renewal notice period to at least 60 days and cap the renewal term at 12 months.",
        "clause": "Either party may terminate this Agreement for convenience with sixty (60) days prior written notice, and no renewal term shall exceed twelve (12) months.",
    },
    {
        "code": "BILL-009",
        "pattern": r"(additional service fee|additional charge|out[- ]of[- ]scope (fee|charge)|miscellaneous charge)",
        "title": "Invoice contains charges beyond the approved rate card",
        "severity": "High",
        "description": "Additional fees appear on the invoice that are not clearly supported by the contract or a signed change order.",
        "recommendation": "Hold payment of unsupported charges until a signed change order or credit note is provided.",
        "clause": "No additional charges shall be invoiced unless expressly authorised by this Agreement or a signed change order.",
    },
    {
        "code": "CONF-005",
        "pattern": r"(confidential(ity)? information|non[- ]disclosure)",
        "title": "Confidentiality obligations are missing",
        "severity": "Medium",
        "description": "No confidentiality or non-disclosure obligation was found in the extracted text. This may be a missing clause or a scanned page that needs manual review.",
        "recommendation": "Add a mutual confidentiality clause with a five-year survival period and 24-hour breach notification.",
        "clause": "Each party shall protect the other's Confidential Information for five (5) years after termination and notify the Bank of any breach within 24 hours.",
        "inverted": True,
    },
    {
        "code": "DPDP-006",
        "pattern": r"(personal data|data protection|privacy|data subject)",
        "title": "Data protection obligations are missing",
        "severity": "Medium",
        "description": "No personal data protection or privacy obligation was found in the extracted text.",
        "recommendation": "Include DPDP Act 2023 aligned obligations: purpose limitation, security safeguards, breach reporting and deletion on termination.",
        "clause": "The Vendor shall process Personal Data solely for the purposes of this Agreement, implement reasonable security safeguards and delete or return data on termination.",
        "inverted": True,
    },
    {
        "code": "REG-008",
        "pattern": r"(terminate|termination)",
        "title": "Termination rights are not defined",
        "severity": "High",
        "description": "The extracted text does not define termination rights, creating lock-in risk for the Bank.",
        "recommendation": "Add termination for convenience and for cause, with a clear notice period and exit assistance obligation.",
        "clause": "The Bank may terminate this Agreement for convenience on sixty (60) days notice or immediately for cause, with exit assistance at no additional cost.",
        "inverted": True,
    },
    {
        "code": "RET-007",
        "pattern": r"(retain|retention|audit right|inspection)",
        "title": "Record retention and audit rights are not defined",
        "severity": "Low",
        "description": "No record retention period or audit/inspection right was found in the extracted text.",
        "recommendation": "Add an eight-year retention obligation and audit rights for the Bank, its auditors and regulators.",
        "clause": "The Vendor shall retain all records for eight (8) years and permit the Bank, its auditors and regulators to inspect them on reasonable notice.",
        "inverted": True,
    },
)


def _page_for(pages: List[Dict[str, Any]], match_text: str) -> Optional[int]:
    needle = _normalise_whitespace(match_text)[:80].lower()
    if not needle:
        return None
    for page in pages:
        if needle in _normalise_whitespace(page.get("text", "")).lower():
            return page["page"]
    return None


def _rules_verify(state: AuditState) -> List[Dict[str, Any]]:
    pages = state.get("pages") or []
    document_type = (state.get("document") or {}).get("document_type", "contract")
    policy_map = {p["policy_code"]: p for p in (state.get("policies") or [])}
    all_policies = query_all("SELECT * FROM compliance_policies WHERE is_active = 1")
    policy_lookup = {p["policy_code"]: p for p in all_policies}
    findings: List[Dict[str, Any]] = []

    for rule in RULES:
        policy = policy_map.get(rule["code"]) or policy_lookup.get(rule["code"])
        pattern = re.compile(rule["pattern"], re.IGNORECASE)
        found_match = None
        found_page = None
        for page in pages:
            match = pattern.search(page.get("text") or "")
            if match:
                found_match = match
                found_page = page["page"]
                break

        if rule.get("inverted"):
            if found_match:
                continue  # clause present, nothing to flag
            findings.append(
                _finding(
                    title=rule["title"],
                    description=rule["description"],
                    severity=rule["severity"],
                    policy=policy,
                    page_number=None,
                    evidence="No matching clause was found in the extracted text - flagged for manual verification.",
                    recommendation=rule["recommendation"],
                    corrective_clause=rule["clause"],
                    confidence="low",
                    needs_verification=True,
                )
            )
            continue

        if not found_match:
            continue
        page_text = next((p["text"] for p in pages if p["page"] == found_page), "")
        evidence = _excerpt(page_text, found_match)
        severity = rule["severity"]
        if rule["code"] == "AR-003":
            notice = re.search(r"(\d{1,3})\s*(?:\(\w+\)\s*)?days", evidence, re.IGNORECASE)
            if notice and int(notice.group(1)) >= 60:
                severity = "Low"
        if rule["code"] == "RBI-DL-001" and document_type == "invoice":
            severity = "High"
        findings.append(
            _finding(
                title=rule["title"],
                description=rule["description"],
                severity=severity,
                policy=policy,
                page_number=found_page,
                evidence=evidence,
                recommendation=rule["recommendation"],
                corrective_clause=rule["clause"],
                confidence="high" if found_page else "medium",
                needs_verification=found_page is None,
            )
        )
    return findings


def _fallback_summary(document: Dict[str, Any], findings: List[Dict[str, Any]], engine_label: str) -> str:
    if not findings:
        return (
            f"No compliance exceptions were detected in {document.get('document_name')} by the "
            f"{engine_label}. Manual review is still recommended before sign-off."
        )
    critical = sum(1 for f in findings if f["severity"] == "Critical")
    high = sum(1 for f in findings if f["severity"] == "High")
    return (
        f"The {engine_label} raised {len(findings)} finding(s) for {document.get('document_name')}, "
        f"including {critical} critical and {high} high severity issue(s). "
        "Review the evidence and recommended corrective clauses before approving the document."
    )


# --------------------------------------------------------------------------- #
# Node 3: verification + deterministic scoring
# --------------------------------------------------------------------------- #
def verify_and_score_node(state: AuditState) -> AuditState:
    started = time.time()
    trace = list(state.get("trace") or [])
    warnings = list(state.get("warnings") or [])
    document = state.get("document") or {}
    pages = state.get("pages") or []
    policies = state.get("policies") or []
    findings: List[Dict[str, Any]] = []
    summary = ""
    engine = "rules_fallback"
    model: Optional[str] = None

    if config.GEMINI_ENABLED and pages:
        try:
            payload, model = _gemini_verify(document, policies, state.get("text") or "", state.get("page_images") or [])
            findings = _validate_gemini_findings(payload, policies, pages)
            summary = str(payload.get("executive_summary") or "").strip()
            engine = "gemini"
            trace.append(
                {
                    "node": "verify_and_score_node",
                    "status": "completed",
                    "detail": f"Gemini ({model}) returned {len(findings)} validated finding(s)",
                    "duration_ms": int((time.time() - started) * 1000),
                }
            )
        except Exception as exc:
            warnings.append(
                "Gemini verification was unavailable, so the deterministic rules engine was used. "
                f"Details: {str(exc)[:300]}"
            )
            findings = _rules_verify(state)
            engine = "rules_fallback"
    else:
        if not config.GEMINI_ENABLED:
            warnings.append(
                "GEMINI_API_KEY is not configured on the server, so this audit used the deterministic "
                "rules engine. Add GEMINI_API_KEY to enable multimodal Gemini verification."
            )
        findings = _rules_verify(state)
        engine = "rules_fallback"

    findings.sort(key=lambda f: (SEVERITY_ORDER.get(f["severity"], 9), -(f.get("risk_score") or 0)))
    score, explanation = score_findings(findings)
    engine_label = "Gemini multimodal verification" if engine == "gemini" else "deterministic rules engine"
    if not summary:
        summary = _fallback_summary(document, findings, engine_label)
    if engine == "rules_fallback":
        summary = f"{summary} Engine: {engine_label} (clearly labelled, not presented as AI output)."

    if engine == "rules_fallback":
        trace.append(
            {
                "node": "verify_and_score_node",
                "status": "completed_with_fallback",
                "detail": f"Rules engine produced {len(findings)} finding(s)",
                "duration_ms": int((time.time() - started) * 1000),
            }
        )

    trace.append(
        {
            "node": "risk_scoring",
            "status": "completed",
            "detail": f"Overall risk score {score}/100",
            "duration_ms": 0,
        }
    )
    return {
        **state,
        "findings": findings,
        "summary": summary,
        "risk_score": score,
        "score_explanation": explanation,
        "engine": engine,
        "model": model,
        "warnings": warnings,
        "trace": trace,
    }


# --------------------------------------------------------------------------- #
# Graph assembly
# --------------------------------------------------------------------------- #
def _build_graph():
    builder = StateGraph(AuditState)
    builder.add_node("ingest_vision_node", ingest_vision_node)
    builder.add_node("retrieve_policy_node", retrieve_policy_node)
    builder.add_node("verify_and_score_node", verify_and_score_node)
    builder.add_edge(START, "ingest_vision_node")
    builder.add_edge("ingest_vision_node", "retrieve_policy_node")
    builder.add_edge("retrieve_policy_node", "verify_and_score_node")
    builder.add_edge("verify_and_score_node", END)
    return builder.compile()


_GRAPH = None
if LANGGRAPH_AVAILABLE:
    try:
        _GRAPH = _build_graph()
    except Exception:  # pragma: no cover - defensive
        _GRAPH = None


def run_audit(document: Dict[str, Any], file_path: str) -> Dict[str, Any]:
    """Run the audit pipeline and return a serialisable result bundle."""
    initial: AuditState = {
        "document": document,
        "file_path": file_path,
        "pages": [],
        "page_images": [],
        "text": "",
        "policies": [],
        "findings": [],
        "summary": "",
        "risk_score": 0.0,
        "score_explanation": "",
        "engine": "rules_fallback",
        "model": None,
        "warnings": [],
        "trace": [],
    }

    if _GRAPH is not None:
        final = _GRAPH.invoke(initial)
    else:  # sequential fallback keeps the API usable if LangGraph cannot load
        state = ingest_vision_node(initial)
        state = retrieve_policy_node(state)
        final = verify_and_score_node(state)
        final.setdefault("warnings", [])
        final["warnings"] = list(final["warnings"]) + ["LangGraph runtime was unavailable; nodes ran sequentially."]

    trace = final.get("trace") or []
    if LANGGRAPH_AVAILABLE and _GRAPH is not None:
        trace = [
            {
                "node": "langgraph",
                "status": "completed",
                "detail": "Graph executed: ingest_vision_node -> retrieve_policy_node -> verify_and_score_node",
                "duration_ms": 0,
            }
        ] + trace

    return {
        "pages": final.get("pages") or [],
        "findings": final.get("findings") or [],
        "summary": final.get("summary") or "",
        "risk_score": float(final.get("risk_score") or 0),
        "score_explanation": final.get("score_explanation") or "",
        "engine": final.get("engine") or "rules_fallback",
        "model": final.get("model"),
        "warnings": final.get("warnings") or [],
        "trace": trace,
        "policies": [
            {
                "policy_code": p.get("policy_code"),
                "policy_name": p.get("policy_name"),
                "category": p.get("category"),
                "matched_keywords": p.get("matched_keywords") or [],
            }
            for p in (final.get("policies") or [])
        ],
        "langgraph": LANGGRAPH_AVAILABLE and _GRAPH is not None,
    }
