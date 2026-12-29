import os
from dotenv import load_dotenv

load_dotenv()
os.environ["OTEL_SDK_DISABLED"] = "true"   # switch off CrewAI usage telemetry
os.environ["AWS_REGION_NAME"] = os.getenv("AWS_REGION", "us-east-1")

from crewai import Agent, Task, Crew, LLM

llm = LLM(
    model="bedrock/" + os.getenv("BEDROCK_MODEL_ID"),
    temperature=0,
    max_tokens=600,
)

discrepancies = (
    "TAX: invoice 900.0 vs PO 0.0 | "
    "TOTAL: invoice 5900.0 vs PO 5000.0 | "
    "CURRENCY: invoice INR vs PO USD"
)

reviewer = Agent(
    role="Accounts Payable Reviewer",
    goal="Explain invoice discrepancies to the Finance team in plain English",
    backstory="You are a careful accounts payable analyst who writes short, clear notes.",
    llm=llm,
    verbose=False,
)

task = Task(
    description=(
        "A vendor invoice does not match its purchase order. Discrepancies found:\n"
        f"{discrepancies}\n\n"
        "Write a review note of at most 4 sentences. Explain what is different, "
        "say how serious it is, and recommend one action. Do not invent any numbers."
    ),
    expected_output="A short plain-English review note of at most 4 sentences.",
    agent=reviewer,
)

crew = Crew(agents=[reviewer], tasks=[task], verbose=False)
result = crew.kickoff()
print("\nREVIEW NOTE:\n", result.raw)