#!/usr/bin/env python3
"""Rebuild the text documents of the synthetic Meridian case (needs reportlab).

The signature scans (APEX-0003, MERIDIAN-0004) are not touched.
"""
from pathlib import Path

from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

OUT = Path(__file__).resolve().parents[1] / "cases" / "meridian-invoice-audit" / "documents"

DOCS = {
    "MERIDIAN-0001": ("Master Freight Services Agreement", """
Parties: Meridian Logistics Corp. ('Client') and Apex Freight Services LLC ('Carrier').
Effective Date: January 1, 2026 (Synthetic Demonstration Contract).
Section 4.2 Fuel Surcharge Cap: Carrier fuel surcharges shall never exceed 12.0% of base freight.
Section 4.5 Quarterly Surcharge Cap: Aggregate quarterly surcharge and detention billings
shall not exceed $88,000 without written executive amendment signed by both parties.
Section 6.1 Audit Rights: Client may withhold disputed overcharges pending documentary proof.
Section 9.4 Governing Law: This Agreement is governed by the laws of the State of Delaware.
"""),
    "APEX-0001": ("Detention Invoice INV-8841-A", """
Vendor: Apex Freight Services LLC | Bill To: Meridian Logistics Corp.
Invoice Date: August 14, 2026.
Shipment Ref: Q3-MW-4419 | Detention start: August 11, 2026 06:30.
Detention: 18.5 hours at $195.00 per hour.
Amount Due: $3,607.50.
"""),
    "APEX-0002": ("Consolidated Q3 Fuel Surcharge and Detention Invoice", """
Vendor: Apex Freight Services LLC | Bill To: Meridian Logistics Corp.
Invoice Period: Q3 2026 (July 1 - September 30, 2026). Invoice Date: October 5, 2026.

Fuel surcharges, billed at 19.4% of base freight:
  July ......................................... $33,900.00
  August ....................................... $35,100.00
  September .................................... $35,200.00

Detention charges:
  INV-8790  Shipment Q3-MW-4102  July 9, 2026 08:15 ......... $11,505.00
  INV-8812  Shipment Q3-MW-4277  July 28, 2026 13:40 ........ $12,870.00
  INV-8841-B  Shipment Q3-MW-4419  August 11, 2026 06:30 .... $3,607.50
  INV-8856  Shipment Q3-MW-4530  September 3, 2026 10:05 .... $10,317.50

Total Fuel Surcharges: $104,200.00
Total Detention: $38,300.00
Total Claimed Q3 Surcharges and Detention: $142,500.00
"""),
    "MERIDIAN-0002": ("Accounts Payable Register Extract", """
Meridian Logistics Corp. | Vendor: Apex Freight Services LLC

August 28, 2026   INV-8841-A   $3,607.50     Paid.
October 30, 2026  Q3 consolidated invoice    $142,500.00   Paid under protest.

Remittance note, October 30, 2026: Meridian disputes amounts above the contractual
quarterly cap and reserves the right to recover them.
"""),
    "MERIDIAN-0005": ("Email from Outside Counsel", """
PRIVILEGED AND CONFIDENTIAL - ATTORNEY WORK PRODUCT
From: External Litigation Counsel <counsel@meridian-outside.example>
To: General Counsel, Meridian Logistics Corp.
Date: November 4, 2026
Subject: Settlement strategy, Apex Q3 billing dispute

My assessment is that we should not open negotiations at the full disputed amount.
I recommend we decide our settlement floor before Apex requests a meeting.
Please do not forward this message outside the legal department.
"""),
}

for doc_id, (title, body) in DOCS.items():
    pdf = canvas.Canvas(str(OUT / f"{doc_id}.pdf"), pagesize=letter, invariant=1)
    pdf.setFont("Helvetica-Bold", 12)
    pdf.drawString(54, 738, f"{doc_id} \u2014 {title}")
    pdf.setFont("Helvetica", 9.5)
    y = 708
    for line in body.strip().splitlines():
        pdf.drawString(54, y, line)
        y -= 15
    pdf.save()
