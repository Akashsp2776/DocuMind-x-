"""Professional PDF audit report generation for DocuMind-X (ReportLab)."""

from __future__ import annotations

import io
from datetime import datetime
from typing import Any, Dict, List, Optional
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

NAVY = colors.HexColor("#0B1F3A")
SLATE = colors.HexColor("#334155")
MUTED = colors.HexColor("#64748B")
ACCENT = colors.HexColor("#2563EB")
LIGHT = colors.HexColor("#F1F5F9")
BORDER = colors.HexColor("#E2E8F0")
SEVERITY_COLORS = {
    "Critical": colors.HexColor("#B91C1C"),
    "High": colors.HexColor("#C2410C"),
    "Medium": colors.HexColor("#B45309"),
    "Low": colors.HexColor("#15803D"),
}


def _styles() -> Dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    return {
        "brand": ParagraphStyle("brand", parent=base["Title"], fontName="Helvetica-Bold", fontSize=20,
                                textColor=NAVY, alignment=TA_LEFT, spaceAfter=2, leading=24),
        "tagline": ParagraphStyle("tagline", parent=base["Normal"], fontName="Helvetica", fontSize=9,
                                  textColor=MUTED, spaceAfter=14, leading=12),
        "title": ParagraphStyle("title", parent=base["Heading1"], fontName="Helvetica-Bold", fontSize=15,
                                textColor=NAVY, spaceBefore=6, spaceAfter=8, leading=19),
        "h2": ParagraphStyle("h2", parent=base["Heading2"], fontName="Helvetica-Bold", fontSize=11.5,
                             textColor=NAVY, spaceBefore=14, spaceAfter=6, leading=15),
        "body": ParagraphStyle("body", parent=base["BodyText"], fontName="Helvetica", fontSize=9.5,
                               textColor=SLATE, leading=14, spaceAfter=6),
        "small": ParagraphStyle("small", parent=base["BodyText"], fontName="Helvetica", fontSize=8,
                                textColor=MUTED, leading=11),
        "cell": ParagraphStyle("cell", parent=base["BodyText"], fontName="Helvetica", fontSize=8.5,
                               textColor=SLATE, leading=11),
        "cellbold": ParagraphStyle("cellbold", parent=base["BodyText"], fontName="Helvetica-Bold", fontSize=8.5,
                                   textColor=NAVY, leading=11),
        "evidence": ParagraphStyle("evidence", parent=base["BodyText"], fontName="Helvetica-Oblique", fontSize=8.5,
                                   textColor=SLATE, leading=12, leftIndent=8, borderPadding=6,
                                   backColor=LIGHT, spaceBefore=4, spaceAfter=4),
    }


def _money(value: Any) -> str:
    try:
        return f"INR {float(value):,.2f}"
    except (TypeError, ValueError):
        return "INR 0.00"


def _p(text: Any, style: ParagraphStyle) -> Paragraph:
    return Paragraph(escape(str(text if text is not None else "")), style)


def _footer(canvas, doc) -> None:
    canvas.saveState()
    width, _ = A4
    canvas.setStrokeColor(BORDER)
    canvas.setLineWidth(0.6)
    canvas.line(18 * mm, 16 * mm, width - 18 * mm, 16 * mm)
    canvas.setFont("Helvetica", 7.5)
    canvas.setFillColor(MUTED)
    canvas.drawString(18 * mm, 11 * mm, "DocuMind-X  |  Multi-Modal Intelligent Document & Legacy Contract Auditor")
    canvas.drawRightString(width - 18 * mm, 11 * mm, f"Page {doc.page}")
    canvas.restoreState()


def _brand_header(story: List[Any], styles: Dict[str, ParagraphStyle]) -> None:
    header = Table(
        [[_p("DocuMind-X", styles["brand"])],
         [_p("Multi-Modal Intelligent Document &amp; Legacy Contract Auditor  |  BFSI Compliance", styles["tagline"])]],
        colWidths=[174 * mm],
    )
    header.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), LIGHT),
                ("LINEBELOW", (0, 0), (-1, -1), 2, ACCENT),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                ("TOPPADDING", (0, 0), (0, 0), 10),
                ("BOTTOMPADDING", (0, -1), (-1, -1), 4),
            ]
        )
    )
    story.append(header)
    story.append(Spacer(1, 10))


def _info_table(rows: List[List[Any]], styles: Dict[str, ParagraphStyle], widths=(46 * mm, 128 * mm)) -> Table:
    data = [[_p(k, styles["cellbold"]), _p(v, styles["cell"])] for k, v in rows]
    table = Table(data, colWidths=list(widths))
    table.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.5, BORDER),
                ("BACKGROUND", (0, 0), (0, -1), LIGHT),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    return table


def generate_audit_report(
    document: Dict[str, Any],
    findings: List[Dict[str, Any]],
    reconciliations: Optional[List[Dict[str, Any]]] = None,
    audit_meta: Optional[Dict[str, Any]] = None,
    generated_by: str = "DocuMind-X",
) -> bytes:
    """Build the audit report PDF from persisted audit results and return bytes."""
    styles = _styles()
    meta = audit_meta or {}
    reconciliations = reconciliations or []
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=16 * mm,
        bottomMargin=22 * mm,
        title=f"DocuMind-X Audit Report - {document.get('document_name')}",
        author="DocuMind-X",
    )
    story: List[Any] = []
    _brand_header(story, styles)
    story.append(_p("AI Compliance Audit Report", styles["title"]))

    audited_at = meta.get("audited_at") or document.get("audited_at") or datetime.utcnow().isoformat()
    story.append(
        _info_table(
            [
                ("Document", document.get("document_name") or "Untitled document"),
                ("Original file", document.get("original_filename") or "-"),
                ("Category", (document.get("category") or document.get("document_type") or "-")),
                ("Audited by", meta.get("audited_by") or generated_by),
                ("Audit date", str(audited_at)[:19].replace("T", " ")),
                ("Engine", meta.get("engine_label") or "DocuMind-X audit engine"),
                ("Report generated", datetime.utcnow().strftime("%d %b %Y %H:%M UTC")),
            ],
            styles,
        )
    )

    story.append(_p("Executive summary", styles["h2"]))
    story.append(_p(document.get("summary") or "No executive summary was recorded for this audit.", styles["body"]))

    score = document.get("overall_risk_score") or 0
    counts = {level: sum(1 for f in findings if f.get("severity") == level) for level in SEVERITY_COLORS}
    story.append(_p("Overall risk score", styles["h2"]))
    score_table = Table(
        [
            [
                _p(f"<b>{float(score):.0f}</b> / 100", ParagraphStyle("score", fontName="Helvetica-Bold", fontSize=26,
                                                                     textColor=NAVY, leading=30)),
                _p(
                    f"Critical: {counts['Critical']}<br/>High: {counts['High']}<br/>"
                    f"Medium: {counts['Medium']}<br/>Low: {counts['Low']}<br/>Total findings: {len(findings)}",
                    styles["cell"],
                ),
            ]
        ],
        colWidths=[58 * mm, 116 * mm],
    )
    score_table.setStyle(
        TableStyle(
            [
                ("BOX", (0, 0), (-1, -1), 0.6, BORDER),
                ("BACKGROUND", (0, 0), (0, 0), LIGHT),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    story.append(score_table)
    if meta.get("score_explanation"):
        story.append(Spacer(1, 4))
        story.append(_p(meta["score_explanation"], styles["small"]))

    story.append(PageBreak())
    story.append(_p("Detailed findings", styles["h2"]))
    if not findings:
        story.append(_p("No compliance findings were recorded for this document.", styles["body"]))
    for index, finding in enumerate(findings, start=1):
        severity = finding.get("severity") or "Medium"
        block: List[Any] = [
            _p(f"{index}. {finding.get('finding_title') or 'Finding'}", styles["h2"]),
            _info_table(
                [
                    ("Severity", severity),
                    ("Risk score", f"{float(finding.get('risk_score') or 0):.0f}"),
                    ("Policy reference", f"{finding.get('policy_id') or '-'} {finding.get('policy_name') or ''}".strip()),
                    ("Page reference", finding.get("page_number") or "Not verified"),
                    ("Verification", "Flagged for manual verification" if finding.get("needs_verification") else "Evidence located in document"),
                ],
                styles,
            ),
            Spacer(1, 4),
            _p(finding.get("finding_description") or "", styles["body"]),
        ]
        if finding.get("evidence_text"):
            block.append(_p(f"Evidence: \u201c{finding.get('evidence_text')}\u201d", styles["evidence"]))
        if finding.get("recommendation"):
            block.append(_p(f"<b>Recommended action:</b> {escape(str(finding.get('recommendation')))}", styles["body"]))
        if finding.get("corrective_clause"):
            block.append(_p(f"<b>Suggested corrective clause:</b> {escape(str(finding.get('corrective_clause')))}", styles["body"]))
        block.append(Spacer(1, 6))
        story.append(KeepTogether(block))

    if reconciliations:
        story.append(PageBreak())
        story.append(_p("Invoice reconciliation summary", styles["h2"]))
        header = [
            _p("Line item", styles["cellbold"]),
            _p("Contract", styles["cellbold"]),
            _p("Invoiced", styles["cellbold"]),
            _p("Difference", styles["cellbold"]),
            _p("Status", styles["cellbold"]),
        ]
        data = [header]
        for row in reconciliations:
            data.append(
                [
                    _p(row.get("line_item"), styles["cell"]),
                    _p(_money(row.get("contractual_amount")), styles["cell"]),
                    _p(_money(row.get("invoiced_amount")), styles["cell"]),
                    _p(_money(row.get("difference_amount")), styles["cell"]),
                    _p(str(row.get("reconciliation_status") or "").replace("_", " "), styles["cell"]),
                ]
            )
        table = Table(data, colWidths=[62 * mm, 26 * mm, 26 * mm, 26 * mm, 34 * mm], repeatRows=1)
        style = [
            ("GRID", (0, 0), (-1, -1), 0.5, BORDER),
            ("BACKGROUND", (0, 0), (-1, 0), NAVY),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]
        for index, row in enumerate(reconciliations, start=1):
            if row.get("reconciliation_status") not in ("matched", "underbilled"):
                style.append(("BACKGROUND", (0, index), (-1, index), colors.HexColor("#FEF2F2")))
        table.setStyle(TableStyle(style))
        story.append(table)
        for row in reconciliations:
            if row.get("explanation"):
                story.append(Spacer(1, 3))
                story.append(_p(f"<b>{escape(str(row.get('line_item')))}:</b> {escape(str(row.get('explanation')))}", styles["small"]))

    story.append(Spacer(1, 14))
    story.append(_p("Human verification disclaimer", styles["h2"]))
    story.append(
        _p(
            "This report was generated by DocuMind-X from the audit results stored in the application database. "
            "Findings are decision support only and do not constitute legal advice or an official regulatory "
            "interpretation. Every finding, page reference and evidence excerpt must be verified by a qualified "
            "auditor before any contractual, financial or regulatory action is taken. Policies included with this "
            "installation are demonstration samples.",
            styles["small"],
        )
    )

    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return buffer.getvalue()
