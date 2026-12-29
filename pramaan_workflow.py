import os
import re
import sys
import json
import shutil
import base64
import xmlrpc.client
from datetime import datetime
from typing import TypedDict, Optional

import boto3
from dotenv import load_dotenv
from langgraph.graph import StateGraph, END

load_dotenv()
os.environ["OTEL_SDK_DISABLED"] = "true"          # no CrewAI usage telemetry
os.environ["CREWAI_TRACING_ENABLED"] = "false"    # no "View trace?" prompt
os.environ["AWS_REGION_NAME"] = os.getenv("AWS_REGION", "us-east-1")

# Settings 
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
RESULTS_DIR = os.path.join(BASE_DIR, "results")
URL = os.getenv("ODOO_URL")
DB = os.getenv("ODOO_DB")
USER = os.getenv("ODOO_USER")
KEY = os.getenv("ODOO_API_KEY")
MODEL_ID = os.getenv("BEDROCK_MODEL_ID")
REGION = os.getenv("AWS_REGION")
TOL = 0.01

SEVERITY = {
    "PO": "high", "LINE": "high", "QUANTITY": "high", "PRICE": "high",
    "SUBTOTAL": "medium", "TAX": "medium", "TOTAL": "high",
    "CURRENCY": "high", "INVOICE MATH": "high",
}

# The pipeline the web page shows, mapped to the use case steps
PIPELINE = [
    ("intake", "Invoice received from the monitored folder", "1-2"),
    ("extract", "Details extracted with OCR/AI", "3"),
    ("vendor", "Supplier validated against the vendor master", "4"),
    ("duplicate", "Duplicate invoice check", "5"),
    ("po_match", "Purchase order matched", "5"),
    ("compare", "Discrepancy check", "6"),
    ("review", "AI review", "6"),
    ("bill", "Draft vendor bill created", "7"),
    ("notify", "Finance notified", "8"),
]

#  Connections 
bedrock = boto3.client("bedrock-runtime", region_name=REGION)
common = xmlrpc.client.ServerProxy(f"{URL}/xmlrpc/2/common")
uid = common.authenticate(DB, USER, KEY, {})
models = xmlrpc.client.ServerProxy(f"{URL}/xmlrpc/2/object")


def odoo(model, method, args, kwargs=None):
    return models.execute_kw(DB, uid, KEY, model, method, args, kwargs or {})


PROMPT = """You are an invoice reader. Extract these fields from the attached invoice
and reply with ONLY a JSON object, with no extra text and no code fences:

{
  "supplier_name": "",
  "supplier_gstin": "",
  "invoice_number": "",
  "invoice_date": "YYYY-MM-DD",
  "po_reference": "",
  "currency": "",
  "subtotal": 0,
  "gst_amount": 0,
  "total_amount": 0,
  "line_items": [
    {"description": "", "quantity": 0, "unit_price": 0, "amount": 0}
  ],
  "confidence": {
    "supplier_name": 0.0, "supplier_gstin": 0.0, "invoice_number": 0.0,
    "invoice_date": 0.0, "po_reference": 0.0, "currency": 0.0,
    "subtotal": 0.0, "gst_amount": 0.0, "total_amount": 0.0, "line_items": 0.0
  }
}

Use null for any field that is not on the invoice. Numbers must be plain numbers.
In "confidence", give your own estimate from 0 to 1 of how clearly each value could be read."""


#  State 
class InvoiceState(TypedDict, total=False):
    pdf_path: str
    run_id: str
    started_at: str
    steps: list
    invoice: dict
    vendor_id: Optional[int]
    vendor_name: Optional[str]
    vendor_vat: Optional[str]
    duplicate_bill_id: Optional[int]
    po: Optional[dict]
    po_lines: list
    comparison: list
    findings: list
    summary: dict
    discrepancies: list
    review_note: str
    bill_id: Optional[int]
    finance_user: Optional[dict]
    status: str
    message: str


# Helpers 
def now_iso():
    return datetime.now().isoformat(timespec="seconds")


def new_step(key, status, detail=""):
    return {"key": key, "status": status, "detail": detail, "time": now_iso()}


def parse_json_text(text):
    text = text.strip().replace("```json", "").replace("```", "").strip()
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end != -1:
        text = text[start:end + 1]
    return json.loads(text)


def make_row(field, invoice_value, po_value, confidence):
    if invoice_value is None or po_value is None:
        result = "missing"
    elif isinstance(invoice_value, (int, float)) and isinstance(po_value, (int, float)):
        result = "matched" if abs(invoice_value - po_value) <= TOL else "mismatched"
    else:
        same = str(invoice_value).strip().lower() == str(po_value).strip().lower()
        result = "matched" if same else "mismatched"
    return {"field": field, "invoice_value": invoice_value, "po_value": po_value,
            "result": result, "confidence": confidence}


def differs(a, b):
    return a is not None and b is not None and abs(a - b) > TOL


# Nodes 
def extract_node(state: InvoiceState):
    print("[1] Extracting invoice data with Bedrock ...")
    pdf = state["pdf_path"]
    steps = state.get("steps", []) + [
        new_step("intake", "passed",
                 f"{os.path.basename(pdf)} ({os.path.getsize(pdf)} bytes)")
    ]
    with open(pdf, "rb") as f:
        pdf_bytes = f.read()
    response = bedrock.converse(
        modelId=MODEL_ID,
        messages=[{
            "role": "user",
            "content": [
                {"document": {"format": "pdf", "name": "invoice-document",
                              "source": {"bytes": pdf_bytes}}},
                {"text": PROMPT},
            ],
        }],
        inferenceConfig={"maxTokens": 1500, "temperature": 0},
    )
    invoice = parse_json_text(response["output"]["message"]["content"][0]["text"])
    print("    Invoice", invoice.get("invoice_number"), "from", invoice.get("supplier_name"))
    steps.append(new_step(
        "extract", "passed",
        f"Invoice {invoice.get('invoice_number')} from {invoice.get('supplier_name')}"))
    return {"invoice": invoice, "steps": steps}


def validate_vendor_node(state: InvoiceState):
    print("[2] Validating vendor in Odoo ...")
    steps = state.get("steps", [])
    gstin = state["invoice"].get("supplier_gstin")
    vendors = []
    if gstin:
        vendors = odoo("res.partner", "search_read",
                       [[["vat", "=", gstin]]], {"fields": ["name", "vat"]})
    if not vendors:
        print("    Vendor NOT found for GSTIN", gstin)
        steps.append(new_step("vendor", "failed", f"No vendor with GSTIN {gstin}"))
        return {"vendor_id": None, "status": "unknown_vendor", "steps": steps}
    print("    Vendor found:", vendors[0]["name"])
    steps.append(new_step("vendor", "passed", f"Matched {vendors[0]['name']}"))
    return {"vendor_id": vendors[0]["id"], "vendor_name": vendors[0]["name"],
            "vendor_vat": vendors[0].get("vat"), "steps": steps}


def check_duplicate_node(state: InvoiceState):
    print("[3] Checking for duplicate invoice ...")
    steps = state.get("steps", [])
    number = state["invoice"].get("invoice_number")
    dups = []
    if number:
        dups = odoo("account.move", "search",
                    [[["move_type", "=", "in_invoice"],
                      ["partner_id", "=", state["vendor_id"]],
                      ["ref", "=", number]]])
    if dups:
        print("    DUPLICATE: bill already exists, id", dups[0])
        steps.append(new_step("duplicate", "failed",
                              f"Bill already exists in Odoo (id {dups[0]})"))
        return {"duplicate_bill_id": dups[0], "status": "duplicate", "steps": steps}
    print("    Not a duplicate")
    steps.append(new_step("duplicate", "passed", "No existing bill with this number"))
    return {"duplicate_bill_id": None, "steps": steps}


def match_po_node(state: InvoiceState):
    print("[4] Matching purchase order ...")
    steps = state.get("steps", [])
    ref = state["invoice"].get("po_reference")
    pos = odoo("purchase.order", "search_read",
               [[["name", "=", ref], ["partner_id", "=", state["vendor_id"]]]],
               {"fields": ["name", "amount_untaxed", "amount_tax",
                           "amount_total", "currency_id"]}) if ref else []
    if not pos:
        print("    PO not found:", ref)
        steps.append(new_step("po_match", "failed", f"PO {ref} not found for this vendor"))
        return {"po": None, "po_lines": [], "steps": steps}
    po = pos[0]

    # Odoo versions name the line tax field differently, so find the right one
    line_fields = odoo("purchase.order.line", "fields_get", [], {"attributes": ["string"]})
    tax_field = "tax_ids" if "tax_ids" in line_fields else "taxes_id"

    lines = odoo("purchase.order.line", "search_read",
                 [[["order_id", "=", po["id"]]]],
                 {"fields": ["name", "product_id", "product_qty",
                             "price_unit", tax_field]})
    for ln in lines:
        ln["tax_list"] = ln.get(tax_field, [])
    print("    PO found:", po["name"], "| currency:", po["currency_id"][1])
    steps.append(new_step("po_match", "passed",
                          f"{po['name']} ({po['currency_id'][1]})"))
    return {"po": po, "po_lines": lines, "steps": steps}


def compare_node(state: InvoiceState):
    print("[5] Comparing invoice with PO ...")
    inv, po, po_lines = state["invoice"], state["po"], state["po_lines"]
    conf = inv.get("confidence") or {}
    issues, findings, rows = [], [], []

    def flag(code, field, inv_value, po_value, message):
        issues.append(message)
        findings.append({
            "code": code, "field": field,
            "invoice_value": inv_value, "po_value": po_value,
            "message": message, "severity": SEVERITY.get(code, "medium"),
            "why": message, "action": "Review with the vendor before approving",
        })

    po_currency = po["currency_id"][1] if po else None

    # Field-by-field comparison table
    rows.append(make_row("po_reference", inv.get("po_reference"),
                         po["name"] if po else None, conf.get("po_reference")))
    rows.append(make_row("supplier_gstin", inv.get("supplier_gstin"),
                         state.get("vendor_vat"), conf.get("supplier_gstin")))
    rows.append(make_row("currency", inv.get("currency"), po_currency, conf.get("currency")))
    rows.append(make_row("subtotal", inv.get("subtotal"),
                         po["amount_untaxed"] if po else None, conf.get("subtotal")))
    rows.append(make_row("gst_amount", inv.get("gst_amount"),
                         po["amount_tax"] if po else None, conf.get("gst_amount")))
    rows.append(make_row("total_amount", inv.get("total_amount"),
                         po["amount_total"] if po else None, conf.get("total_amount")))

    if po is None:
        flag("PO", "po_reference", inv.get("po_reference"), None,
             f"PO: {inv.get('po_reference')} not found for this vendor")
    else:
        for item in inv.get("line_items") or []:
            desc = item.get("description") or "item"
            match = next((l for l in po_lines if desc.lower() in l["name"].lower()), None)
            rows.append(make_row(f"{desc} - quantity", item.get("quantity"),
                                 match["product_qty"] if match else None,
                                 conf.get("line_items")))
            rows.append(make_row(f"{desc} - unit_price", item.get("unit_price"),
                                 match["price_unit"] if match else None,
                                 conf.get("line_items")))
            if not match:
                flag("LINE", f"{desc} - line", desc, None,
                     f"LINE: '{desc}' is not on the PO")
                continue
            if differs(item.get("quantity"), match["product_qty"]):
                flag("QUANTITY", f"{desc} - quantity", item["quantity"], match["product_qty"],
                     f"QUANTITY: {desc} invoice {item['quantity']} vs PO {match['product_qty']}")
            if differs(item.get("unit_price"), match["price_unit"]):
                flag("PRICE", f"{desc} - unit_price", item["unit_price"], match["price_unit"],
                     f"PRICE: {desc} invoice {item['unit_price']} vs PO {match['price_unit']}")
        if differs(inv.get("subtotal"), po["amount_untaxed"]):
            flag("SUBTOTAL", "subtotal", inv["subtotal"], po["amount_untaxed"],
                 f"SUBTOTAL: invoice {inv['subtotal']} vs PO {po['amount_untaxed']}")
        if differs(inv.get("gst_amount"), po["amount_tax"]):
            flag("TAX", "gst_amount", inv["gst_amount"], po["amount_tax"],
                 f"TAX: invoice {inv['gst_amount']} vs PO {po['amount_tax']}")
        if differs(inv.get("total_amount"), po["amount_total"]):
            flag("TOTAL", "total_amount", inv["total_amount"], po["amount_total"],
                 f"TOTAL: invoice {inv['total_amount']} vs PO {po['amount_total']}")
        if inv.get("currency") and inv["currency"] != po_currency:
            flag("CURRENCY", "currency", inv["currency"], po_currency,
                 f"CURRENCY: invoice {inv['currency']} vs PO {po_currency}")

    sub, gst, tot = inv.get("subtotal"), inv.get("gst_amount"), inv.get("total_amount")
    if None not in (sub, gst, tot) and abs(sub + gst - tot) > TOL:
        flag("INVOICE MATH", "invoice_math", None, None,
             "INVOICE MATH: subtotal + GST does not equal the invoice total")

    summary = {
        "matched": sum(1 for r in rows if r["result"] == "matched"),
        "mismatched": sum(1 for r in rows if r["result"] == "mismatched"),
        "missing": sum(1 for r in rows if r["result"] == "missing"),
        "total": len(rows),
    }
    print("    Discrepancies:", len(issues))
    steps = state.get("steps", []) + [new_step(
        "compare", "warning" if issues else "passed",
        f"{len(issues)} discrepancies" if issues else "Invoice matches the PO")]
    return {"discrepancies": issues, "findings": findings,
            "comparison": rows, "summary": summary, "steps": steps}


def review_node(state: InvoiceState):
    findings = state.get("findings", [])
    steps = state.get("steps", [])
    if not findings:
        print("[6] No discrepancies, skipping the CrewAI review")
        steps.append(new_step("review", "skipped", "No discrepancies, review not needed"))
        return {"review_note": "", "steps": steps}

    print("[6] Asking the CrewAI reviewer to write a review note ...")
    summary_text = ""
    try:
        from crewai import Agent, Task, Crew, LLM

        llm = LLM(model="bedrock/" + MODEL_ID, temperature=0, max_tokens=1200)
        inv = state["invoice"]
        payload = [{"field": f["field"], "message": f["message"],
                    "default_severity": f["severity"]} for f in findings]

        reviewer = Agent(
            role="Accounts Payable Reviewer",
            goal="Explain invoice discrepancies to the Finance team in plain English",
            backstory="You are a careful accounts payable analyst who writes short, clear notes.",
            llm=llm,
            verbose=False,
        )
        task = Task(
            description=(
                f"Vendor: {inv.get('supplier_name')}. Invoice: {inv.get('invoice_number')}. "
                f"Purchase order: {inv.get('po_reference')}.\n"
                "The vendor invoice does not match the purchase order. "
                "Findings from the automated checks (JSON):\n"
                + json.dumps(payload)
                + "\n\nReply with ONLY a JSON object, no code fences, in this shape:\n"
                '{"summary": "at most 4 plain-text sentences", '
                '"items": [{"field": "copied exactly from the finding", '
                '"severity": "high or medium or low", '
                '"why": "one short sentence", '
                '"action": "one short suggested action"}]}\n'
                "Include one item per finding. Use plain text only, no markdown. "
                "Do not invent any numbers."
            ),
            expected_output="A JSON object with a summary and one item per finding.",
            agent=reviewer,
        )
        result = Crew(agents=[reviewer], tasks=[task], verbose=False).kickoff()
        data = parse_json_text(result.raw)

        summary_text = " ".join(str(data.get("summary", "")).replace("*", "").replace("#", "").split())
        by_field = {i.get("field"): i for i in data.get("items", []) if isinstance(i, dict)}
        for f in findings:
            ai = by_field.get(f["field"])
            if not ai:
                continue
            if ai.get("severity") in ("high", "medium", "low"):
                f["severity"] = ai["severity"]
            if ai.get("why"):
                f["why"] = " ".join(str(ai["why"]).split())
            if ai.get("action"):
                f["action"] = " ".join(str(ai["action"]).split())
        print("    Review note written")
        steps.append(new_step("review", "passed", f"{len(findings)} findings reviewed"))
    except Exception as e:
        print("    CrewAI review skipped:", e)
        steps.append(new_step("review", "warning", f"Skipped: {str(e)[:150]}"))
    return {"review_note": summary_text, "findings": findings, "steps": steps}


def create_bill_node(state: InvoiceState):
    print("[7] Creating draft vendor bill ...")
    inv, po, po_lines = state["invoice"], state["po"], state["po_lines"]
    bill_lines = []
    for item in inv.get("line_items") or []:
        desc = (item.get("description") or "").lower()
        match = next((l for l in po_lines if desc and desc in l["name"].lower()), None)
        vals = {"name": item.get("description") or "Invoice line",
                "quantity": item.get("quantity") or 0,
                "price_unit": item.get("unit_price") or 0}
        if match:
            vals["product_id"] = match["product_id"][0]
            vals["purchase_line_id"] = match["id"]
            vals["tax_ids"] = [(6, 0, match.get("tax_list", []))]
        bill_lines.append((0, 0, vals))

    bill = {
        "move_type": "in_invoice",
        "partner_id": state["vendor_id"],
        "ref": inv.get("invoice_number"),
        "invoice_date": inv.get("invoice_date"),
        "invoice_line_ids": bill_lines,
    }
    if po:
        bill["invoice_origin"] = po["name"]
        bill["currency_id"] = po["currency_id"][0]
    bill_id = odoo("account.move", "create", [bill])

    with open(state["pdf_path"], "rb") as f:
        pdf_b64 = base64.b64encode(f.read()).decode()
    odoo("ir.attachment", "create", [{
        "name": os.path.basename(state["pdf_path"]),
        "datas": pdf_b64,
        "res_model": "account.move",
        "res_id": bill_id,
        "mimetype": "application/pdf",
    }])

    issues = state["discrepancies"]
    if issues:
        body = ("Automation: discrepancies found. Please review. "
                + " | ".join(issues))
        if state.get("review_note"):
            body += " || AI review: " + state["review_note"]
    else:
        body = "Automation: invoice matches the purchase order."
    odoo("account.move", "message_post", [[bill_id]],
         {"body": body, "message_type": "comment",
          "subtype_xmlid": "mail.mt_note"})
    print("    Draft bill created, id:", bill_id)
    steps = state.get("steps", []) + [
        new_step("bill", "passed", f"Draft bill id {bill_id} with the PDF attached")]
    return {"bill_id": bill_id, "status": "review" if issues else "clean", "steps": steps}


def find_finance_user():
    """Return (id, name) of the Finance reviewer, or the admin as a fallback."""
    login = os.getenv("FINANCE_USER_LOGIN")
    if login:
        users = odoo("res.users", "search_read",
                     [[["login", "=", login]]], {"fields": ["id", "name"]})
        if users:
            return users[0]["id"], users[0]["name"]
        print("    Finance user", login, "not found, using the admin user")
    return uid, f"{USER} (fallback)"


def notify_node(state: InvoiceState):
    print("[8] Notifying ...")
    status = state["status"]
    steps = state.get("steps", [])

    if status == "unknown_vendor":
        msg = ("REJECTED: no vendor in Odoo with GSTIN "
               + str(state["invoice"].get("supplier_gstin")))
        print("    " + msg)
        steps.append(new_step("notify", "skipped", "Rejected invoice, no task created"))
        return {"message": msg, "steps": steps}

    if status == "duplicate":
        target = state["duplicate_bill_id"]
        summary = "Duplicate invoice received"
        note = (f"Invoice {state['invoice'].get('invoice_number')} was received again. "
                "No new bill was created.")
        msg = f"DUPLICATE: Finance notified on existing bill id {target}"
    else:
        target = state["bill_id"]
        if status == "review":
            summary = "Verify vendor bill: discrepancies found"
            note = " | ".join(state["discrepancies"])
            if state.get("review_note"):
                note += " || AI review: " + state["review_note"]
        else:
            summary = "Verify vendor bill: ready for approval"
            note = "Invoice matches the purchase order."
        msg = f"Finance notified on draft bill id {target} (status: {status})"

    finance_id, finance_name = find_finance_user()
    try:
        odoo("account.move", "activity_schedule", [[target]], {
            "act_type_xmlid": "mail.mail_activity_data_todo",
            "summary": summary,
            "note": note,
            "user_id": finance_id,
        })
        assigned_id, assigned_name = finance_id, finance_name
    except Exception as e:
        print("    Could not assign to the Finance user, using the admin user:", str(e)[:120])
        odoo("account.move", "activity_schedule", [[target]], {
            "act_type_xmlid": "mail.mail_activity_data_todo",
            "summary": summary,
            "note": note,
            "user_id": uid,
        })
        assigned_id, assigned_name = uid, f"{USER} (fallback)"
    msg += f" | assigned to {assigned_name} (user id {assigned_id})"
    print("    " + msg)
    steps.append(new_step("notify", "passed", f"Task for {assigned_name}: {summary}"))
    return {"message": msg,
            "finance_user": {"id": assigned_id, "name": assigned_name},
            "steps": steps}


# Routing
def after_vendor(state: InvoiceState):
    return "check_duplicate" if state.get("vendor_id") else "notify"


def after_duplicate(state: InvoiceState):
    return "notify" if state.get("duplicate_bill_id") else "match_po"


#  Build the graph
graph = StateGraph(InvoiceState)
graph.add_node("extract", extract_node)
graph.add_node("validate_vendor", validate_vendor_node)
graph.add_node("check_duplicate", check_duplicate_node)
graph.add_node("match_po", match_po_node)
graph.add_node("compare", compare_node)
graph.add_node("review", review_node)
graph.add_node("create_bill", create_bill_node)
graph.add_node("notify", notify_node)

graph.set_entry_point("extract")
graph.add_edge("extract", "validate_vendor")
graph.add_conditional_edges("validate_vendor", after_vendor)
graph.add_conditional_edges("check_duplicate", after_duplicate)
graph.add_edge("match_po", "compare")
graph.add_edge("compare", "review")
graph.add_edge("review", "create_bill")
graph.add_edge("create_bill", "notify")
graph.add_edge("notify", END)

app = graph.compile()

# One run at a time 
import time
import msvcrt


class OneAtATime:
    def __init__(self, graph_app):
        self.graph_app = graph_app

    def invoke(self, *args, **kwargs):
        with open(os.path.join(BASE_DIR, "workflow.lock"), "a+") as lock:
            while True:
                try:
                    lock.seek(0)
                    msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    time.sleep(1)
            try:
                return self.graph_app.invoke(*args, **kwargs)
            finally:
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)


app = OneAtATime(app)

# Result record for the web page 
def build_record(final, pdf, run_id, started_at, error=None):
    steps_by_key = {s["key"]: s for s in final.get("steps", [])}
    pipeline = []
    for key, label, use_case_step in PIPELINE:
        s = steps_by_key.get(key)
        pipeline.append({
            "key": key, "label": label, "use_case_step": use_case_step,
            "status": s["status"] if s else "skipped",
            "detail": s["detail"] if s else "",
            "time": s["time"] if s else None,
        })

    po = final.get("po")
    created_bill = final.get("bill_id")
    duplicate_of = final.get("duplicate_bill_id")
    target = created_bill or duplicate_of

    return {
        "run_id": run_id,
        "pdf": pdf,
        "pdf_name": os.path.basename(pdf),
        "pdf_file": run_id + ".pdf",
        "started_at": started_at,
        "finished_at": now_iso(),
        "status": "error" if error else final.get("status"),
        "message": error if error else final.get("message"),
        "error": error,
        "invoice": final.get("invoice"),
        "vendor": ({"id": final.get("vendor_id"), "name": final.get("vendor_name"),
                    "vat": final.get("vendor_vat")} if final.get("vendor_id") else None),
        "po": ({"name": po["name"], "amount_untaxed": po["amount_untaxed"],
                "amount_tax": po["amount_tax"], "amount_total": po["amount_total"],
                "currency": po["currency_id"][1]} if po else None),
        "comparison": final.get("comparison", []),
        "summary": final.get("summary", {}),
        "findings": final.get("findings", []),
        "discrepancies": final.get("discrepancies", []),
        "review_note": final.get("review_note", ""),
        "bill_id": created_bill,
        "duplicate_bill_id": duplicate_of,
        "bill_url": f"{URL}/odoo/vendor-bills/{target}" if target else None,
        "finance_user": final.get("finance_user"),
        "pipeline": pipeline,
    }


# Run 
if __name__ == "__main__":
    pdf = sys.argv[1] if len(sys.argv) > 1 else "invoices/invoice_001.pdf"
    started_at = now_iso()
    stem = re.sub(r"[^A-Za-z0-9_-]", "_", os.path.splitext(os.path.basename(pdf))[0])
    run_id = datetime.now().strftime("%Y%m%d-%H%M%S") + "_" + stem
    print("Processing", pdf, "\n")

    error = None
    try:
        final = app.invoke({"pdf_path": pdf, "run_id": run_id,
                            "started_at": started_at, "steps": []})
    except Exception as e:
        final, error = {}, str(e)[:500]
        print("\nWORKFLOW ERROR:", error)

    record = build_record(final, pdf, run_id, started_at, error)

    os.makedirs(RESULTS_DIR, exist_ok=True)
    try:
        shutil.copy2(pdf, os.path.join(RESULTS_DIR, run_id + ".pdf"))
    except OSError:
        pass
    with open(os.path.join(RESULTS_DIR, run_id + ".json"), "w") as f:
        json.dump(record, f, indent=2)

    if error:
        sys.exit(1)

    out = os.path.splitext(pdf)[0] + "_workflow_result.json"
    with open(out, "w") as f:
        json.dump(record, f, indent=2)
    print("\nDONE. Status:", record["status"])
    print("Result saved to", out)
    print("Full record saved to", os.path.join("results", run_id + ".json"))



