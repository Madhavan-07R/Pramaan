"""PRAMAAN API. Run: python -m uvicorn api:api --reload --port 8000"""
import os
import re
import sys
import json
import glob
import time
import hmac
import base64
import hashlib
import secrets
import threading
import subprocess
import xmlrpc.client
from datetime import datetime

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, UploadFile, File, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))
RESULTS_DIR = os.path.join(BASE_DIR, "results")
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")  # not inbox_pdfs, so the scheduler does not run it twice
URL, DB = os.getenv("ODOO_URL"), os.getenv("ODOO_DB")
USER, KEY = os.getenv("ODOO_USER"), os.getenv("ODOO_API_KEY")
MAX_BYTES = 4_500_000  # Bedrock document size limit

SECRET = os.getenv("PRAMAAN_SECRET")
if not SECRET:
    SECRET = secrets.token_hex(32)
    print("WARNING: PRAMAAN_SECRET is not set in .env, so logins end whenever the API restarts")
TOKEN_HOURS = 8

api = FastAPI(title="PRAMAAN API")
run_lock = threading.Lock()


# ---------- Login ----------
def b64(data):
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def unb64(text):
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def sign(payload):
    return b64(hmac.new(SECRET.encode(), payload.encode(), hashlib.sha256).digest())


def make_token(user):
    data = {**user, "exp": int(time.time()) + TOKEN_HOURS * 3600}
    payload = b64(json.dumps(data).encode())
    return payload + "." + sign(payload)


def read_token(token):
    try:
        payload, signature = token.split(".")
        if not hmac.compare_digest(signature, sign(payload)):
            return None
        data = json.loads(unb64(payload))
        return data if data.get("exp", 0) > time.time() else None
    except Exception:
        return None


PUBLIC_PATHS = {"/api/login"}


@api.middleware("http")
async def require_login(request: Request, call_next):
    path = request.url.path
    if path.startswith("/api/") and path not in PUBLIC_PATHS and request.method != "OPTIONS":
        header = request.headers.get("authorization", "")
        user = read_token(header[7:]) if header.lower().startswith("bearer ") else None
        if not user:
            return JSONResponse({"detail": "Please sign in"}, status_code=401)
        request.state.user = user
    return await call_next(request)


FAILS = {}  # failed sign-in times, per address and email


def check_lockout(key):
    now = time.time()
    recent = [t for t in FAILS.get(key, []) if now - t < 300]
    FAILS[key] = recent
    if len(recent) >= 5:
        raise HTTPException(429, "Too many failed attempts. Try again in 5 minutes")


class LoginBody(BaseModel):
    email: str
    password: str


@api.post("/api/login")
def login(body: LoginBody, request: Request):
    name = body.email.strip()
    host = request.client.host if request.client else "?"
    key = f"{host}|{name.lower()}"
    check_lockout(key)
    try:
        uid = xmlrpc.client.ServerProxy(f"{URL}/xmlrpc/2/common").authenticate(
            DB, name, body.password, {})
    except Exception:
        raise HTTPException(503, "Odoo is not reachable. Check that it is running")
    users = []
    if uid:
        users = odoo("res.users", "search_read",
                     [[["id", "=", uid], ["share", "=", False]]],
                     {"fields": ["name", "login"]})
    if not users:
        FAILS.setdefault(key, []).append(time.time())
        raise HTTPException(401, "Wrong email or password")
    FAILS.pop(key, None)
    user = {"id": users[0]["id"], "name": users[0]["name"], "login": users[0]["login"]}
    return {"token": make_token(user), "user": user}


@api.get("/api/me")
def me(request: Request):
    u = request.state.user
    return {"id": u["id"], "name": u["name"], "login": u["login"]}


# ---------- Data ----------
def odoo(model, method, args, kwargs=None):
    uid = xmlrpc.client.ServerProxy(f"{URL}/xmlrpc/2/common").authenticate(DB, USER, KEY, {})
    models = xmlrpc.client.ServerProxy(f"{URL}/xmlrpc/2/object")
    return models.execute_kw(DB, uid, KEY, model, method, args, kwargs or {})


def load_records():
    records = []
    for path in glob.glob(os.path.join(RESULTS_DIR, "*.json")):
        try:
            with open(path) as f:
                records.append(json.load(f))
        except (OSError, ValueError):
            continue
    return sorted(records, key=lambda r: r.get("started_at") or "", reverse=True)


def get_record(run_id):
    if not re.fullmatch(r"[A-Za-z0-9_-]+", run_id):
        raise HTTPException(400, "Bad run id")
    path = os.path.join(RESULTS_DIR, run_id + ".json")
    if not os.path.exists(path):
        raise HTTPException(404, "Run not found")
    with open(path) as f:
        return json.load(f)


def row(record):
    inv = record.get("invoice") or {}
    return {
        "run_id": record["run_id"],
        "vendor": inv.get("supplier_name"),
        "invoice_number": inv.get("invoice_number"),
        "amount": inv.get("total_amount"),
        "currency": inv.get("currency"),
        "status": record.get("status"),
        "date": record.get("started_at"),
    }


def bill_states(ids):
    if not ids:
        return {}
    bills = odoo("account.move", "search_read", [[["id", "in", ids]]],
                 {"fields": ["name", "state"]})
    return {b["id"]: b for b in bills}


@api.get("/api/dashboard")
def dashboard():
    records = load_records()
    counts = {k: 0 for k in ("clean", "review", "duplicate", "unknown_vendor", "error")}
    for r in records:
        if r.get("status") in counts:
            counts[r["status"]] += 1
    return {"processed": len(records), "counts": counts,
            "latest": [row(r) for r in records[:6]],
            "last_run": records[0]["started_at"] if records else None}


@api.get("/api/invoices")
def invoices():
    return [row(r) for r in load_records()]


@api.get("/api/invoices/{run_id}")
def invoice_detail(run_id: str):
    record = get_record(run_id)
    bill_id = record.get("bill_id") or record.get("duplicate_bill_id")
    record["bill"] = bill_states([bill_id]).get(bill_id) if bill_id else None
    return record


@api.get("/api/invoices/{run_id}/pdf")
def invoice_pdf(run_id: str):
    get_record(run_id)
    path = os.path.join(RESULTS_DIR, run_id + ".pdf")
    if not os.path.exists(path):
        raise HTTPException(404, "PDF not found")
    return FileResponse(path, media_type="application/pdf")


@api.post("/api/upload")
def upload(file: UploadFile = File(...)):
    data = file.file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "PDF is larger than 4.5 MB")
    if not data.startswith(b"%PDF"):
        raise HTTPException(400, "Only PDF files are accepted")

    stem = os.path.splitext(os.path.basename(file.filename or "invoice"))[0]
    stem = re.sub(r"[^A-Za-z0-9_-]", "_", stem)[:60]
    name = f"{stem}_{datetime.now():%H%M%S%f}.pdf"
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    path = os.path.join(UPLOAD_DIR, name)
    with open(path, "wb") as f:
        f.write(data)

    with run_lock:  # one upload at a time, so two copies cannot both create a bill
        try:
            done = subprocess.run(
                [sys.executable, os.path.join(BASE_DIR, "pramaan_workflow.py"), path],
                cwd=BASE_DIR, capture_output=True, text=True, errors="replace",
                env={**os.environ, "PYTHONIOENCODING": "utf-8"}, timeout=300)
        except subprocess.TimeoutExpired:
            raise HTTPException(504, "The workflow took too long")

    for r in load_records():
        if r.get("pdf_name") == name:
            return r
    raise HTTPException(500, "Workflow failed: " + (done.stderr or done.stdout)[-500:])


@api.get("/api/finance-queue")
def finance_queue():
    records = [r for r in load_records() if r.get("bill_id")]
    states = bill_states([r["bill_id"] for r in records])
    return [{**row(r), "bill_id": r["bill_id"], "bill_url": r.get("bill_url")}
            for r in records
            if states.get(r["bill_id"], {}).get("state") == "draft"]


def change_bill(run_id, method, wanted):
    bill_id = get_record(run_id).get("bill_id")
    if not bill_id:
        raise HTTPException(400, "This run has no draft bill")
    state = bill_states([bill_id]).get(bill_id, {}).get("state")
    if state != "draft":
        raise HTTPException(409, f"Bill is not in draft (state: {state})")
    error = None
    try:
        odoo("account.move", method, [[bill_id]])
    except xmlrpc.client.Fault as e:
        error = e.faultString[-300:]  # checked against the real state below
    state = bill_states([bill_id]).get(bill_id, {}).get("state")
    if state != wanted:
        raise HTTPException(400, error or "Odoo did not change the bill")
    return {"bill_id": bill_id, "state": state}


@api.post("/api/invoices/{run_id}/approve")
def approve(run_id: str):
    return change_bill(run_id, "action_post", "posted")


@api.post("/api/invoices/{run_id}/reject")
def reject(run_id: str):
    return change_bill(run_id, "button_cancel", "cancel")
# ---------- Only Finance Reviewer can approve or reject ----------
import json
from fastapi.responses import JSONResponse, Response

SIGNED_IN = {}  # login token -> user name


@api.middleware("http")
async def finance_only(request, call_next):
    path = request.url.path.rstrip("/")
    if path.endswith(("/approve", "/reject")):
        token = request.headers.get("authorization", "").removeprefix("Bearer ")
        if SIGNED_IN.get(token) != "Finance Reviewer":
            return JSONResponse({"detail": "Only the Finance Reviewer can do this"}, status_code=403)
    response = await call_next(request)
    if path == "/api/login" and response.status_code == 200:
        body = b"".join([chunk async for chunk in response.body_iterator])
        data = json.loads(body)
        SIGNED_IN[data["token"]] = data["user"]["name"]
        return Response(body, status_code=200, headers=dict(response.headers))
    return response


# ---------- Audit log ----------
from fastapi import Request
import json as _json
import os as _os
from datetime import datetime as _dt
from glob import glob as _glob

_HERE = _os.path.dirname(_os.path.abspath(__file__))
_AUDIT = _os.path.join(_HERE, "logs", "audit.jsonl")


def _write(user, category, action, detail="", failed=False):
    _os.makedirs(_os.path.dirname(_AUDIT), exist_ok=True)
    event = {"when": _dt.now().isoformat(timespec="seconds"), "user": user,
             "category": category, "action": action, "detail": detail, "failed": failed}
    with open(_AUDIT, "a", encoding="utf-8") as f:
        f.write(_json.dumps(event) + "\n")


@api.middleware("http")
async def audit(request, call_next):
    path = request.url.path.rstrip("/")
    token = request.headers.get("authorization", "").removeprefix("Bearer ")
    email = ""
    if path == "/api/login":
        try:
            email = str(_json.loads(await request.body()).get("email", ""))[:100]
        except ValueError:
            pass
    response = await call_next(request)
    failed = response.status_code >= 400
    user = SIGNED_IN.get(token, "Unknown")
    if path == "/api/login":
        _write(email, "Login", "login failed" if failed else "login", failed=failed)
    elif path.endswith(("/approve", "/reject")):
        _write(user, "Approval", "bill." + path.split("/")[-1], path.split("/")[-2], failed)
    elif path == "/api/upload":
        _write(user, "Upload", "invoice.upload", failed=failed)
    return response


@api.get("/api/audit")
def audit_log(request: Request):
    token = request.headers.get("authorization", "").removeprefix("Bearer ")
    if token not in SIGNED_IN:
        return JSONResponse({"detail": "Please sign in again"}, status_code=401)
    if SIGNED_IN.get(token) != "Admin":
        return JSONResponse({"detail": "Only Admin can see the audit log"}, status_code=403)
    events = []
    if _os.path.exists(_AUDIT):
        with open(_AUDIT, encoding="utf-8") as f:
            events = [_json.loads(line) for line in f if line.strip()]
    for path in _glob(_os.path.join(_HERE, "results", "*.json")):
        with open(path, encoding="utf-8", errors="replace") as f:
            r = _json.load(f)
        number = (r.get("invoice") or {}).get("invoice_number") or r.get("pdf_name")
        events.append({"when": r.get("started_at"), "user": "Automation", "category": "Invoice",
                       "action": "invoice." + str(r.get("status")), "detail": number,
                       "failed": r.get("status") == "error"})
    return sorted(events, key=lambda e: e["when"] or "", reverse=True)[:500]
