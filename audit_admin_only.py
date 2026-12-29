CHANGES = {
    "web/src/App.jsx": [
        ("{items.filter(([key]) => finance || key !== 'finance')",
         "{items.filter(([key]) => key !== 'audit' || !finance).filter(([key]) => finance || key !== 'finance')"),
        ("route === 'audit') {", "route === 'audit' && !isFinance(user)) {"),
    ],
    "api.py": [
        ('if token not in SIGNED_IN:\n        return JSONResponse({"detail": "Please sign in again"}, status_code=401)',
         'if token not in SIGNED_IN:\n        return JSONResponse({"detail": "Please sign in again"}, status_code=401)\n'
         '    if SIGNED_IN[token] != "Admin":\n        return JSONResponse({"detail": "Only Admin can see the audit log"}, status_code=403)'),
    ],
}

files = {}
for path, changes in CHANGES.items():
    with open(path, encoding="utf-8-sig") as f:
        code = f.read()
    for old, new in changes:
        if old not in code or new in code:
            raise SystemExit(f"Nothing changed. Check {path}: {old[:60]}")
        code = code.replace(old, new, 1)
    files[path] = code

for path, code in files.items():
    with open(path, "w", encoding="utf-8") as f:
        f.write(code)
print("Audit log is now Admin only")