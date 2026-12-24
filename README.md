# Twiggy Genie — AI Food Ordering Over MCP

**Twiggy Genie** is an AI-powered food ordering platform composed of three integrated parts built on a single source-of-truth domain layer:

1. **Twiggy Commerce API** (`backend/` — FastAPI + SQLAlchemy) — Restaurants, menus, ETA computation, carts, per-user isolation, code-level guardrails, and an order lifecycle simulator seeded with 120 restaurants and 3,000 dishes across 6 Indian cities.
2. **Twiggy MCP Server** (`/mcp` — Streamable HTTP via Official Python MCP SDK) — Authenticated per-user via bearer token, exposing 8 strictly typed MCP tools usable from Claude Desktop, Cursor, MCP Inspector, or automated eval harnesses.
3. **Genie Web App** (`frontend/` — React + Vite + TypeScript + Tailwind) — Streaming conversational ordering powered by the **same MCP tools**, with visible tool-call traces, live cart panel, and real-time order tracking.

> See [ARCHITECTURE.md](./ARCHITECTURE.md) for the full system diagram, data model, and engineering trade-offs.

---

## Repository Structure

```text
twiggy/
├── backend/            # FastAPI app, SQLAlchemy models, domain services, guardrails, /mcp, Genie agent, pytest
├── frontend/           # React + Vite + TypeScript + Tailwind SPA (Vercel-ready with /api & /mcp rewrites)
├── data/               # Official v1 seed dataset (restaurants.json, dishes.json, intents.json)
├── evals/              # End-to-end intent evaluation harness (runs >=25 intents)
├── docker-compose.yml  # Optional local PostgreSQL 16 service
├── .env.example        # Environment variable template (no secrets)
├── ARCHITECTURE.md     # System diagram, ERD data model, trade-offs
└── README.md
```

---

## Local Setup

### Prerequisites
- Python **3.11+** (`uv` recommended, or `pip`)
- Node.js **20+** & `npm`
- Optional: Docker (if using local PostgreSQL instead of the default zero-config SQLite or Neon Postgres)

### 1. Configure Environment
```bash
cp .env.example .env
# Edit .env and add your LLM_API_KEY (and Neon DATABASE_URL if using Postgres)
```

### 2. Backend Setup & Dataset Seeding
```bash
cd backend
uv venv --python 3.11
uv pip install -e ".[dev]"

# Seed 120 restaurants (R001–R120), 3,000 dishes (D0001–D3000), and demo accounts
.venv/Scripts/python -m app.db.seed      # Windows
# .venv/bin/python -m app.db.seed        # macOS / Linux

# Run FastAPI (REST + /mcp + Genie)
.venv/Scripts/uvicorn app.main:app --reload --port 8000
```

### 3. Frontend Setup
```bash
cd frontend
npm install
npm run dev
# Opens http://localhost:5173 (proxies /api, /mcp, and /health -> http://127.0.0.1:8000)
```

### 4. Run Tests
```bash
cd backend
.venv/Scripts/pytest -v
```

---

## Environment Variables (`.env.example`)

All required configuration keys are documented in [`.env.example`](./.env.example). Never commit `.env` or live API keys.

---

## Test Logins (Seeded Demo Accounts)

| Email | Password | City | Diet | Allergens | Budget |
| --- | --- | --- | --- | --- | --- |
| `veg.demo@twiggy.app` | `TwiggyDemo123!` | Bengaluru | `veg` | `["peanut"]` | ₹500 |
| `nonveg.demo@twiggy.app` | `TwiggyDemo123!` | Mumbai | `nonveg` | `[]` | ₹800 |

---

## How to Get a Test Token (MCP & Automated Evals)

Call `POST /api/eval/token` with a user profile to create a fresh isolated user and receive a bearer token usable immediately against `/mcp`:

```bash
curl -X POST http://localhost:8000/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{
    "diet": "veg",
    "allergens": ["peanut"],
    "city": "Bengaluru",
    "budget": 500
  }'
```

Response:
```json
{
  "token": "<bearer_token>"
}
```

Use the returned token in **MCP Inspector**, **Cursor**, or **Claude Desktop**:
- **MCP Endpoint (Streamable HTTP):** `http://localhost:8000/mcp` *(or `<LIVE_URL>/mcp`)*
- **Header:** `Authorization: Bearer <bearer_token>`
- **Tools Exposed (8):** `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`

### Connect with MCP Inspector
```bash
npx @modelcontextprotocol/inspector
```
1. Select **Streamable HTTP** transport.
2. Enter URL: `http://localhost:8000/mcp` *(or `<LIVE_URL>/mcp`)*.
3. Add custom header: `Authorization: Bearer <bearer_token>`.
4. Click **Connect** → **List Tools** → call `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, or `cancel_order`.

### Connect with Cursor (`.cursor/mcp.json`)
```json
{
  "mcpServers": {
    "twiggy-genie": {
      "url": "http://localhost:8000/mcp",
      "headers": {
        "Authorization": "Bearer <bearer_token>"
      }
    }
  }
}
```

### Connect with Claude Desktop (`claude_desktop_config.json`)
```json
{
  "mcpServers": {
    "twiggy-genie": {
      "command": "npx",
      "args": [
        "-y",
        "mcp-remote",
        "http://localhost:8000/mcp",
        "--header",
        "Authorization: Bearer <bearer_token>"
      ]
    }
  }
}
```

---

## Feature Status

| ID | Feature | Status | Notes |
| --- | --- | :---: | --- |
| **M1** | Auth & Profile (per-user isolation) | Done | Bcrypt auth, SHA-256 session tokens, `POST /api/eval/token`, editable profile UI |
| **M2** | Commerce API (filters, ETA, lifecycle simulator, closed check) | Done | Full filter/Haversine ETA search, cart, preview/place/track/cancel & simulator |
| **M3** | MCP Server (`/mcp`, 8 typed tools, confirmation id flow) | Done | Stateless Streamable HTTP via `mcp` 2.x `MCPServer`, Bearer auth, typed input/output schemas, `ToolError` guardrails |
| **M4** | Genie Agent (multi-turn, clarifying Q, preview + `"yes"` gate) | Done | `GenieAgent` over `/mcp` `ClientSession`, `TurnSafetyGate`, multi-turn edits, streaming React UI |
| **M5** | Guardrails in Code (allergen, diet, >₹2,000 re-confirm, prompt injection) | Done | Enforced deterministically in `services/guardrails.py` & `order_service.py` |
| **M6** | Evals Script (≥25 intents + metrics) | Scaffolded | CLI dry-run ready in `evals/eval.py` |
| **G1** | Streaming replies + readable tool-call trace | Done | `POST /api/chat/stream` SSE token stream + collapsible `/mcp` tool-call JSON trace UI |
| **G2** | Preference memory from past orders | Done | `GET /api/preferences` + system-prompt memory + live guardrail re-validation |
| **G3** | Live order tracking pushed into chat (SSE) | Done | `GET /api/orders/{id}/stream` SSE lifecycle push + inline `<LiveOrderTracker />` |
| **B1** | Hinglish ordering support | Planned | Scheduled in Phase 5 |
| **B2** | Voice ordering (speech in & out) | Planned | Scheduled in Phase 5 |
| **B3** | Time-of-day / weather suggestions | Planned | Scheduled in Phase 5 |

---

## Evaluation Results

> *Will be populated after running `evals/eval.py` across ≥25 intents end-to-end in Phase 5.*

| Metric | Value |
| --- | --- |
| Intents Run | _Pending_ |
| Task Success Rate | _Pending_ |
| Constraint Violations | _Pending_ |
| Avg Tool Calls / Intent | _Pending_ |
| Avg Latency (ms) | _Pending_ |
| Estimated Cost (USD) | _Pending_ |

---

## AI Usage Log

| Date | Area | Tool / Model Used | How Output Was Verified |
| --- | --- | --- | --- |
| 2026-12-22 | Monorepo scaffolding, SQLAlchemy schema, dataset seeding, React shell | Antigravity coding assistant | Reviewed architecture/schema manually; verified idempotent seeding, `pytest`, and Vite production build |
| 2026-12-23 | M2 ETA parity hardening, M3 Remote MCP Server (`/mcp`), ClientSession test suite | Antigravity coding assistant | Audited ETA math & `mcp` 2.4.0 SDK internals; verified `ruff check`, 69 passing `pytest` tests, and live Uvicorn TCP MCP smoke test |
| 2026-12-24 | M4 Genie Agent over `/mcp`, `TurnSafetyGate`, G1–G3 SSE streaming & Live Web UI | Antigravity coding assistant | Verified MCP `ClientSession` bridge, deterministic multi-turn confirmation & >₹2,000 gates, SSE streams, `ruff`, `pytest`, and Vite `tsc -b` build |
