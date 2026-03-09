"""
embeddings.py — Azure OpenAI embeddings via the openai SDK.

"""
from openai import AzureOpenAI
from dotenv import load_dotenv
import os

load_dotenv()

_client = AzureOpenAI(
    api_key        = os.getenv("AZURE_OPENAI_API_KEY"),
    azure_endpoint = os.getenv("AZURE_OPENAI_ENDPOINT"),
    api_version    = os.getenv("AZURE_OPENAI_API_VERSION"),
)

_DEPLOYMENT = os.getenv("AZURE_OPENAI_EMBEDDING_DEPLOYMENT")


def embed_query(text: str) -> list[float]:
    """Embed a single string and return a float vector."""
    response = _client.embeddings.create(input=text, model=_DEPLOYMENT)
    return response.data[0].embedding


def embed_documents(texts: list[str]) -> list[list[float]]:
    """Embed multiple strings."""
    response = _client.embeddings.create(input=texts, model=_DEPLOYMENT)
    return [item.embedding for item in response.data]
