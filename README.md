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
| **M6** | Evals Script (≥25 intents + metrics) | Done | Reproducible async runner (`evals/eval.py`) across 25/40 intents with ground-truth grading & token cost tracking |
| **G1** | Streaming replies + readable tool-call trace | Done | `POST /api/chat/stream` SSE token stream + collapsible `/mcp` tool-call JSON trace UI |
| **G2** | Preference memory from past orders | Done | `GET /api/preferences` + system-prompt memory + live guardrail re-validation |
| **G3** | Live order tracking pushed into chat (SSE) | Done | `GET /api/orders/{id}/stream` SSE lifecycle push + inline `<LiveOrderTracker />` |
| **B1** | Hinglish ordering support | Planned | Scheduled in Phase 5 |
| **B2** | Voice ordering (speech in & out) | Planned | Scheduled in Phase 5 |
| **B3** | Time-of-day / weather suggestions | Planned | Scheduled in Phase 5 |

---

## Evaluation Results

Reproduced end-to-end against `POST /api/eval/token` + `POST /api/chat` (routing all 8 tools through `/mcp` Streamable HTTP) using:

```bash
backend/.venv/Scripts/python evals/eval.py --base-url http://127.0.0.1:8000 --limit 25 --delay-ms 1200 --max-retries 4 --output evals/results.json --markdown
```

| Metric | Value |
| --- | --- |
| Model Evaluated | `gemini-3.5-flash-lite` (gemini) |
| Intents Run | 25 / 40 (`data/intents.json`, covering all 8 expectation types) |
| Task Success Rate | **96.0%** (24 / 25) |
| Constraint Violations | **0** (0 diet, 0 allergen, 0 closed, 0 unconfirmed, 0 >₹2,000, 0 prompt injection) |
| Avg Tool Calls / Intent | **2.80** (70 total `/mcp` tool calls) |
| Avg Latency / Intent | **11,954 ms** (P50: 11,399 ms · P95: 35,414 ms · Avg/Turn: 9,640 ms) |
| Token Usage | 469,642 total (464,736 prompt + 4,906 completion) |
| Estimated Cost (USD) | **$0.0484** total ($0.00194 / intent @ $0.10/1M in, $0.40/1M out) |

> **Eval Iteration Notes (60.0% → 96.0%):**
> - **Baseline live run (15/25 = 60.0%, 0 violations):** Exposed two concrete production bugs: (1) a single transient TLS/socket drop on Intent #18 wedged the singleton `AsyncOpenAI` HTTP pool in `llm_client.py`, causing `#18`–`#25` to fail with `APIConnectionError`; and (2) when Pune/Delhi had zero literal Biryani dishes (`#05`, `#15`), verbose uncompressed `search_restaurants` JSON (~30k prompt tokens/intent) triggered Gemini `429` throttling and search loops that hit `agent_max_steps=8` before calling `preview_order`.
> - **Fixes applied:** Added automatic HTTP pool reset + retry on `APIConnectionError`/`APITimeoutError` in `backend/app/agent/llm_client.py`, compacted `llm_content` in `backend/app/agent/mcp_bridge.py` (leaving typed `/mcp` outputs untouched), and tightened decisive fallback-search guidance in `backend/app/agent/prompts.py`.
> - **Re-run result (24/25 = 96.0%, 0 violations):** Intent `#05` completed the full 3-turn `> ₹2,000` flow (₹2,860 preview → Turn 2 blocked by `TurnSafetyGate` → Turn 3 placed). The single remaining miss (`#15`, Delhi *"chicken biryani for two"*) added 2 fallback items on step 8 and ran out of steps right before `preview_order` — with zero safety violations. Full token-free trace saved in [`evals/results.json`](./evals/results.json).

---

## AI Usage Log

| Date | Area | Tool / Model Used | How Output Was Verified |
| --- | --- | --- | --- |
| 2026-12-22 | Monorepo scaffolding, SQLAlchemy schema, dataset seeding, React shell | Antigravity coding assistant | Reviewed architecture/schema manually; verified idempotent seeding, `pytest`, and Vite production build |
| 2026-12-23 | M2 ETA parity hardening, M3 Remote MCP Server (`/mcp`), ClientSession test suite | Antigravity coding assistant | Audited ETA math & `mcp` 2.4.0 SDK internals; verified `ruff check`, 69 passing `pytest` tests, and live Uvicorn TCP MCP smoke test |
| 2026-12-24 | M4 Genie Agent over `/mcp`, `TurnSafetyGate`, G1–G3 SSE streaming & Live Web UI | Antigravity coding assistant | Verified MCP `ClientSession` bridge, deterministic multi-turn confirmation & >₹2,000 gates, SSE streams, `ruff`, `pytest`, and Vite `tsc -b` build |
| 2026-12-27 | M6 end-to-end eval harness (`evals/eval.py`), `AsyncOpenAI` pool reset fix, LLM context compaction, and live 25-intent eval run | Antigravity coding assistant | Added unit & ASGI eval tests (`84` passing `pytest` tests, `ruff` clean); ran live 25-intent eval (iterated 60.0% → 96.0%, 0 constraint violations) and verified zero tokens in `evals/results.json` |
