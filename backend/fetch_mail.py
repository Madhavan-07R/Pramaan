"""Download PDF attachments from unread invoice emails into inbox_pdfs."""
import os
import re
import email
import imaplib
from datetime import datetime
from email.header import decode_header, make_header
from dotenv import load_dotenv

BASE = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE, ".env"))
INBOX = os.path.join(BASE, "inbox_pdfs")
os.makedirs(INBOX, exist_ok=True)

mail = imaplib.IMAP4_SSL("imap.gmail.com")
mail.login(os.getenv("MAIL_USER"), os.getenv("MAIL_APP_PASSWORD"))
mail.select("INBOX")
_, data = mail.search(None, '(UNSEEN SUBJECT "Invoice")')

saved = 0
for num in data[0].split():
    _, msg_data = mail.fetch(num, "(BODY.PEEK[])")  # stays unread until saved
    msg = email.message_from_bytes(msg_data[0][1])
    for i, part in enumerate(msg.walk()):
        name = str(make_header(decode_header(part.get_filename() or "")))
        content = part.get_payload(decode=True)
        if not name.lower().endswith(".pdf") or not content:
            continue
        if not content.startswith(b"%PDF") or len(content) > 4_500_000:
            print("Skipped (not a valid PDF or too large):", name)
            continue
        stem = re.sub(r"[^A-Za-z0-9_-]", "_", name[:-4])[:60]
        path = os.path.join(INBOX, f"{stem}_{datetime.now():%H%M%S}_{num.decode()}{i}.pdf")
        with open(path, "wb") as f:
            f.write(content)
        print("Downloaded:", path)
        saved += 1
    mail.store(num, "+FLAGS", "\\Seen")

mail.logout()
print(saved, "invoice(s) downloaded")