import os
from dotenv import load_dotenv
from langchain_aws import ChatBedrockConverse

load_dotenv()

llm = ChatBedrockConverse(
    model=os.getenv("BEDROCK_MODEL_ID"),
    region_name=os.getenv("AWS_REGION"),
    max_tokens=200,
)

response = llm.invoke("Say hello in one short sentence.")
print("Model replied:", response.content)