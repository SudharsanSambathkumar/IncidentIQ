"""
mcp_server.py — osTicket MCP server.
Exposes the same two tool names the LLM calls so the system prompt stays valid.
Uses MongoDB-backed user cache via db.py.

Run:  python mcp_server.py
      → serves on http://127.0.0.1:8000/mcp  (streamable-http)
"""
from mcp.server.fastmcp import FastMCP
from dotenv import load_dotenv
import os
import requests

from db import user_cache

load_dotenv()

OSTICKET_URL     = os.getenv("OSTICKET_URL")
OSTICKET_API_KEY = os.getenv("OSTICKET_API_KEY")

mcp = FastMCP("servicenow tools")


def _headers() -> dict:
    return {
        "X-API-Key":    OSTICKET_API_KEY,
        "Content-Type": "application/json",
        "Accept":       "application/json",
    }


@mcp.tool("create_servicenow_ticket")
def create_ticket(short_description: str, description: str, email: str) -> str:
    """
    Creates an osTicket incident ticket.
    Returns the ticket number.

    Args:
        short_description: One-line summary of the issue
        description: Full description of the issue
        email: The user's email
    """
    print("[TRACK] : create ticket called")

    user_id = user_cache.get(f"user:{email}")

    payload = {
        "name":    email,
        "email":   email,
        "subject": short_description,
        "message": description,
        "ip":      "127.0.0.1",
        "topicId": int(os.getenv("OSTICKET_TOPIC_ID")),
    }
    if user_id:
        payload["userId"] = user_id

    response = requests.post(f"{OSTICKET_URL}/api/tickets.json", headers=_headers(), json=payload)

    if response.status_code in (200, 201):
        return f"Ticket created with Ticket Number {response.text.strip()}. Anything else I can help you?"
    print(f"osTicket API error {response.status_code}: {response.text}")
    return "There is some issue with connection now, Try after some time"


@mcp.tool("fetch_all_tickets", description="Fetch all incident tickets for the user")
def fetch_all_tickets(email: str) -> list:
    """
    Fetch all osTicket incident tickets for the user.
    Returns all ticket numbers with short details.

    Args:
        email: The user's email
    """
    print("[TRACK] : fetch all tickets called")

    user_id  = user_cache.get(f"user:{email}")
    params   = {"email": email}
    if user_id:
        params["userId"] = user_id

    response = requests.get(f"{OSTICKET_URL}/api/tickets.json", headers=_headers(), params=params)

    if response.status_code == 200:
        data    = response.json()
        tickets = data if isinstance(data, list) else data.get("data", [])
        result  = [
            f"{t.get('number', t.get('id', '?'))} | {t.get('subject', '')} | State: {t.get('status', 'unknown')}"
            for t in tickets
        ]
        return result or ["No tickets found for this user."]
    print(f"Error fetching tickets: {response.status_code} - {response.text}")
    return ["Unable to retrieve tickets at this time."]


if __name__ == "__main__":
    mcp.run(transport="streamable-http")
