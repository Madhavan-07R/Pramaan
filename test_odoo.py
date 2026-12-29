import os
import xmlrpc.client
from dotenv import load_dotenv

load_dotenv()

URL = os.getenv("ODOO_URL")
DB = os.getenv("ODOO_DB")
USER = os.getenv("ODOO_USER")
KEY = os.getenv("ODOO_API_KEY")

common = xmlrpc.client.ServerProxy(f"{URL}/xmlrpc/2/common")
print("Odoo version:", common.version()["server_version"])

uid = common.authenticate(DB, USER, KEY, {})
if not uid:
    print("Login FAILED. Check ODOO_DB, ODOO_USER and ODOO_API_KEY in .env")
    raise SystemExit
print("Login OK, user id:", uid)

models = xmlrpc.client.ServerProxy(f"{URL}/xmlrpc/2/object")
vendors = models.execute_kw(
    DB, uid, KEY,
    "res.partner", "search_read",
    [[["name", "ilike", "catnip"]]],
    {"fields": ["name", "vat", "email"]},
)
print("Vendors found:", vendors)

print("")