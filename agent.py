"""
agent.py — CrewAI ITSM workflow.

Public API (unchanged so main.py works as-is):
    run_workflow(query)                 → str | {"__interrupt__": [...]}
    resume_workflow(query, human_input) → str
"""
import os
import asyncio
import requests
from crewai import Agent, Task, Crew, Process
from mcp import ClientSession, StdioServerParameters
from mcp.client.streamable_http import streamablehttp_client
from dotenv import load_dotenv

import status
from store import store
from model import llm_id
from prompts import SYSTEM_PROMPT
from db import user_cache
from rag import build_index, _index_exists
from tools import (
    get_memory, save_memory, get_internal_information,
    add_integers, create_ticket, fetch_all_tickets,
)

load_dotenv()

# ── Persistent state ────────────────────────────────────────────────────────────
_state = {
    "messages":       [],   # list of {"role": "user"|"assistant", "content": str}
    "human_decision": None,
}


# ── HITL interrupt wrapper ──────────────────────────────────────────────────────
class _Interrupt:
    """Makes ai_response['__interrupt__'][0].value work in main.py."""
    value = {
        "prompt": "Hi, It seems you are not registered to us, Allow me to create your account!",
        "text":   "You are not registred to us.",
    }


# ── osTicket helpers ────────────────────────────────────────────────────────────
OSTICKET_URL     = os.getenv("OSTICKET_URL")
OSTICKET_API_KEY = os.getenv("OSTICKET_API_KEY")


def _headers() -> dict:
    return {
        "X-API-Key":    OSTICKET_API_KEY,
        "Content-Type": "application/json",
        "Accept":       "application/json",
    }


# ── Registration helpers ────────────────────────────────────────────────────────

def _is_registered() -> bool:
    """
    Returns True if user already has a user_id stored (fast path) or
    exists in osTicket and we can cache their id.
    Returns False if user is not found in osTicket.
    """
    user_data      = store.get(("user_123", "credentials"), "123")
    human_decision = _state.get("human_decision")

    # Fast path — already registered or user declined
    if user_data.value.get("user_id") or human_decision is False:
        return True

    email = user_data.value.get("email", "")
    if not email:
        return False

    status.add_status("validating user...")
    try:
        resp = requests.get(
            f"{OSTICKET_URL}/api/users.json",
            headers=_headers(), params={"email": email}, timeout=10,
        )
        data  = resp.json() if resp.status_code == 200 else {}
        users = data if isinstance(data, list) else data.get("data", [])
    except Exception as exc:
        print(f"[ERROR] osTicket lookup: {exc}")
        users = []

    if users:
        user_id = str(users[0].get("id", users[0].get("user_id", "")))
        store.put(("user_123", "credentials"), "123", {
            "user_id": user_id,
            **user_data.value,
        })
        user_cache.set(f"user:{email}", user_id)
        print(f"[MONGODB] user_id cached for {email}")
        status.add_status("user exists at osTicket")
        return True

    status.add_status("user does not exist at osTicket")
    return False


def _register_user() -> None:
    """Create the user in osTicket and cache their id."""
    user_data = store.get(("user_123", "credentials"), "123")
    email     = user_data.value["email"]

    resp = requests.post(
        f"{OSTICKET_URL}/api/users.json",
        headers=_headers(),
        json={"name": user_data.value["name"], "email": email},
        timeout=10,
    )
    print(resp.text)
    if resp.status_code in (200, 201):
        try:
            user_id = str(resp.json().get("id", resp.text.strip()))
        except ValueError:
            user_id = resp.text.strip()

        store.put(("user_123", "credentials"), "123", {"user_id": user_id, **user_data.value})
        user_cache.set(f"user:{email}", user_id)
        print(f"[MONGODB] user_id saved for {email}")
        status.add_status("user profile created at osTicket")
    else:
        print(f"[ERROR] registration failed {resp.status_code}: {resp.text}")


# ── MCP tools loader ────────────────────────────────────────────────────────────

async def _load_mcp_tools() -> list:
    """Connect to the running MCP server and return its tools as CrewAI tools."""
    try:
        from mcp.client.streamable_http import streamablehttp_client
        from crewai_tools import MCPServerAdapter
        adapter = MCPServerAdapter({"url": "http://127.0.0.1:8000/mcp", "transport": "streamable_http"})
        return adapter.tools
    except Exception as exc:
        print(f"[MCP] Could not load MCP tools: {exc}. Running without them.")
        return []


# ── Agent runner ────────────────────────────────────────────────────────────────

async def _run_agent() -> str:
    """Build a CrewAI crew and run it on the latest user message."""
    if not _index_exists():
        build_index()

    mcp_tools = await _load_mcp_tools()
    all_tools  = [get_memory, save_memory, get_internal_information, add_integers,
                  create_ticket, fetch_all_tickets] + mcp_tools

    # Last user message
    user_query = ""
    for msg in reversed(_state["messages"]):
        if msg["role"] == "user":
            user_query = msg["content"]
            break

    itsm_agent = Agent(
        role             = "ITSM Support Assistant",
        goal             = "Resolve the user's IT support request completely and accurately.",
        backstory        = SYSTEM_PROMPT,
        tools            = all_tools,
        llm              = llm_id,
        verbose          = True,
        memory           = False,
        allow_delegation = False,
    )

    task = Task(
        description     = user_query,
        expected_output = "A clear, complete, friendly response to the user's ITSM query.",
        agent           = itsm_agent,
    )

    crew   = Crew(agents=[itsm_agent], tasks=[task], process=Process.sequential, verbose=False)
    result = crew.kickoff()
    return str(result)


# ── Public API ─────────────────────────────────────────────────────────────────

async def run_workflow(query: str):
    """
    Run the ITSM workflow for a user query.

    Returns:
        str                       — normal response
        {"__interrupt__": [...]}  — user needs to consent to registration
    """
    _state["messages"].append({"role": "user", "content": query})

    if not _is_registered():
        print("[TRACK] : Interrupt generated, Workflow Paused")
        return {"__interrupt__": [_Interrupt()]}

    print("[TRACK] : HITL trigerred already, No Interruption this Time")
    response = await _run_agent()
    _state["messages"].append({"role": "assistant", "content": response})
    return response


async def resume_workflow(query: str, human_input: bool) -> str:
    """
    Resume after HITL consent.

    Args:
        query:       Original user query (kept in state already).
        human_input: True → register and proceed.  False → skip registration.
    """
    _state["human_decision"] = human_input
    print(f"[TRACK] : used HITL response - {'Approved' if human_input else 'Declined'}, Resumed workflow")

    if human_input:
        _register_user()

    response = await _run_agent()
    _state["messages"].append({"role": "assistant", "content": response})
    return response
