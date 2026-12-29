import os
from PIL import Image, ImageDraw, ImageFont, ImageFilter

os.makedirs("inbox_pdfs", exist_ok=True)
path = "inbox_pdfs/invoice_007_scan.pdf"


def font(name, size):
    for candidate in (rf"C:\Windows\Fonts\{name}", name):
        try:
            return ImageFont.truetype(candidate, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


regular = font("arial.ttf", 30)
bold = font("arialbd.ttf", 34)
title = font("arialbd.ttf", 56)

W, H = 1240, 1754  # A4 at 150 dpi
img = Image.new("L", (W, H), 255)
d = ImageDraw.Draw(img)

y = 100
def line(text, f=regular, gap=50):
    global y
    d.text((100, y), text, font=f, fill=20)
    y += gap

line("TAX INVOICE", title, 90)
line("CATNIP INFOTECH PRIVATE LIMITED", bold, 50)
line("17th Cross Road, 19th Main Rd, Sector 4, HSR Layout")
line("Bengaluru, Karnataka, India")
line("GSTIN: 29AABCC1234D1Z5", gap=80)

line("Invoice Number: INV-2026-007")
line("Invoice Date: 01-12-2026")
line("PO Reference: P00012", gap=80)

line("Description            Qty      Unit Price      Amount", bold, 60)
line("Wireless Mouse           10          500.00         5000.00", gap=80)

line("Subtotal: 5000.00")
line("GST @ 18%: 900.00")
line("Total Amount: 5900.00", bold)
line("Currency: INR")

# Make it look scanned: slight tilt, blur
img = img.rotate(1.3, expand=False, fillcolor=255, resample=Image.BICUBIC)
img = img.filter(ImageFilter.GaussianBlur(1.1))

img.convert("RGB").save(path, "PDF", resolution=150)
print("Created", path)