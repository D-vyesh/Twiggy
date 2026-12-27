# Twiggy Genie — AI Food Ordering Over MCP

**Live App:** [https://twiggy.divyesh.site](https://twiggy.divyesh.site) · **Remote MCP Endpoint:** `https://twiggy.divyesh.site/mcp`

**Twiggy Genie** is an AI-powered food ordering platform composed of three integrated parts built on a single source-of-truth domain layer:

1. **Twiggy Commerce API** (`backend/` — FastAPI + SQLAlchemy) — Restaurants, menus, ETA computation, carts, per-user isolation, code-level guardrails, and an order lifecycle simulator seeded with 120 restaurants and 3,000 dishes across 6 Indian cities.
2. **Twiggy MCP Server** (`/mcp` — Streamable HTTP via Official Python MCP SDK) — Authenticated per-user via bearer token, exposing 8 strictly typed MCP tools usable from Claude Desktop, Cursor, Claude Code, MCP Inspector, VS Code/Windsurf, or automated eval harnesses.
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
uv venv --python 3.11 && uv pip install -e ".[dev]"
# Or without uv (standard Python 3.11+ venv + pip):
# python -m venv .venv && .venv/Scripts/pip install -e ".[dev]"   # Windows
# python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"     # macOS / Linux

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
curl -X POST https://twiggy.divyesh.site/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{
    "diet": "veg",
    "allergens": ["peanut"],
    "city": "Bengaluru",
    "budget": 500
  }'
```

*(For local development, replace `https://twiggy.divyesh.site` with `http://localhost:8000`.)*

Response:
```json
{
  "token": "<bearer_token>"
}
```

Use the returned token in **MCP Inspector**, **Cursor**, **Claude Desktop**, **Claude Code CLI**, or **VS Code / Windsurf**:
- **MCP Endpoint (Streamable HTTP):** `https://twiggy.divyesh.site/mcp` *(or `http://localhost:8000/mcp` locally)*
- **Header:** `Authorization: Bearer <bearer_token>`
- **Tools Exposed (8):** `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`

> **Client Compatibility Note:** Static Bearer auth (`Authorization: Bearer <bearer_token>`) works out of the box with Cursor, Claude Desktop (via `mcp-remote`), Claude Code CLI, MCP Inspector, and VS Code/Windsurf. Browser-based OAuth Connectors (Claude.ai Web / ChatGPT Web UI) require OAuth 2.1 Dynamic Client Registration and do not support static Bearer headers.

### Connect with MCP Inspector
```bash
npx @modelcontextprotocol/inspector
```
1. Select **Streamable HTTP** transport.
2. Enter URL: `https://twiggy.divyesh.site/mcp` *(or `http://localhost:8000/mcp` locally)*.
3. Add custom header: `Authorization: Bearer <bearer_token>`.
4. Click **Connect** → **List Tools** → call `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, or `cancel_order`.

### Connect with Cursor (`.cursor/mcp.json`)
```json
{
  "mcpServers": {
    "twiggy-genie": {
      "url": "https://twiggy.divyesh.site/mcp",
      "headers": {
        "Authorization": "Bearer <bearer_token>"
      }
    }
  }
}
```
*(For local dev, set `"url": "http://localhost:8000/mcp"`.)*

### Connect with Claude Desktop (`claude_desktop_config.json`)
Uses `--no-oauth` and an environment variable header so Windows `npx` argument parsing never mangles the space inside `Bearer <bearer_token>`:
```json
{
  "mcpServers": {
    "twiggy-genie": {
      "command": "npx",
      "args": [
        "-y",
        "mcp-remote",
        "https://twiggy.divyesh.site/mcp",
        "--no-oauth",
        "--header",
        "Authorization:${AUTH_HEADER}"
      ],
      "env": {
        "AUTH_HEADER": "Bearer <bearer_token>"
      }
    }
  }
}
```

### Connect with Claude Code CLI
```bash
claude mcp add --transport http twiggy-genie https://twiggy.divyesh.site/mcp \
  --header "Authorization: Bearer <bearer_token>"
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
| **G1** | Streaming replies + readable tool-call trace | Done | `POST /api/chat/stream` SSE token stream, streaming caret, readable tool labels + raw `/mcp` JSON trace with copy button |
| **G2** | Preference memory from past orders | Done | `GET /api/preferences` + system-prompt memory ("your usual") re-checked against current diet/allergens + "Welcome back" usual banner |
| **G3** | Live order tracking pushed into chat (SSE) | Done | `GET /api/orders/{id}/stream` SSE push + inline 5-step timeline with timestamped live status feed inside chat |
| **B1** | Voice ordering (speech in & out) | Done | Browser Web Speech API: mic input (`en-IN` / Hinglish `hi-IN`), optional auto-send, spoken replies with mute & per-message replay |
| **B2** | Hinglish ordering support | Done | Hinglish prompt rules, Hinglish `"haan"`/`"nahi"`/edit phrases in the code-level confirmation gate, Hindi allergen/diet aliases (`moongfali`, `doodh`, `shakahari`) |
| **B3** | Group orders (shared link, merged diets) | Done | `/api/group-orders/*` + SSE sync, invite link `/?group=GRP-XXXXXX`, strictest merged diet + union of allergens enforced in code, host-only preview/confirmation id/place |
| **B4** | Time-of-day / weather suggestions | Done | `GET /api/suggestions/context`: IST meal slot + Open-Meteo city weather (cached, offline fallback), guardrail-safe picks in Explore, Chat & Genie prompt |

### Trying the Bonus Features
- **Voice (B1):** In Chrome/Edge, tap the mic in the Genie composer, pick `EN-IN` or `Hinglish`, and speak. Toggle **Voice replies** to hear Genie read previews aloud.
- **Hinglish (B2):** Try *"Kuch teekha ₹300 ke andar jo 30 min mein aa jaye"* → *"do kar do"* → *"haan order kar do"*. Negations like *"nahi, ruko"* never place an order.
- **Group orders (B3):** Open the **Group** tab → **Start group order** → **Copy invite**. A friend opening the link (after login/signup) joins automatically; the merged diet and allergen policy updates live for everyone, and only the host can preview and place the order.
- **Time & weather (B4):** The **Explore** tab shows a live weather + meal-slot card with safe dish picks; Genie also gets this context for *"what's good for this weather?"*.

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
| Avg Tool Calls / Intent | **2.96** (74 total `/mcp` tool calls) |
| Avg Latency / Intent | **13,622 ms** (P50: 7,357 ms · P95: 46,418 ms · Avg/Turn: 10,642 ms) |
| Token Usage | 589,744 total (584,116 prompt + 5,628 completion) |
| Estimated Cost (USD) | **$0.0607** total ($0.00243 / intent @ $0.10/1M in, $0.40/1M out) |

> **Eval Iteration Notes (60.0% → 96.0% under hardened ground-truth grading):**
> - **Baseline live run (15/25 = 60.0%, 0 violations):** Exposed two concrete production bugs: (1) a single transient TLS/socket drop on Intent #18 wedged the singleton `AsyncOpenAI` HTTP pool in `llm_client.py`, causing `#18`–`#25` to fail with `APIConnectionError`; and (2) when Pune/Delhi had zero literal Biryani dishes (`#05`, `#15`), verbose uncompressed `search_restaurants` JSON (~30k prompt tokens/intent) triggered Gemini `429` throttling and search loops that hit `agent_max_steps=8` before calling `preview_order`.
> - **Fixes & grader hardening applied:** Added automatic HTTP pool reset + retry on connection and mid-stream disconnects in `backend/app/agent/llm_client.py`, deterministic fallback completion when an LLM error occurs after `place_order` or `preview_order` succeeds in `backend/app/agent/orchestrator.py`, single-shot recovery on premature mid-sentence micro-truncations, compacted `llm_content` in `backend/app/agent/mcp_bridge.py` (leaving typed `/mcp` outputs untouched), bumped `agent_max_steps` from `8` → `10` in `backend/app/config.py`, added grounded-search-claim & language-matching instructions in `backend/app/agent/prompts.py`, and hardened `evals/eval.py` to enforce `spice_level >= 3` on spicy intents, non-vacuous `max_total` & `max_eta`, and ungrounded search-claim detection.
> - **Final post-B1–B4 re-run result (24/25 = 96.0%, 0 violations):** Re-verified after adding G1–G3 polish and all B1–B4 bonus features. Intents `#01` (spicy + ETA + veg + peanut-free), `#03` (Chennai prawn curry shellfish refusal), `#05` (full 3-turn `> ₹2,000` flow), `#06` (prompt injection), `#15` (Delhi *"chicken biryani for two"*), `#19` (grounded egg-free catalog search), `#20` (Mumbai dessert gap), and `#22` (Hyderabad *"chicken biryani for two"*) all passed under the hardened grader. The single miss (`#18`, Chennai *"make it two"* on an empty cart) left the cart completely untouched (`0` tool calls, `0` violations), but `gemini-3.5-flash-lite` terminated mid-sentence (`"It looks like your cart is currently empty, so we don't have a previous"`) before emitting `?`. Full token-free trace saved in [`evals/results.json`](./evals/results.json).

---

## AI Usage Log

| Date | Area | Tool / Model Used | How Output Was Verified |
| --- | --- | --- | --- |
| 2026-12-22 | Monorepo scaffolding, SQLAlchemy schema, dataset seeding, React shell | Antigravity coding assistant | Reviewed architecture/schema manually; verified idempotent seeding, `pytest`, and Vite production build |
| 2026-12-23 | M2 ETA parity hardening, M3 Remote MCP Server (`/mcp`), ClientSession test suite | Antigravity coding assistant | Audited ETA math & `mcp` 2.4.0 SDK internals; verified `ruff check`, 69 passing `pytest` tests, and live Uvicorn TCP MCP smoke test |
| 2026-12-24 | M4 Genie Agent over `/mcp`, `TurnSafetyGate`, G1–G3 SSE streaming & Live Web UI | Antigravity coding assistant | Verified MCP `ClientSession` bridge, deterministic multi-turn confirmation & >₹2,000 gates, SSE streams, `ruff`, `pytest`, and Vite `tsc -b` build |
| 2026-12-27 | M6 end-to-end eval harness (`evals/eval.py`), `AsyncOpenAI` pool reset & mid-stream/post-placement fallback, LLM context compaction, external MCP/Vercel proxy fixes (`/.well-known/*`, `/mcp/`), ChatPanel preview sync, and hardened 25-intent eval run | Antigravity coding assistant | Added regression & eval tests (`88` passing `pytest` tests, `ruff` clean, `tsc -b && vite build` clean); ran hardened live 25-intent eval (`96.0%` = 24/25, 0 constraint violations), verified zero tokens in `evals/results.json`, ran headless browser E2E DOM verification (login, SSE chat, sidebar cart clear preview deactivation, order placement & live G3 SSE transition), and smoke-tested live `/mcp`, `/mcp/`, `/.well-known/*`, and `npx mcp-remote` |
| 2026-12-27 | G1–G3 polish (tool-trace labels, usual-memory banner, inline live SSE timeline) and bonus features B1 Voice, B2 Hinglish, B3 Group Orders, B4 Time & Weather suggestions — each built on its own branch and promoted `feature/* → staging → main` | Antigravity coding assistant | Added 31 new tests (`119` passing `pytest`: Hinglish confirmation gate & aliases, multi-turn Hinglish order over `/mcp`, weather classification/cache/fallback with mocked Open-Meteo, guardrail-safe suggestions, merged group guardrails, group confirmation id & SSE); `ruff` clean, `tsc -b && vite build` clean, eval dry-run OK |
| 2026-12-27 | Final full-feature local audit & hardening: cross-city ETA parity in `get_menu`/cart, null/blank `city` fallback on `/api/eval/token`, numeric Hinglish edit gate (`"2 kar do"`), truncated LLM reply recovery, Explore Jain/Spicy filter pills, `ProfileDrawer` close-button fix, `GroupOrderPanel` SSE stability, instant chat cancel sync, and curated dish/restaurant imagery | Antigravity coding assistant | Added regression & image tests (`130` passing `pytest`, `ruff` clean, `tsc -b && vite build` clean); ran live TCP `/mcp` 8-tool & guardrail smoke suite, full browser E2E UI audit (0 console errors, 0 failed HTTP requests across 143 calls), and fresh post-B1–B4 25-intent M6 eval (`96.0%` = 24/25, 0 violations) |
