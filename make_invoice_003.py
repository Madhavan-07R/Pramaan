import os
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

os.makedirs("invoices", exist_ok=True)
path = "invoices/invoice_003.pdf"

c = canvas.Canvas(path, pagesize=A4)
w, h = A4
y = h - 60

def line(text, size=11, gap=20, bold=False):
    global y
    c.setFont("Helvetica-Bold" if bold else "Helvetica", size)
    c.drawString(50, y, text)
    y -= gap

line("TAX INVOICE", 18, 32, True)
line("XYZ TRADERS PRIVATE LIMITED", 13, 18, True)
line("45 Park Street")
line("Mumbai, Maharashtra, India")
line("GSTIN: 27AAACX9999Z1Z2", gap=30)

line("Invoice Number: XYZ-5001")
line("Invoice Date: 01-12-2026")
line("PO Reference: P00099", gap=30)

line("Description          Qty      Unit Price      Amount", bold=True, gap=24)
line("Keyboard               5         1000.00         5000.00", gap=30)

line("Subtotal: 5000.00")
line("GST @ 18%: 900.00")
line("Total Amount: 5900.00", 13, 20, True)
line("Currency: INR")

c.save()
print("Created", path)
