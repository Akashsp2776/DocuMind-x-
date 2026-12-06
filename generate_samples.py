import os
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from reportlab.lib.colors import HexColor, red, blue
from reportlab.lib.units import mm

OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "samples")
os.makedirs(OUT_DIR, exist_ok=True)

PAGE_W, PAGE_H = A4
SLATE = HexColor("#0f172a")
INK = HexColor("#334155")
ACCENT = HexColor("#1e293b")

MARGIN_L = 54
MARGIN_R = PAGE_W - 54

def wrap_text(c, text, font, size, max_width):
    words = text.split()
    lines = []
    current = ""
    for word in words:
        trial = (current + " " + word).strip()
        if c.stringWidth(trial, font, size) <= max_width:
            current = trial
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines

def draw_paragraph(c, x, y, text, font, size, leading, max_width, color=INK):
    c.setFont(font, size)
    c.setFillColor(color)
    for line in wrap_text(c, text, font, size, max_width):
        c.drawString(x, y, line)
        y -= leading
    return y

def contract_pdf(path):
    c = canvas.Canvas(path, pagesize=A4)
    c.setTitle("Sample BFSI Contract - Master Services Agreement")

    # ---------- PAGE 1 ----------
    c.setFillColor(SLATE)
    c.rect(0, PAGE_H - 30, PAGE_W, 30, stroke=0, fill=1)
    c.setFillColor(HexColor("#38bdf8"))
    c.setFont("Helvetica-Bold", 13)
    c.drawString(MARGIN_L, PAGE_H - 19, "DOCUMIND-X  |  SAMPLE BFSI MASTER SERVICES AGREEMENT")
    c.setFillColor(INK)
    c.setFont("Helvetica", 8)
    c.drawRightString(MARGIN_R, PAGE_H - 19, "CONFIDENTIAL - LEGACY ARCHIVE COPY")

    y = PAGE_H - 70
    c.setFont("Helvetica-Bold", 17)
    c.drawString(MARGIN_L, y, "MASTER SERVICES AGREEMENT")
    c.setFont("Helvetica-Oblique", 9)
    c.setFillColor(HexColor("#64748b"))
    c.drawString(MARGIN_L, y - 14, "MSA Ref: BFSI-MSA-2025-041  |  Effective Date: 01 April 2025  |  Governing Law: Mumbai, India")
    c.setFillColor(INK)
    y -= 34

    c.setFont("Helvetica-Bold", 10.5)
    c.drawString(MARGIN_L, y, "PARTIES")
    y -= 14
    c.setFont("Helvetica", 9.5)
    c.drawString(MARGIN_L, y, "Client: BankX Financial Services Ltd., Mumbai, Maharashtra, India")
    y -= 12
    c.drawString(MARGIN_L, y, "Vendor: Vendura Tech Solutions Pvt. Ltd., Bangalore, Karnataka, India")
    y -= 22

    def clause(num, title, body):
        nonlocal y
        c.setFont("Helvetica-Bold", 10)
        c.setFillColor(SLATE)
        c.drawString(MARGIN_L, y, f"Clause {num} - {title}")
        y -= 13
        c.setFont("Helvetica", 9.5)
        c.setFillColor(INK)
        y = draw_paragraph(c, MARGIN_L + 14, y, body, "Helvetica", 9.5, 13, MARGIN_R - MARGIN_L - 14)
        y -= 10

    clause("1", "Scope of Services", "Vendor shall provide cloud architecture, security compliance, and API integration services to Client as described in Annexure A (Approved MSA Rate Card). All services shall be delivered from delivery centres located in India.")
    clause("2", "Service Levels", "Vendor shall maintain 99.5% monthly uptime for production services and respond to P1 incidents within 60 minutes. Service credits apply for breaches as set out in Annexure B.")
    clause("3", "Fees and Payment", "Fees shall be payable in Indian Rupees (INR) within 30 days of invoice date, strictly in accordance with the Approved MSA Rate Card set out in Annexure A. Any deviation from the rate card requires written amendment signed by both parties.")
    clause("4", "Data Security and Localization", "4.1 Vendor shall implement industry-standard encryption for customer PII and financial data at rest and in transit. 4.2 Notwithstanding Clause 4.1, Vendor may maintain a real-time mirror of client transaction logs and customer PII in its data centres located in Singapore and Frankfurt for disaster recovery and global load balancing purposes. 4.3 Client reserves the right to audit data residency annually.")

    y -= 6
    c.setStrokeColor(HexColor("#475569"))
    c.setLineWidth(0.5)
    c.line(MARGIN_L, y, MARGIN_R, y)
    y -= 16

    c.setFont("Helvetica-Oblique", 8.5)
    c.setFillColor(HexColor("#64748b"))
    y = draw_paragraph(c, MARGIN_L, y, "Note: This is a scanned legacy archive copy. Stamps and handwritten margin notes may appear on this document and must be reviewed as part of the audit.", "Helvetica-Oblique", 8.5, 11.5, MARGIN_R - MARGIN_L)
    y -= 10

    # Tilted red stamp bottom right
    stamp_x = MARGIN_R - 110
    stamp_y = 90
    c.saveState()
    c.translate(stamp_x, stamp_y)
    c.rotate(22)
    c.setStrokeColor(red)
    c.setLineWidth(2.6)
    c.circle(0, 0, 46, stroke=1, fill=0)
    c.setLineWidth(1.0)
    c.circle(0, 0, 40, stroke=1, fill=0)
    c.setFillColor(red)
    c.setFont("Helvetica-Bold", 9.5)
    c.drawCentredString(0, 10, "LEGACY ARCHIVE")
    c.drawCentredString(0, -2, "STAMP -")
    c.drawCentredString(0, -14, "VERIFIED")
    c.setFont("Helvetica", 7)
    c.drawCentredString(0, -24, "DocuMind-X Legacy Archive")
    c.restoreState()

    # Blue handwritten margin note near Clause 4.2
    note_x = MARGIN_R - 150
    note_y = PAGE_H - 300
    c.saveState()
    c.translate(note_x, note_y)
    c.rotate(-17)
    c.setFillColor(blue)
    c.setFont("Helvetica-Oblique", 9)
    c.drawString(0, 0, "FLAGGED - Clause 4.2 needs RBI")
    c.drawString(0, -12, "Data Localization review")
    c.drawString(0, -24, "(offshore mirror SIN / FRA)")
    c.setStrokeColor(blue)
    c.setLineWidth(1.2)
    c.line(0, -30, 140, -34)
    c.restoreState()

    c.showPage()

    # ---------- PAGE 2 ----------
    c.setFillColor(SLATE)
    c.rect(0, PAGE_H - 30, PAGE_W, 30, stroke=0, fill=1)
    c.setFillColor(HexColor("#38bdf8"))
    c.setFont("Helvetica-Bold", 13)
    c.drawString(MARGIN_L, PAGE_H - 19, "DOCUMIND-X  |  SAMPLE BFSI MASTER SERVICES AGREEMENT")
    c.setFillColor(INK)
    c.setFont("Helvetica", 8)
    c.drawRightString(MARGIN_R, PAGE_H - 19, "Page 2 of 2  |  MSA Ref: BFSI-MSA-2025-041")

    y = PAGE_H - 70
    c.setFont("Helvetica-Bold", 10.5)
    c.drawString(MARGIN_L, y, "MASTER SERVICES AGREEMENT (CONTINUED)")
    y -= 26

    clause("5", "Confidentiality", "Each party shall keep the other's confidential information strictly confidential and shall not disclose it to any third party except as required by law or under RBI regulatory directives.")
    clause("6", "Term and Termination", "The initial term of this Agreement is 36 months from the Effective Date. Either party may terminate for material breach upon 30 days' written notice if the breach remains uncured.")
    clause("7", "Liability", "7.1 Vendor's aggregate liability under this Agreement shall be capped at INR 50,000 (Rupees Fifty Thousand Only), notwithstanding any other provision. 7.2 Nothing in this Agreement excludes liability for gross negligence, wilful default, or breach of confidentiality.")
    clause("8", "Intellectual Property", "All pre-existing intellectual property remains owned by the party that developed it. Deliverables created under this Agreement shall be assigned to Client upon full payment of invoiced fees.")
    clause("9", "Renewal and Miscellaneous", "9.1 This Agreement shall terminate at the end of the initial term unless renewed in writing. 9.2 Amendments must be in writing and signed by authorised representatives. 9.3 Notices shall be sent by registered post or email. 9.4 Notwithstanding Clause 9.1, this Agreement shall auto-renew for successive 12-month terms unless either party gives 15 days' prior written notice of non-renewal before expiry of the then-current term.")

    y -= 8
    c.setStrokeColor(HexColor("#475569"))
    c.setLineWidth(0.5)
    c.line(MARGIN_L, y, MARGIN_R, y)
    y -= 20

    c.setFont("Helvetica-Bold", 9.5)
    c.drawString(MARGIN_L, y, "IN WITNESS WHEREOF the parties have executed this Agreement as of the Effective Date.")
    y -= 26

    c.setFont("Helvetica-Bold", 9)
    c.drawString(MARGIN_L, y, "For BankX Financial Services Ltd.")
    c.drawString(MARGIN_L + 260, y, "For Vendura Tech Solutions Pvt. Ltd.")
    y -= 30
    c.setFont("Helvetica", 8.5)
    c.drawString(MARGIN_L, y, "Authorised Signatory: ____________________")
    c.drawString(MARGIN_L + 260, y, "Authorised Signatory: ____________________")
    y -= 12
    c.drawString(MARGIN_L, y, "Name: R. Iyer, CFO")
    c.drawString(MARGIN_L + 260, y, "Name: S. Mehta, Director")
    y -= 12
    c.drawString(MARGIN_L, y, "Date: 01 April 2025")
    c.drawString(MARGIN_L + 260, y, "Date: 01 April 2025")

    c.showPage()
    c.save()

def invoice_pdf(path):
    c = canvas.Canvas(path, pagesize=A4)
    c.setTitle("Sample Vendor Tax Invoice - INV-2025-0887")

    c.setFillColor(SLATE)
    c.rect(0, PAGE_H - 30, PAGE_W, 30, stroke=0, fill=1)
    c.setFillColor(HexColor("#22c55e"))
    c.setFont("Helvetica-Bold", 13)
    c.drawString(MARGIN_L, PAGE_H - 19, "VENDURA TECH SOLUTIONS PVT. LTD.  |  TAX INVOICE")
    c.setFillColor(INK)
    c.setFont("Helvetica", 8)
    c.drawRightString(MARGIN_R, PAGE_H - 19, "GSTIN: 29AABCV1234Q1Z5  |  PAN: AABCV1234Q")

    y = PAGE_H - 66
    c.setFont("Helvetica-Bold", 10)
    c.drawString(MARGIN_L, y, "TAX INVOICE")
    c.setFont("Helvetica", 9)
    c.setFillColor(HexColor("#64748b"))
    c.drawRightString(MARGIN_R, y, "Invoice No: INV-2025-0887")
    y -= 12
    c.drawRightString(MARGIN_R, y, "Invoice Date: 10 May 2025")
    y -= 14
    c.setFillColor(INK)
    c.setFont("Helvetica-Bold", 9)
    c.drawString(MARGIN_L, y, "Bill To:")
    c.drawString(MARGIN_L + 170, y, "Vendor Details:")
    y -= 12
    c.setFont("Helvetica", 8.5)
    c.drawString(MARGIN_L, y, "BankX Financial Services Ltd.")
    c.drawString(MARGIN_L + 170, y, "Vendura Tech Solutions Pvt. Ltd.")
    y -= 11
    c.drawString(MARGIN_L, y, "Mumbai, Maharashtra, India")
    c.drawString(MARGIN_L + 170, y, "Bangalore, Karnataka, India")
    y -= 11
    c.drawString(MARGIN_L, y, "GSTIN: 27AABCB9876M1ZP")
    c.drawString(MARGIN_L + 170, y, "SAC: 998314 (IT Services)")
    y -= 22

    # Line item table header
    c.setFillColor(ACCENT)
    c.rect(MARGIN_L, y - 6, PAGE_W - MARGIN_L - MARGIN_L, 20, stroke=0, fill=1)
    c.setFillColor(HexColor("#38bdf8"))
    c.setFont("Helvetica-Bold", 8.5)
    c.drawString(MARGIN_L + 6, y - 3, "DESCRIPTION")
    c.drawRightString(MARGIN_R - 120, y - 3, "RATE / UNIT")
    c.drawRightString(MARGIN_R - 60, y - 3, "QTY / HRS")
    c.drawRightString(MARGIN_R - 6, y - 3, "AMOUNT (INR)")
    y -= 20

    rows = [
        ("Senior Cloud Architect - Cloud Migration Support (Annexure A rate: ₹4,500/hr, max 40 hrs/mo)", "₹6,000 / hr", "40 hrs", "2,40,000"),
        ("Security Compliance Audit - Annual PCI-DSS / ISO 27001 audit (flat fee)", "₹85,000 flat", "1", "85,000"),
        ("Security Compliance Audit - DUPLICATE billing (already charged under INV-2025-0812)", "₹85,000 flat", "1", "85,000"),
        ("API Integration Setup - Core banking gateway integration (one-time fee)", "₹1,20,000 one-time", "1", "1,20,000"),
    ]
    c.setFillColor(INK)
    c.setFont("Helvetica", 8.5)
    for desc, rate, qty, amount in rows:
        max_w = PAGE_W - MARGIN_L - MARGIN_L - 220
        lines = wrap_text(c, desc, "Helvetica", 8.5, max_w - 8)
        line_h = 10.5
        block_h = line_h * len(lines)
        c.setFillColor(HexColor("#f8fafc") if rows.index((desc, rate, qty, amount)) % 2 == 0 else HexColor("#ffffff"))
        c.rect(MARGIN_L, y - block_h + 2, PAGE_W - MARGIN_L - MARGIN_L, block_h, stroke=0, fill=1)
        ty = y - 6
        for line in lines:
            c.setFillColor(INK)
            c.drawString(MARGIN_L + 6, ty, line)
            ty -= line_h
        c.setFont("Helvetica-Bold", 8.5)
        c.drawRightString(MARGIN_R - 120, y - 6, rate)
        c.drawRightString(MARGIN_R - 60, y - 6, qty)
        c.drawRightString(MARGIN_R - 6, y - 6, amount)
        c.setFont("Helvetica", 8.5)
        y -= block_h + 5

    y -= 8
    c.setStrokeColor(HexColor("#94a3b8"))
    c.setLineWidth(0.8)
    c.line(MARGIN_R - 190, y, MARGIN_R, y)
    y -= 16

    totals = [
        ("Subtotal", "4,35,000"),
        ("CGST @ 9%", "39,150"),
        ("SGST @ 9%", "39,150"),
        ("TOTAL PAYABLE", "5,13,300"),
    ]
    for label, value in totals:
        bold = label == "TOTAL PAYABLE"
        c.setFont("Helvetica-Bold" if bold else "Helvetica", 9.5 if bold else 9)
        c.setFillColor(SLATE if bold else INK)
        c.drawRightString(MARGIN_R - 100, y, label + ":")
        c.drawRightString(MARGIN_R, y, value)
        y -= 15

    y -= 14
    c.setFont("Helvetica-Oblique", 8)
    c.setFillColor(HexColor("#ef4444"))
    y = draw_paragraph(c, MARGIN_L, y, "Billing exceptions flagged: (1) Senior Cloud Architect billed at ₹6,000/hr instead of approved ₹4,500/hr for 40 hrs (overcharge ₹60,000). (2) Security Compliance Audit charged twice (duplicate ₹85,000; already invoiced under INV-2025-0812). Total billing leakage: ₹1,45,000.", "Helvetica-Oblique", 8, 11, MARGIN_R - MARGIN_L)
    y -= 14
    c.setFont("Helvetica-Oblique", 8)
    c.setFillColor(HexColor("#64748b"))
    c.drawString(MARGIN_L, y, "Payment terms: Net 30. Please quote invoice number on remittance.")

    c.showPage()
    c.save()

if __name__ == "__main__":
    contract_pdf(os.path.join(OUT_DIR, "sample_bfsi_contract.pdf"))
    invoice_pdf(os.path.join(OUT_DIR, "sample_vendor_invoice.pdf"))
    print("samples generated:", OUT_DIR)
