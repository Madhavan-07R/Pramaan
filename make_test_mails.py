import os, xmlrpc.client
from dotenv import load_dotenv

load_dotenv()
URL, DB, USER, KEY = (os.getenv(k) for k in ("ODOO_URL", "ODOO_DB", "ODOO_USER", "ODOO_API_KEY"))
uid = xmlrpc.client.ServerProxy(f"{URL}/xmlrpc/2/common").authenticate(DB, USER, KEY, {})
models = xmlrpc.client.ServerProxy(f"{URL}/xmlrpc/2/object")


def odoo(model, method, args, kwargs=None):
    return models.execute_kw(DB, uid, KEY, model, method, args, kwargs or {})


ITEMS = [("A4 Copier Paper", 20, 250), ("Corrugated Carton Box", 100, 35),
         ("Packing Tape", 50, 45), ("Hex Bolt", 200, 12), ("Nitrile Safety Gloves", 100, 60),
         ("LED Tube Light", 10, 320), ("Stretch Wrap Film", 10, 450), ("Industrial Cable", 5, 2200)]

vendor = odoo("res.partner", "search", [[["vat", "=", "29AABCC1234D1Z5"]]])[0]
inr = odoo("res.currency", "search", [[["name", "=", "INR"]]])[0]
fields = odoo("purchase.order.line", "fields_get", [], {"attributes": ["string"]})
tax_field = "tax_ids" if "tax_ids" in fields else "taxes_id"
tax = odoo("purchase.order.line", "search_read", [[["order_id.name", "=", "P00011"]]],
           {"fields": [tax_field]})[0][tax_field]

for name, qty, price in ITEMS:
    origin = "PRAMAAN-" + name
    po = odoo("purchase.order", "search", [[["origin", "=", origin], ["state", "!=", "cancel"]]])
    if not po:
        found = odoo("product.product", "search_read", [[["name", "ilike", name]]],
                     {"fields": ["name"], "limit": 1})
        if found:
            pid, full = found[0]["id"], found[0]["name"]
        else:
            pid, full = odoo("product.product", "create", [{"name": name, "standard_price": price}]), name
        po = [odoo("purchase.order", "create", [{
            "partner_id": vendor, "currency_id": inr, "origin": origin,
            "order_line": [(0, 0, {"product_id": pid, "name": full, "product_qty": qty,
                                   "price_unit": price, tax_field: [(6, 0, tax)]})]}])]
        odoo("purchase.order", "button_confirm", [po])
    r = odoo("purchase.order", "read", [po], {"fields": ["name", "amount_total"]})[0]
    print(f"{r['name']}  {name}  qty {qty} x {price}  total {r['amount_total']}")

"""Create 3 test invoice emails (unread, with a PDF) in your own mailbox."""
import io
import os
import time
import imaplib
from datetime import datetime
from email.message import EmailMessage
from dotenv import load_dotenv
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

load_dotenv()
USER = os.getenv("MAIL_USER")
VENDOR = ("CATNIP INFOTECH PRIVATE LIMITED", "29AABCC1234D1Z5")
UNKNOWN = ("SAMPLE UNKNOWN TRADERS", "29ZZZZZ9999Z1Z9")


def make_pdf(number, supplier, gstin, qty):
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    sub = qty * 500
    lines = [
        "TAX INVOICE", supplier, "GSTIN: " + gstin, "",
        "Invoice Number: " + number,
        "Invoice Date: " + datetime.now().strftime("%d-%m-%Y"),
        "PO Reference: P00011", "",
        "Description          Qty      Unit Price      Amount",
        f"Wireless Mouse        {qty}          500.00         {sub:.2f}", "",
        f"Subtotal: {sub:.2f}",
        f"GST @ 18%: {sub * 0.18:.2f}",
        f"Total Amount: {sub * 1.18:.2f}",
        "Currency: USD",  # P00011 is in USD
    ]
    for i, text in enumerate(lines):
        c.drawString(50, 780 - i * 22, text)
    c.save()
    return buf.getvalue()


mail = imaplib.IMAP4_SSL("imap.gmail.com")
mail.login(USER, os.getenv("MAIL_APP_PASSWORD"))
stamp = datetime.now().strftime("%H%M%S")
cases = [("A", VENDOR, 10), ("B", VENDOR, 12), ("C", UNKNOWN, 10)]

for code, (supplier, gstin), qty in cases:
    number = f"INV-MAIL-{stamp}-{code}"
    msg = EmailMessage()
    msg["From"] = msg["To"] = USER
    msg["Subject"] = f"Invoice {number} from {supplier}"
    msg.set_content("Please find our invoice attached.")
    msg.add_attachment(make_pdf(number, supplier, gstin, qty), maintype="application",
                       subtype="pdf", filename=number + ".pdf")
    status, _ = mail.append("INBOX", "", imaplib.Time2Internaldate(time.time()), msg.as_bytes())
    print(status, msg["Subject"])

mail.logout()
