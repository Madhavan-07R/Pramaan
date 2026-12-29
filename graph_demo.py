from typing import TypedDict
from langgraph.graph import StateGraph, END


# 1. STATE: the shared box of data
class DemoState(TypedDict):
    invoice_number: str
    vendor_found: bool
    is_duplicate: bool
    log: list


# 2. NODES: each step is a function that returns changes to the state
def extract(state: DemoState):
    print("Step 1: extracting invoice data")
    return {"log": state["log"] + ["extracted"]}


def check_vendor(state: DemoState):
    print("Step 2: checking vendor")
    return {"vendor_found": True, "log": state["log"] + ["vendor checked"]}


def check_duplicate(state: DemoState):
    print("Step 3: checking duplicate")
    return {"is_duplicate": False, "log": state["log"] + ["duplicate checked"]}


def create_bill(state: DemoState):
    print("Step 4: creating draft bill")
    return {"log": state["log"] + ["bill created"]}


def notify(state: DemoState):
    print("Step 5: notifying Finance")
    return {"log": state["log"] + ["finance notified"]}


# 3. CONDITIONAL EDGES: choose the next node from the state
def after_vendor(state: DemoState):
    return "check_duplicate" if state["vendor_found"] else "notify"


def after_duplicate(state: DemoState):
    return "notify" if state["is_duplicate"] else "create_bill"


# 4. BUILD THE GRAPH
graph = StateGraph(DemoState)
graph.add_node("extract", extract)
graph.add_node("check_vendor", check_vendor)
graph.add_node("check_duplicate", check_duplicate)
graph.add_node("create_bill", create_bill)
graph.add_node("notify", notify)

graph.set_entry_point("extract")
graph.add_edge("extract", "check_vendor")
graph.add_conditional_edges("check_vendor", after_vendor)
graph.add_conditional_edges("check_duplicate", after_duplicate)
graph.add_edge("create_bill", "notify")
graph.add_edge("notify", END)

app = graph.compile()

# 5. RUN IT
final = app.invoke({
    "invoice_number": "INV-2026-001",
    "vendor_found": False,
    "is_duplicate": False,
    "log": [],
})
print("\nFinal log:", final["log"])