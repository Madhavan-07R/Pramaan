import os
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

os.makedirs("inbox_pdfs", exist_ok=True)
path = "inbox_pdfs/invoice_009.pdf"

c = canvas.Canvas(path, pagesize=A4)
w, h = A4
y = h - 60

def line(text, size=11, gap=20, bold=False):
    global y
    c.setFont("Helvetica-Bold" if bold else "Helvetica", size)
    c.drawString(50, y, text)
    y -= gap

line("TAX INVOICE", 18, 32, True)
line("CATNIP INFOTECH PRIVATE LIMITED", 13, 18, True)
line("17th Cross Road, 19th Main Rd, Sector 4, HSR Layout")
line("Bengaluru, Karnataka, India")
line("GSTIN: 29AABCC1234D1Z5", gap=30)

line("Invoice Number: INV-2026-009")
line("Invoice Date: 01-12-2026")
line("PO Reference: P00012", gap=30)

line("Description          Qty      Unit Price      Amount", bold=True, gap=24)
line("Wireless Mouse         10          500.00         5000.00", gap=30)

line("Subtotal: 5000.00")
line("GST @ 18%: 900.00")
line("Total Amount: 5900.00", 13, 20, True)
line("Currency: INR")

c.save()
print("Created", path)
