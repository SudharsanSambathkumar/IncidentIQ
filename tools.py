"""
tools.py — All CrewAI tools in one file.

Tools:
  get_memory              — fetch memories from store
  save_memory             — persist memories to store
  get_internal_information — query ITSM FAQ via RAG
  add_integers            — demo arithmetic tool
  create_ticket           — create osTicket incident (local tool, mirrors MCP)
  fetch_all_tickets       — list osTicket tickets   (local tool, mirrors MCP)
"""
import os
import time
import requests
from pydantic import BaseModel, Field
from crewai.tools import tool
from dotenv import load_dotenv

import status
from store import store
from rag import query_faq

load_dotenv()

# ── Pydantic schemas (was Schemas/) ──────────────────────────────────────────

class MemoryItem(BaseModel):
    key:   str = Field(description="Memory label, e.g. user_name, fav_food, age")
    value: str = Field(description="The value to remember")

class MemoryInput(BaseModel):
    memory: list[MemoryItem] = Field(description="List of memory items to save")

class AddInput(BaseModel):
    a: int = Field(description="first integer")
    b: int = Field(description="second integer")


# ── osTicket helpers ──────────────────────────────────────────────────────────

def _headers() -> dict:
    return {
        "X-API-Key":    os.getenv("OSTICKET_API_KEY"),
        "Content-Type": "application/json",
        "Accept":       "application/json",
    }


# ── Tools ─────────────────────────────────────────────────────────────────────

@tool("get_memory")
def get_memory(query: str) -> str:
    """Fetch relevant memory for the current user."""
    status.add_status("looking for relevant memory...")
    time.sleep(1)

    items = store.search(("user_123", "memories"), query=query, limit=3)
    if not items:
        status.add_status("memory not found, generating response")
        return "No Memories Found"

    result = "\n".join(item.value["text"] for item in items)
    print("memory called:", result)
    status.add_status("memory found, generating response")
    time.sleep(1)
    return result


@tool("save_memory")
def save_memory(memory_items: str) -> str:
    """
    Save important information about the user.
    Pass a comma-separated list of  key:value  pairs.
    Example:  "name:Alice, age:30, favorite_color:blue"
    """
    status.add_status("saving memory for future calls...")
    time.sleep(1)

    pairs = [p.strip() for p in memory_items.split(",") if ":" in p]
    saved = []
    for pair in pairs:
        k, _, v = pair.partition(":")
        saved.append(f"{k.strip()} : {v.strip()}")

    readable = ", ".join(saved)
    print("[Readable Memory]:", readable)

    existing = store.get(("user_123", "memories"), "123")
    prev_text = existing.value.get("text", "")
    combined  = readable + (" | " + prev_text if prev_text else "")
    store.put(("user_123", "memories"), "123", {"text": combined})

    print("memory saved:", readable)
    status.add_status("Memory Saved")
    time.sleep(1)
    return readable


@tool("get_internal_information")
def get_internal_information(query: str) -> str:
    """Retrieve internal FAQ information from RAG documents."""
    time.sleep(2)
    return query_faq(query)


@tool("addition")
def add_integers(a: int, b: int) -> int:
    """Add two integers."""
    status.add_status("add_integers called")
    status.add_status("Sum Returned")
    return a + b


@tool("create_servicenow_ticket")
def create_ticket(short_description: str, description: str) -> str:
    """
    Creates an osTicket incident ticket for the user's issue.
    Returns the ticket number.
    """
    status.add_status("creating ticket for user issue...")
    time.sleep(2)

    user_data = store.get(("user_123", "credentials"), "123")
    user_id   = user_data.value.get("user_id", "")
    email     = user_data.value.get("email", "")
    name      = user_data.value.get("name", email)

    payload = {
        "name":    name,
        "email":   email,
        "subject": short_description,
        "message": description,
        "ip":      "127.0.0.1",
        "topicId": int(os.getenv("OSTICKET_TOPIC_ID")),
    }
    if user_id:
        payload["userId"] = user_id

    response = requests.post(
        f"{os.getenv('OSTICKET_URL')}/api/tickets.json",
        headers=_headers(), json=payload,
    )

    if response.status_code in (200, 201):
        ticket_number = response.text.strip()
        status.add_status("ticket generated succesfully")
        time.sleep(2)
        return f"Ticket created with Ticket Number {ticket_number}. Anything else I can help you?"
    else:
        print(f"osTicket API error {response.status_code}: {response.text}")
        return "There is some issue with connection now, Try after some time"


@tool("fetch_all_tickets")
def fetch_all_tickets(short_description: str = "", description: str = "") -> list:
    """Fetch all osTicket incident tickets for the current user."""
    user_data = store.get(("user_123", "credentials"), "123")
    user_id   = user_data.value.get("user_id", "")
    email     = user_data.value.get("email", "")

    status.add_status("fetching tickets for the user...")
    time.sleep(2)

    params = {"email": email}
    if user_id:
        params["userId"] = user_id

    response = requests.get(
        f"{os.getenv('OSTICKET_URL')}/api/tickets.json",
        headers=_headers(), params=params,
    )

    if response.status_code == 200:
        data    = response.json()
        tickets = data if isinstance(data, list) else data.get("data", [])
        result  = [
            f"{t.get('number', t.get('id', '?'))} | {t.get('subject', '')} | State: {t.get('status', 'unknown')}"
            for t in tickets
        ]
        return result or ["No tickets found for this user."]
    else:
        print(f"Error fetching tickets: {response.status_code} - {response.text}")
        return ["Unable to retrieve tickets at this time."]
