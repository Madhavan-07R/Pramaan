"""Run once from D:\\PRAMAAN1: adds the Audit log page for the Finance Reviewer only."""
import shutil

API = r'''
# Audit log 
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
    if SIGNED_IN[token] != "Finance Reviewer":
        return JSONResponse({"detail": "Only the Finance Reviewer can view this"}, status_code=403)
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
'''

PAGE = r'''function AuditLog() {
  const { data, error, loading, reload } = useApi('/api/audit')
  const [text, setText] = useState('')
  const [category, setCategory] = useState('')
  const rows = (data || []).filter(
    (e) =>
      (!category || e.category === category) &&
      `${e.user} ${e.action} ${e.detail}`.toLowerCase().includes(text.toLowerCase()),
  )
  const failed = rows.filter((e) => e.failed).length
  const field = {
    background: '#1C1C1C', color: '#fff', border: '1px solid #3a5a33',
    borderRadius: 12, padding: '10px 14px', font: 'inherit',
  }

  function download() {
    const cell = (v) => `"${String(v ?? '').replace(/^[=+\-@]/, "'$&").replace(/"/g, '""')}"`
    const lines = [['When', 'User', 'Category', 'Action', 'Detail'], ...rows.map((e) =>
      [e.when, e.user, e.category, e.action, e.detail])]
    const link = document.createElement('a')
    link.href = URL.createObjectURL(new Blob([lines.map((l) => l.map(cell).join(',')).join('\n')]))
    link.download = 'audit_log.csv'
    link.click()
  }

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Audit log</h1>
          <p className="sub">Who did what, when: logins, uploads, invoice runs and approvals</p>
        </div>
        <button className="btn" onClick={reload}>Refresh</button>
      </div>
      <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap', alignItems: 'center', marginBottom: 16 }}>
        <input style={field} placeholder="Search user, action, invoice…" value={text}
          onChange={(e) => setText(e.target.value)} />
        <select style={field} value={category} onChange={(e) => setCategory(e.target.value)}>
          <option value="">All categories</option>
          {['Login', 'Upload', 'Invoice', 'Approval'].map((c) => <option key={c}>{c}</option>)}
        </select>
        <button className="btn" onClick={download}>Download CSV</button>
        <span>{rows.length} event(s) · <span className="error-text">{failed} failed</span></span>
      </div>
      <Notice loading={loading && !data} error={error} />
      {data && (
        <section className="card">
          <div className="scroll">
            <table className="table">
              <thead>
                <tr><th>When</th><th>User</th><th>Category</th><th>Action</th><th>Detail</th></tr>
              </thead>
              <tbody>
                {rows.map((e, i) => (
                  <tr key={i}>
                    <td>{when(e.when)}</td>
                    <td>{show(e.user)}</td>
                    <td><Badge cls="info">{e.category}</Badge></td>
                    <td className={e.failed ? 'error-text' : ''}>{e.action}</td>
                    <td>{show(e.detail)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </>
  )
}

'''

LAYOUT = "/* ---------- Layout ---------- */"
MENU = "['upload', 'Upload', 'upload'],"
ROUTE = "} else if (route === 'upload') {"


def read(path):
    with open(path, encoding="utf-8-sig") as f:
        return f.read()


FILTER = "finance || key !== 'finance'"
FINANCE_FILTER = "finance || !['finance', 'audit'].includes(key)"

jsx, api = read("web/src/App.jsx"), read("api.py")
added = "function AuditLog" in jsx and "# ---------- Audit log" in api

missing = [] if added else [x for x in (LAYOUT, MENU, ROUTE) if x not in jsx]
if "SIGNED_IN" not in api:
    missing.append("approval guard in api.py")
if FILTER not in jsx and FINANCE_FILTER not in jsx:
    missing.append("Finance menu filter in App.jsx")
if missing:
    raise SystemExit(f"Nothing changed. Missing: {missing}")

shutil.copy2("web/src/App.jsx", "web/src/App.before_audit.jsx")
shutil.copy2("api.py", "api_before_audit.py")

if not added:
    jsx = jsx.replace(LAYOUT, PAGE + LAYOUT, 1)
    jsx = jsx.replace(MENU, MENU + "\n    ['audit', 'Audit log', 'clock'],", 1)
    jsx = jsx.replace(ROUTE, "} else if (route === 'audit') {\n    page = <AuditLog />\n  " + ROUTE, 1)
    api = api.rstrip() + "\n\nfrom fastapi import Request\n" + API

# Finance Reviewer only: menu, page and API
jsx = jsx.replace(FILTER, FINANCE_FILTER, 1)
jsx = jsx.replace("route === 'audit') {", "route === 'audit' && isFinance(user)) {", 1)
if "Only the Finance Reviewer can view this" not in api:
    api = api.replace("    events = []\n",
                      "    if SIGNED_IN[token] != 'Finance Reviewer':\n"
                      "        return JSONResponse({'detail': 'Only the Finance Reviewer can view this'}, status_code=403)\n"
                      "    events = []\n", 1)

with open("web/src/App.jsx", "w", encoding="utf-8") as f:
    f.write(jsx)
with open("api.py", "w", encoding="utf-8") as f:
    f.write(api)
print("Audit log is ready for the Finance Reviewer only.")