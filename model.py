"""
model.py — Azure OpenAI chat client.
Uses the openai SDK 
"""
from openai import AzureOpenAI
from dotenv import load_dotenv
import os

load_dotenv()

# CrewAI accepts an LLM identifier string like "azure/<deployment>"
# or a callable. We expose both:
#   - `llm_id`  → string passed to CrewAI Agent(llm=...)
#   - `client`  → raw AzureOpenAI client for direct calls if needed

client = AzureOpenAI(
    api_key      = os.getenv("AZURE_OPENAI_API_KEY"),
    azure_endpoint = os.getenv("AZURE_OPENAI_ENDPOINT"),
    api_version  = os.getenv("AZURE_OPENAI_API_VERSION"),
)

# CrewAI uses LiteLLM under the hood.
# Pass  "azure/<deployment_name>"  as the llm string to Agent().
llm_id = f"azure/{os.getenv('AZURE_OPENAI_DEPLOYMENT_NAME')}"
