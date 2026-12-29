import io, os, re, time, imaplib, xmlrpc.client
from datetime import datetime
from email.message import EmailMessage
from dotenv import load_dotenv
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

load_dotenv()
URL, DB, USER, KEY = (os.getenv(k) for k in ("ODOO_URL", "ODOO_DB", "ODOO_USER", "ODOO_API_KEY"))
VENDOR, GSTIN = "CATNIP INFOTECH PRIVATE LIMITED", "29AABCC1234D1Z5"
uid = xmlrpc.client.ServerProxy(f"{URL}/xmlrpc/2/common").authenticate(DB, USER, KEY, {})
models = xmlrpc.client.ServerProxy(f"{URL}/xmlrpc/2/object")


def odoo(model, method, args, kwargs=None):
    return models.execute_kw(DB, uid, KEY, model, method, args, kwargs or {})


mail = imaplib.IMAP4_SSL("imap.gmail.com")
mail.login(os.getenv("MAIL_USER"), os.getenv("MAIL_APP_PASSWORD"))
stamp = datetime.now().strftime("%H%M%S")

for n in range(13, 21):
    po = f"P000{n}"
    line = odoo("purchase.order.line", "search_read", [[["order_id.name", "=", po]]],
                {"fields": ["name", "product_qty", "price_unit"]})[0]
    name = re.sub(r"^\[.*?\]\s*", "", line["name"].splitlines()[0])
    qty, price = line["product_qty"], line["price_unit"]
    if n == 15:
        qty = 60 
         # test: Packing Tape billed 60, ordered 50
    sub = qty * price
    number = f"INV-{po}-{stamp}"

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    rows = ["TAX INVOICE", VENDOR, "GSTIN: " + GSTIN, "Invoice Number: " + number,
            "Invoice Date: " + datetime.now().strftime("%d-%m-%Y"),
            "PO Reference: " + po, "Currency: INR", "",
            "Description: " + name, f"Quantity: {qty:g}", f"Unit Price: {price:.2f}",
            f"Amount: {sub:.2f}", "",
            f"Subtotal: {sub:.2f}", f"GST @ 18%: {sub * 0.18:.2f}",
            f"Total Amount: {sub * 1.18:.2f}"]
    for i, text in enumerate(rows):
        c.drawString(50, 800 - i * 22, text)
    c.save()

    msg = EmailMessage()
    msg["From"] = msg["To"] = os.getenv("MAIL_USER")
    msg["Subject"] = f"Invoice {number} from {VENDOR}"
    msg.set_content("Please find our invoice attached.")
    msg.add_attachment(buf.getvalue(), maintype="application", subtype="pdf",
                       filename=number + ".pdf")
    status, _ = mail.append("INBOX", "", imaplib.Time2Internaldate(time.time()), msg.as_bytes())
    print(status, number, name, f"total {sub * 1.18:.2f}")

mail.logout()

import io, os, time, imaplib
from datetime import datetime
from email.message import EmailMessage
from dotenv import load_dotenv
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

load_dotenv()
USER = os.getenv("MAIL_USER")
CATNIP = ("CATNIP INFOTECH PRIVATE LIMITED", "29AABCC1234D1Z5")
UNKNOWN = ("SAMPLE UNKNOWN TRADERS", "29ZZZZZ9999Z1Z9")


def make_pdf(number, supplier, gstin, po, item, qty, price):
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    sub = qty * price
    rows = ["TAX INVOICE", supplier, "GSTIN: " + gstin, "Invoice Number: " + number,
            "Invoice Date: " + datetime.now().strftime("%d-%m-%Y"),
            "PO Reference: " + po, "Currency: INR", "",
            "Description: " + item, f"Quantity: {qty}", f"Unit Price: {price:.2f}",
            f"Amount: {sub:.2f}", "", f"Subtotal: {sub:.2f}",
            f"GST @ 18%: {sub * 0.18:.2f}", f"Total Amount: {sub * 1.18:.2f}"]
    for i, text in enumerate(rows):
        c.drawString(50, 800 - i * 22, text)
    c.save()
    return buf.getvalue()


stamp = datetime.now().strftime("%H%M%S")
clean = (f"INV-{stamp}-CLEAN", *CATNIP, "P00013", "A4 Copier Paper", 20, 250)
cases = [
    clean,
    (f"INV-{stamp}-REVIEW", *CATNIP, "P00016", "Hex Bolt M10x50 SS", 200, 15),
    (f"INV-{stamp}-REJECT", *UNKNOWN, "P00020", "Industrial Cable 2.5 sq mm 90m", 5, 2200),
    clean,  # sent twice to show Duplicate
]

mail = imaplib.IMAP4_SSL("imap.gmail.com")
mail.login(USER, os.getenv("MAIL_APP_PASSWORD"))
for case in cases:
    number = case[0]
    msg = EmailMessage()
    msg["From"] = msg["To"] = USER
    msg["Subject"] = f"Invoice {number} from {case[1]}"
    msg.set_content("Please find our invoice attached.")
    msg.add_attachment(make_pdf(*case), maintype="application", subtype="pdf",
                       filename=number + ".pdf")
    status, _ = mail.append("INBOX", "", imaplib.Time2Internaldate(time.time()), msg.as_bytes())
    print(status, number)
mail.logout()
