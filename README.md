# ITSM Agent

AI-powered IT Service Management chatbot.
**Stack: CrewAI · osTicket · MongoDB · Azure OpenAI (native SDK)**


---

## File Structure

```
itsm-agent/
├── main.py          Streamlit UI
├── agent.py         CrewAI workflow (run_workflow / resume_workflow)
├── mcp_server.py    MCP tool server → osTicket REST API
├── tools.py         All CrewAI tools (memory, RAG, tickets, math)
├── rag.py           ChromaDB RAG over Modern Change Launch & Learn FAQ.pdf
├── store.py         In-memory key/value store with semantic search
├── model.py         Azure OpenAI chat client (openai SDK)
├── embeddings.py    Azure OpenAI embeddings (openai SDK)
├── db.py            MongoDB user cache
├── prompts.py       SYSTEM_PROMPT string
├── status.py        Status message queue for Streamlit spinner
├── Modern Change Launch & Learn FAQ.pdf     Source document for RAG
└── requirements.txt
```

---


## Setup

### 1. Install
```bash
pip install -r requirements.txt
```

### 2. Configure
In `.env` and fill in all values.

### 3. Start MongoDB
```bash
docker run -d -p 27017:27017 mongo:8
```

### 4. Set up osTicket
1. Install from https://osticket.com/download/
2. Enable REST API: Admin → Manage → Plugins
3. Create API key: Admin → Manage → API  (needs Tickets + Users permissions)
4. Set `OSTICKET_URL` to your installation root, e.g. `http://localhost/support`

### 5. Start MCP server
```bash
python mcp_server.py
# → http://127.0.0.1:8000/mcp
```

### 6. Run the app
```bash
streamlit run main.py
```

---

## How It Works

### Workflow (agent.py)

```
User types message
      │
run_workflow(query)
      │
_is_registered()
  ├── YES (user_id in store or osTicket found)  → _run_agent()  → response str
  └── NO                                        → {"__interrupt__": [...]}
                                                       │
                                              Streamlit shows Yes/No popup
                                                       │
                                            resume_workflow(query, True/False)
                                                       │
                                      True  → _register_user() → _run_agent()
                                      False →                    _run_agent()
```

### CrewAI Agent (_run_agent)

```python
Agent(
    role      = "ITSM Support Assistant",
    backstory = SYSTEM_PROMPT,
    tools     = [get_memory, save_memory, get_internal_information,
                 add_integers, create_ticket, fetch_all_tickets]
              + [MCP tools from mcp_server.py],
    llm       = "azure/<deployment>",  
)
```

### MCP Server (mcp_server.py)

Exposes **two tools** on `http://127.0.0.1:8000/mcp`:

| Tool name | Action |
|---|---|
| `create_servicenow_ticket` | POST to osTicket `/api/tickets.json` |
| `fetch_all_tickets` | GET from osTicket `/api/tickets.json` |

Tool names are unchanged so the SYSTEM_PROMPT examples remain valid.

### RAG (rag.py)

1. `build_index()` — reads `Modern Change Launch & Learn FAQ.pdf` with `pypdf`, chunks text, upserts into ChromaDB
2. `query_faq(query)` — embeds query via Azure OpenAI, queries ChromaDB, returns top chunks
3. Called by the `get_internal_information` tool in `tools.py`

### Memory (store.py)

Pure Python `dict` with `(namespace, key)` as the composite key.
`.search()` embeds the query and all stored texts, ranks by cosine similarity.

### User Cache (db.py)

MongoDB `user_cache` collection.  
Documents: `{ _id: "user:<email>", value: "<user_id>" }`  
`user_cache.set(key, value)` / `user_cache.get(key)` — same interface as the old Redis calls.

---

## Environment Variables

| Variable | Description |
|---|---|
| `AZURE_OPENAI_API_KEY` | Azure OpenAI API key |
| `AZURE_OPENAI_ENDPOINT` | Azure OpenAI endpoint URL |
| `AZURE_OPENAI_DEPLOYMENT_NAME` | Chat deployment name (e.g. `gpt-4o`) |
| `AZURE_OPENAI_EMBEDDING_DEPLOYMENT` | Embedding deployment (e.g. `text-embedding-ada-002`) |
| `AZURE_OPENAI_API_VERSION` | API version (e.g. `2025-01-01-preview`) |
| `MONGODB_URI` | MongoDB connection string |
| `MONGODB_DB` | Database name (default: `itsm_agent`) |
| `OSTICKET_URL` | osTicket base URL (no trailing slash) |
| `OSTICKET_API_KEY` | osTicket REST API key |
| `OSTICKET_TOPIC_ID` | Default Help Topic ID for new tickets |
