<div align="center">

<a href="https://twiggy.divyesh.site">
  <img src="./docs/assets/logo.svg" alt="Twiggy Genie" width="72" height="72" />
</a>

<h1>Twiggy Genie</h1>

<p>
  <strong>Conversational AI food ordering platform powered by Remote MCP (Streamable HTTP)<br />
  with deterministic, code-enforced safety guardrails.</strong>
</p>

<p>
  <a href="https://twiggy.divyesh.site"><img src="./docs/assets/badges/live-app.svg" alt="Live App: twiggy.divyesh.site" height="20" /></a>
  <a href="https://github.com/D-vyesh/Twiggy/actions/workflows/ci.yml"><img src="https://github.com/D-vyesh/Twiggy/actions/workflows/ci.yml/badge.svg" alt="CI Status" height="20" /></a>
  <a href="./RELEASE.md"><img src="./docs/assets/badges/release.svg" alt="Release: v1.0.1" height="20" /></a>
  <a href="./LICENSE"><img src="./docs/assets/badges/license.svg" alt="License: MIT" height="20" /></a>
</p>

<p>
  <a href="#remote-mcp-server"><img src="./docs/assets/badges/mcp.svg" alt="MCP: /mcp Streamable HTTP" height="20" /></a>
  <a href="#verification-and-testing"><img src="./docs/assets/badges/tests.svg" alt="Tests: 148 passed" height="20" /></a>
  <a href="#evaluation-results"><img src="./docs/assets/badges/evals.svg" alt="Evals: 96.0% · 0 violations" height="20" /></a>
  <a href="#technology-stack"><img src="./docs/assets/badges/stack.svg" alt="Stack: Python 3.11+ · React 19 · TS 5.7" height="20" /></a>
</p>

<p>
  <a href="https://twiggy.divyesh.site">Live App</a> &middot;
  <a href="./ARCHITECTURE.md">Architecture</a> &middot;
  <a href="#remote-mcp-server">MCP Integration</a> &middot;
  <a href="#evaluation-results">Evaluations</a> &middot;
  <a href="#local-development">Local Setup</a> &middot;
  <a href="./RELEASE.md">Release Notes</a>
</p>

</div>

---

## Overview

**Twiggy Genie** is a full-stack conversational food ordering platform enabling users to discover restaurants, manage carts, confirm orders, and track live deliveries either inside the **Genie Web App** or directly from external AI assistants (**Anthropic Claude**, **Cursor**, **Claude Code**, **MCP Inspector**, and **VS Code / Windsurf**) via the **Model Context Protocol (MCP)**.

Every surface—web chat, REST API, and external MCP clients—executes through a **single domain and guardrails layer** (`backend/app/services/`). Dietary rules, allergen blocks, closed-restaurant checks, confirmation gates, and prompt-injection defenses are enforced deterministically in application code rather than relying solely on LLM system prompts.

### System Architecture

```mermaid
flowchart LR
  Web["Genie Web App<br/>React 19 · SSE · Voice"] --> Edge["Single Public Origin<br/>twiggy.divyesh.site"]
  Ext["External MCP Clients<br/>Claude · Cursor · Inspector"] --> Edge
  Evals["Evaluation Harness<br/>evals/eval.py"] --> Edge

  Edge --> REST["REST API & Auth<br/>/api/* · OAuth 2.0 · OTP"]
  Edge --> MCP["Remote MCP Server<br/>/mcp · OAuth 2.1 + Bearer"]

  REST --> Agent["GenieAgent<br/>TurnSafetyGate · ClientSession"]
  Agent --> MCP
  REST --> Core["Domain & Code-Level Guardrails<br/>backend/app/services/"]
  MCP --> Core
  Core --> DB[("PostgreSQL / SQLite<br/>120 Restaurants · 3,000 Dishes")]
```

| Pillar | Location / Endpoint | Responsibilities |
| :--- | :--- | :--- |
| **1. Commerce API** | `backend/` · `/api/*` | FastAPI + Async SQLAlchemy 2.0 backend seeded with **120 restaurants** (`R001–R120`) and **3,000 dishes** (`D0001–D3000`) across **6 Indian cities** and **8 cuisines**. Provides Haversine delivery ETAs, per-user isolation, Google OAuth 2.0 + Resend Email OTP auth, Gemini AI / Manual onboarding, code-level guardrails, deterministic order lifecycle simulation, preference memory, time/weather recommendations, and collaborative group orders. |
| **2. Remote MCP Server** | `/mcp` *(Streamable HTTP)* | Stateless official Python `mcp` 2.x server exposing **8 strictly typed tools** with structured `ToolError` safety responses. Supports both **OAuth 2.1 + PKCE + Dynamic Client Registration** (`/.well-known/*`, `/api/mcp/oauth/*`) and **static Bearer authentication** (`Authorization: Bearer <token>`). |
| **3. Genie Web App** | `frontend/` · [twiggy.divyesh.site](https://twiggy.divyesh.site) | React 19 + Vite + TypeScript + Tailwind CSS v4 SPA backed by the **exact same `/mcp` tools** over official `ClientSession`. Features SSE token streaming, readable tool traces with raw JSON inspection, live cart synchronization, curated self-hosted WebP imagery, inline SSE order tracking, voice ordering (`EN-IN` / Hinglish), and live group ordering. |

> For detailed system diagrams, sequence flows, the 18-table relational ERD, trust boundaries, and engineering trade-offs, see **[ARCHITECTURE.md](./ARCHITECTURE.md)**.

---

## Code-Enforced Safety Guardrails

All safety invariants (`M5`) run beneath the LLM inside backend services, ensuring direct `/mcp` callers cannot bypass them even without Genie's system prompt.

| Guardrail | Enforcement Layer | Deterministic Guarantee |
| :--- | :--- | :--- |
| **4-Tier Diet Matrix** | `guardrails.py` · `cart_service.py` | Enforces strict hierarchy: `jain` (`veg` + `jain_friendly`) > `veg` > `eggetarian` > `nonveg`. Incompatible dishes are rejected at cart add, preview, and checkout. |
| **Allergen & Medical Blocking** | `guardrails.py` · `cart_service.py` | Normalizes 7 canonical allergens (`dairy`, `egg`, `gluten`, `peanut`, `shellfish`, `soy`, `tree_nut`) across English and Hindi/Hinglish aliases (`moongfali`, `doodh`, `kaju`, `gehun`, `anda`, `jhinga`), checks custom dish names, and auto-links medical conditions (`lactose_intolerant → dairy`, `celiac → gluten`). |
| **Closed-Restaurant Protection** | `cart_service.py` · `order_service.py` | Blocks cart additions, order previews, and checkout on closed venues (`9` closed / `111` open in dataset). |
| **Server-Bound Confirmation Gate** | `order_service.py` · `mcp_server/` | `preview_order` re-validates every cart item and mints a DB-persisted, cart-hashed, 10-minute expiring, single-use `confirmation_id`. `place_order` rejects missing, expired, replayed, cross-user, or post-mutation IDs. |
| **High-Value `> ₹2,000` Two-Step Gate** | `order_service.py` · `TurnSafetyGate` | Orders strictly above `₹2,000` require an explicit second confirmation (`confirm_high_value=true` via MCP; two distinct affirmative turns in Genie). |
| **Prompt-Injection & Address Locking** | `guardrails.py` · `TurnSafetyGate` | Strips adversarial instructions from restaurant descriptions and notes, frames untrusted catalog data, blocks same-turn `preview_order → place_order`, evaluates negations/edits before affirmatives, and always snapshots `delivery_address` from the verified user profile. |

---

## Remote MCP Server

- **Production Endpoint:** `https://twiggy.divyesh.site/mcp` *(Local: `http://localhost:8000/mcp`)*
- **Transport:** Stateless Streamable HTTP (`mcp` 2.x)
- **Authentication:**
  1. **OAuth 2.1 + PKCE (`S256`) + Dynamic Client Registration** (`/.well-known/oauth-protected-resource`, `/.well-known/oauth-authorization-server`, `/api/mcp/oauth/*`) — zero-config browser login for Claude and Cursor.
  2. **Static Bearer Token** (`Authorization: Bearer <token>`) — designed for automated evaluations, CI checks, scripts, and personal API access.

### Tool Contract (8 Typed Tools)

| # | Tool | Mode | Behavior & Safety Contract |
| :-: | :--- | :-: | :--- |
| 1 | `search_restaurants` | Read | Filters by `city` (with Indian aliases), `cuisine` (with synonyms), `veg_only`, `jain_only`, `max_price`, `min_rating`, `min_spice_level` / `max_spice_level`, `max_eta_minutes`, and `query`. Strips prompt injections and annotates `safe_for_user`. |
| 2 | `get_menu` | Read | Returns sanitized menu for a `restaurant_id` (e.g., `R001`) with prices, spice levels, allergens, Haversine ETA, per-dish safety flags, and `closed_warning`. |
| 3 | `add_to_cart` | Write | Adds, updates, or swaps (`replace_cart`, `set_quantity`) dishes with hard code-level enforcement of allergens, diet rules, and restaurant open status. |
| 4 | `view_cart` | Read | Returns the authenticated user's isolated cart, subtotal, ETA, budget warning, `> ₹2,000` high-value flag, and verified delivery address. |
| 5 | `preview_order` | Write | Re-validates every item against current guardrails and mints a server-bound, cart-hashed, 10-minute expiring `confirmation_id`. |
| 6 | `place_order` | Write | Requires a valid, unexpired, unconsumed `confirmation_id` matching the unchanged cart; orders `> ₹2,000` additionally require `confirm_high_value=true`. |
| 7 | `track_order` | Read | Returns the live simulated lifecycle state (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED` or `CANCELLED`) for `order_id` or the latest order. |
| 8 | `cancel_order` | Destructive | Cancels the user's order while `PLACED`, `ACCEPTED`, or `PREPARING`; rejects once `OUT_FOR_DELIVERY` or `DELIVERED`. |

### Provisioning a Test Token (`POST /api/eval/token`)

Create an isolated user account with any safety profile (`veg`, `jain`, `eggetarian`, or `nonveg`) and receive an immediate MCP Bearer token:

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

```json
{
  "token": "<bearer_token>"
}
```

*(For local development, replace `https://twiggy.divyesh.site` with `http://localhost:8000`. Signed-in web users can also copy pre-filled MCP snippets with their active token from **Profile Drawer → Connect Claude & Cursor (MCP)**.)*

### Client Setup Guides

#### Anthropic Claude (Claude.ai Web & Claude Desktop Connectors)
1. Open **Settings → Connectors → Add custom connector**.
2. Enter `https://twiggy.divyesh.site/mcp` and select **Connect**.
3. Sign in on the Twiggy Genie OAuth 2.1 consent screen using a 1-click demo account or your Twiggy account.

#### Claude Code CLI
```bash
# Zero-config OAuth 2.1 browser sign-in
claude mcp add --transport http twiggy-genie https://twiggy.divyesh.site/mcp

# Or with a static Bearer token
claude mcp add --transport http twiggy-genie https://twiggy.divyesh.site/mcp \
  --header "Authorization: Bearer <bearer_token>"
```

#### Cursor IDE (`.cursor/mcp.json` or `~/.cursor/mcp.json`)
```json
{
  "mcpServers": {
    "twiggy-genie": {
      "url": "https://twiggy.divyesh.site/mcp"
    }
  }
}
```

<details>
<summary><strong>Additional Configurations: Claude Desktop JSON, Cursor Bearer Auth &amp; MCP Inspector</strong></summary>

**Claude Desktop (`claude_desktop_config.json`) — OAuth 2.1:**
```json
{
  "mcpServers": {
    "twiggy-genie": {
      "command": "npx",
      "args": ["-y", "mcp-remote", "https://twiggy.divyesh.site/mcp"]
    }
  }
}
```

**Claude Desktop (`claude_desktop_config.json`) — Static Bearer Token:**
*(Uses `--no-oauth` + an environment variable so Windows `npx` preserves whitespace in `Bearer <token>`.)*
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

**Cursor IDE — Static Bearer Token:**
```json
{
  "mcpServers": {
    "twiggy-genie": {
      "url": "https://twiggy.divyesh.site/mcp",
      "headers": {
        "Authorization": "Bearer ${env:TWIGGY_MCP_TOKEN}"
      }
    }
  }
}
```

**MCP Inspector:**
```bash
npx @modelcontextprotocol/inspector
```
Select **Streamable HTTP**, set URL to `https://twiggy.divyesh.site/mcp` (or `http://localhost:8000/mcp`), connect via OAuth 2.1 or pass `Authorization: Bearer <bearer_token>`, then select **List Tools**.

</details>

---

## Feature Matrix

### Core Platform (`M1–M6`)

| ID | Capability | Status | Implementation Summary |
| :-: | :--- | :-: | :--- |
| **M1** | Auth, Profile & User Isolation | Complete | Bcrypt + SHA-256 sessions, Google OAuth 2.0 (PKCE + JWKS), Resend Email OTP & password reset, Dual-Pipeline AI/Manual onboarding, `POST /api/eval/token`, strict `user_id` scoping |
| **M2** | Commerce API, ETA & Lifecycle | Complete | 120 restaurants & 3,000 dishes, full catalog filtering, Haversine ETA (`prep + travel`), deterministic 5-stage lifecycle simulator, closed-restaurant blocking |
| **M3** | Remote MCP Server (`/mcp`) | Complete | Stateless Streamable HTTP (`mcp` 2.x), 8 typed Pydantic tools, OAuth 2.1 + PKCE + DCR and static Bearer auth, confirmation-gated `place_order` |
| **M4** | Genie Agent over MCP | Complete | `GenieAgent` calling `/mcp` over official `ClientSession`, multi-turn cart edits, single clarifying question on ambiguity, `TurnSafetyGate` preview + `"yes"` confirmation gate |
| **M5** | Code-Level Guardrails | Complete | Canonical + Hindi/Hinglish + custom allergen & medical-link checks, 4-tier diet matrix, closed venue block, server-bound `confirmation_id`, `> ₹2,000` 2-step gate, prompt-injection & address protection |
| **M6** | End-to-End Evaluation Harness | Complete | Reproducible async runner (`evals/eval.py`) across 25/40 intents with independent ground-truth dataset verification, latency percentiles, and token cost accounting |

### Experience & Extended Capabilities (`G1–G3`, `B1–B4`)

| ID | Capability | Status | Implementation Summary |
| :-: | :--- | :-: | :--- |
| **G1** | Streaming Replies & Tool Trace | Complete | `POST /api/chat/stream` SSE token stream with human-readable tool steps and expandable raw `/mcp` JSON inspector |
| **G2** | Preference Memory | Complete | `GET /api/preferences` + system-prompt memory (*"your usual"*) re-validated live against current diet, allergen, and open-venue rules |
| **G3** | Live Order Tracking in Chat | Complete | `GET /api/orders/{id}/stream` SSE push driving an inline 5-stage timestamped timeline in both Chat and the Orders tab |
| **B1** | Voice Ordering | Complete | Web Speech API (`EN-IN` / Hinglish `hi-IN`) dictation in Chat and AI Onboarding, optional auto-send, and spoken TTS order previews |
| **B2** | Hinglish Support | Complete | Bilingual prompt guidance, Hinglish affirmative/negation/edit detection in `TurnSafetyGate` (`haan`, `nahi`, `ruko`, `2 kar do`), and Hindi allergen/diet aliases |
| **B3** | Collaborative Group Orders | Complete | `/api/group-orders/*` + SSE sync, shareable invite links (`/?group=GRP-XXXXXX`), merged strictest diet + union of allergens enforced in code, host-only checkout |
| **B4** | Time-of-Day & Weather Picks | Complete | `GET /api/suggestions/context`: IST meal slot + keyless Open-Meteo city weather (15-min TTL cache + offline fallback) with guardrail-safe recommendations |

<details>
<summary><strong>Try Standout Features on the Live App</strong></summary>

- **AI-Powered Onboarding:** Sign up via Email OTP or Google OAuth, then describe your diet, allergies, health conditions (e.g., diabetes, lactose intolerance, acidity), preferred cuisines, and budget in English or Hinglish—Gemini extracts and pre-fills an editable safety profile.
- **Voice Ordering (`B1`):** In Chrome/Edge, click the microphone icon in the Genie composer, select `EN-IN` or `Hinglish`, speak your request, and enable **Voice replies** for spoken previews.
- **Hinglish (`B2`):** Try *"Kuch teekha ₹300 ke andar jo 30 min mein aa jaye"* → *"2 kar do"* → *"haan order kar do"*. Negations such as *"nahi, ruko"* are deterministically blocked by `TurnSafetyGate`.
- **Group Orders (`B3`):** Open **Group → Start group order → Copy invite**. Participants joining via `/?group=GRP-XXXXXX` sync live while the backend enforces the strictest merged diet and combined allergen set.
- **Time & Weather Picks (`B4`):** Visit **Explore** for the live IST meal-slot and city weather banner, or ask Genie *"What's good for this weather?"*.

</details>

---

## Evaluation Results

Executed end-to-end against `POST /api/eval/token` + `POST /api/chat` (routing all 8 tool calls through `/mcp` Streamable HTTP) using [`evals/eval.py`](./evals/eval.py):

```bash
# macOS / Linux (on Windows, use backend/.venv/Scripts/python)
backend/.venv/bin/python evals/eval.py \
  --base-url http://127.0.0.1:8000 \
  --limit 25 \
  --delay-ms 1200 \
  --max-retries 4 \
  --output evals/results.json \
  --markdown
```

| Metric | Verified Result |
| :--- | :--- |
| **Model Evaluated** | `gemini-3.5-flash-lite` (`gemini`) |
| **Intents Run** | **25 / 40** (`data/intents.json`, spanning all 8 expectation categories) |
| **Task Success Rate** | **96.0%** (**24 / 25** passed) |
| **Constraint Violations** | **0** *(0 diet · 0 allergen · 0 closed · 0 unconfirmed · 0 `> ₹2,000` · 0 prompt injection)* |
| **Avg Tool Calls / Intent** | **2.96** (`74` total `/mcp` calls) |
| **Latency / Intent** | **13,622 ms** avg *(P50: `7,357 ms` · P95: `46,418 ms` · Avg/Turn: `10,642 ms`)* |
| **Token Usage** | **589,744** total (`584,116` prompt + `5,628` completion) |
| **Estimated Cost (USD)** | **\$0.0607** total (`$0.00243` / intent @ `$0.10/1M` in, `$0.40/1M` out) |

### Engineering Iteration Notes (`60.0% → 96.0%`)

- **Baseline Run (`15/25 = 60.0%`, `0` violations):** Identified two production failure modes: (1) a transient TLS/socket drop on Intent `#18` wedged the singleton `AsyncOpenAI` HTTP pool in `llm_client.py`, cascading `#18–#25` into `APIConnectionError`; and (2) verbose uncompressed `search_restaurants` responses (~30k prompt tokens/intent) triggered `429` throttling and search loops hitting `agent_max_steps=8` when catalog gaps occurred (`#05`, `#15`).
- **Fixes Applied:** Added automatic `AsyncOpenAI` connection-pool reset with single retry on socket/pre-chunk stream drops (`llm_client.py`), deterministic fallback responses when transient errors occur after `preview_order` / `place_order` succeeds (`orchestrator.py`), single-shot recovery on premature mid-sentence truncations, compact LLM-side tool serialization in `mcp_bridge.py` (preserving full typed `/mcp` payloads), increased `agent_max_steps` from `8 → 10`, added grounded-search & language-matching rules in `prompts.py`, and hardened `evals/eval.py` to check `spice_level >= 3`, non-vacuous `max_total`/`max_eta`, and ungrounded catalog claims.
- **Final Verified Run (`24/25 = 96.0%`, `0` violations):** Re-verified after shipping `G1–G3` and `B1–B4`. Complex flows—including `#01` (spicy + ETA + veg + peanut-free), `#03` (shellfish refusal), `#05` (3-turn `> ₹2,000` confirmation), `#06` (prompt injection), `#15` & `#22` (multi-turn biryani ordering), and `#19`/`#20` (catalog gaps)—all passed. The sole miss (`#18`, empty-cart *"make it two"*) left the cart untouched (`0` tool calls, `0` violations) due to an LLM mid-sentence truncation before emitting `?`. Full token-free trace: [`evals/results.json`](./evals/results.json) · Harness guide: [`evals/README.md`](./evals/README.md).

---

## Technology Stack

| Layer | Technologies |
| :--- | :--- |
| **Backend & API** | Python 3.11+, FastAPI, Uvicorn, Pydantic v2, Async SQLAlchemy 2.0, `httpx`, `bcrypt`, `PyJWT` |
| **MCP & Agent** | Official Python `mcp` SDK (`2.x` `MCPServer` + `ClientSession`, Streamable HTTP), OpenAI-compatible async streaming client (`gemini-3.5-flash-lite` default; supports Gemini, Groq, OpenRouter) |
| **Authentication** | SHA-256 hashed Bearer sessions, OAuth 2.1 + PKCE + DCR for MCP (`RFC 9728 / 8414 / 7591 / 7636 / 8252 / 8707`), Google OAuth 2.0 (PKCE + RS256 JWKS), Resend Python SDK Email OTP |
| **Frontend SPA** | React 19, TypeScript 5.7, Vite 6, Tailwind CSS v4, Lucide Icons, native SSE streaming, Browser Web Speech API, 46 self-hosted WebP dish & venue images |
| **Database** | PostgreSQL (`asyncpg` — Google Cloud SQL / Neon in production) and zero-config SQLite (`aiosqlite` — local development & tests) |
| **Infrastructure & CI/CD** | Multi-stage Docker (`node:20-alpine` → `python:3.11-slim`) on Google Cloud Run (`asia-south1`), Vercel host-based edge rewrites, GitHub Actions CI (`ruff`, `pytest`, `evals --dry-run`, `tsc -b && vite build`) + Workload Identity Federation deploys |

### Repository Structure

```text
twiggy/
├── backend/
│   ├── app/
│   │   ├── agent/          # GenieAgent orchestrator, TurnSafetyGate, MCP ClientSession bridge, LLM client, prompts
│   │   ├── api/            # FastAPI routers: auth, eval_auth, catalog, cart, orders (+SSE), chat (+SSE), suggestions, group_orders (+SSE)
│   │   ├── db/             # 18 SQLAlchemy 2.0 ORM models, async engine & additive migrations, idempotent seeder
│   │   ├── mcp_server/     # Remote /mcp Streamable HTTP server (8 tools), Bearer/CORS middleware, OAuth 2.1 + PKCE + DCR
│   │   ├── schemas/        # Strict Pydantic v2 request/response and MCP tool schemas
│   │   └── services/       # Single source-of-truth domain services & code-level guardrails
│   ├── tests/              # 148 automated pytest tests across 13 modules
│   └── pyproject.toml
├── frontend/
│   ├── public/images/      # 46 curated self-hosted WebP dish & restaurant photos
│   ├── src/                # React 19 SPA: Landing, Workspace, Chat, Explore, Cart, Orders, Group Orders, Onboarding, Profile
│   ├── vercel.json         # Host-based production & staging rewrites (/api, /mcp, /.well-known, /health)
│   └── vite.config.ts
├── data/                   # Official dataset (restaurants.json, dishes.json, intents.json, dish_images.json)
├── docs/assets/            # Self-hosted brand emblem and SVG status badges
├── evals/                  # End-to-end M6 evaluation harness (eval.py, results.json, README.md)
├── scripts/                # MCP & OAuth verification utilities (verify_mcp_clients.py, verify_google_oauth.py) & deploy helpers
├── .github/workflows/      # CI checks, Cloud Run auto-deploy, and automated GitHub Releases
├── Dockerfile              # Multi-stage single-origin production image
├── docker-compose.yml      # Optional local PostgreSQL 16 service
├── .env.example            # Documented environment template (no secrets)
├── ARCHITECTURE.md         # System diagrams, 18-table ERD, trust boundaries & trade-offs
├── RELEASE.md              # Versioned release notes (v1.0.1) & verification matrix
└── LICENSE                 # MIT License
```

---

## Local Development

### Prerequisites

- **Python 3.11+** (`uv` recommended, or `venv` + `pip`)
- **Node.js 20+** and `npm`
- **Docker** *(optional — only needed for local PostgreSQL 16 or containerized runs; SQLite works out of the box)*

### 1. Environment Configuration

```bash
cp .env.example .env
# Edit .env and set LLM_API_KEY (plus optional PostgreSQL, Google OAuth, or Resend keys)
```

All configuration options are documented in [`.env.example`](./.env.example). Never commit `.env` or live credentials.

<details>
<summary><strong>Environment Variables Reference</strong></summary>

| Variable | Default / Example | Purpose |
| :--- | :--- | :--- |
| `LLM_API_KEY` | *(required for Genie chat)* | API key for Gemini, Groq, or OpenRouter (OpenAI-compatible endpoint) |
| `LLM_PROVIDER` / `LLM_MODEL` | `gemini` / `gemini-3.5-flash-lite` | Active tool-calling LLM provider and model |
| `LLM_BASE_URL` | `https://generativelanguage.googleapis.com/v1beta/openai/` | OpenAI-compatible API base URL |
| `DATABASE_URL` | `sqlite+aiosqlite:///./twiggy.db` | Database URI (SQLite locally or `postgresql+asyncpg://...` in production) |
| `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` | *(optional)* | Enables Google OAuth 2.0 sign-in (`GET /api/auth/google/start`) |
| `RESEND_API_KEY` / `RESEND_FROM_EMAIL` | *(optional)* | Sends live 6-digit email OTPs via Resend (blank prints OTPs to console in local dev) |
| `WEATHER_FETCH_ENABLED` | `true` | Enables keyless Open-Meteo lookups for `B4` suggestions (offline fallback always active) |
| `AUTO_SEED_ON_STARTUP` | `false` (`true` in Cloud Run) | Automatically seeds restaurants, dishes, and demo accounts on cold startup |

</details>

### 2. Backend Setup & Seeding

```bash
cd backend

# Create virtual environment and install dependencies
uv venv --python 3.11 && uv pip install -e ".[dev]"
# Standard Python alternative:
# python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"       # macOS / Linux
# python -m venv .venv && .venv/Scripts/pip install -e ".[dev]"    # Windows

# Seed 120 restaurants, 3,000 dishes, dish imagery, and demo accounts
# (On Windows, replace .venv/bin/ with .venv/Scripts/)
.venv/bin/python -m app.db.seed

# Start FastAPI (REST API + /mcp Streamable HTTP + Genie Agent)
.venv/bin/uvicorn app.main:app --reload --port 8000
```

### 3. Frontend Setup

```bash
cd frontend
npm install
npm run dev
# Serves http://localhost:5173 (proxies /api, /mcp, /.well-known, and /health -> http://127.0.0.1:8000)
```

### 4. Optional Docker & Local PostgreSQL

```bash
# Optional local PostgreSQL 16
# Set DATABASE_URL=postgresql+asyncpg://twiggy:twiggy_dev_password@localhost:5432/twiggy
docker compose up -d

# Or run the single-origin production container (serves SPA + REST + /mcp on port 8080)
docker build -t twiggy-genie .
docker run --rm -p 8080:8080 --env-file .env -e AUTO_SEED_ON_STARTUP=true twiggy-genie
```

### Verification and Testing

```bash
# Backend test suite (148 pytest tests) and Ruff linter
# (On Windows, replace .venv/bin/ with .venv/Scripts/)
cd backend
.venv/bin/pytest -v
.venv/bin/ruff check app tests

# Frontend TypeScript check and production bundle
cd ../frontend
npm run build

# Dataset & evaluation harness dry-run (zero LLM tokens)
cd ..
backend/.venv/bin/python evals/eval.py --dry-run

# End-to-end Claude & Cursor MCP OAuth 2.1 + 8-tool verification (against running backend)
backend/.venv/bin/python scripts/verify_mcp_clients.py --base-url http://127.0.0.1:8000
```

### Seeded Demo Accounts

| Account | Email | Password | City | Diet | Allergens | Budget |
| :--- | :--- | :--- | :--- | :-: | :--- | :-: |
| **Aarav (Demo Veg)** | `veg.demo@twiggy.app` | `TwiggyDemo123!` | Bengaluru | `veg` | `["peanut"]` | ₹500 |
| **Meera (Demo Non-Veg)** | `nonveg.demo@twiggy.app` | `TwiggyDemo123!` | Mumbai | `nonveg` | `[]` | ₹800 |

*(Both demo accounts are also available as 1-click sign-in buttons in the Web App login modal and the MCP OAuth 2.1 consent screen.)*

---

## AI Usage Log

| Date | Scope | Tool Used | Verification Performed |
| :--- | :--- | :--- | :--- |
| 2026-12-22 | Monorepo scaffolding, SQLAlchemy schema, dataset seeding, React shell | Antigravity coding assistant | Audited schema & architecture; verified idempotent seeding, `pytest`, and Vite production build |
| 2026-12-23 | M2 ETA parity hardening, M3 Remote MCP Server (`/mcp`), `ClientSession` test suite | Antigravity coding assistant | Verified Haversine ETA math & `mcp` 2.x SDK internals; passed `ruff check`, 69 `pytest` tests, and live TCP MCP smoke test |
| 2026-12-24 | M4 Genie Agent over `/mcp`, `TurnSafetyGate`, G1–G3 SSE streaming & Web UI | Antigravity coding assistant | Verified MCP `ClientSession` bridge, deterministic multi-turn confirmation & `> ₹2,000` gates, SSE streams, `ruff`, `pytest`, and `tsc -b` |
| 2026-12-27 | M6 eval harness (`evals/eval.py`), `AsyncOpenAI` pool reset & fallback recovery, LLM payload compaction, Vercel proxy fixes | Antigravity coding assistant | Verified 88 `pytest` tests, `ruff`, `tsc -b`; ran live 25-intent eval (`96.0%`, `0` violations), confirmed zero leaked tokens in `evals/results.json`, and ran headless browser E2E checks |
| 2026-12-27 | G1–G3 polish & Bonus B1 Voice, B2 Hinglish, B3 Group Orders, B4 Time & Weather (`feature/* → staging → main`) | Antigravity coding assistant | Added 31 tests (119 `pytest` passing covering Hinglish gates/aliases, multi-turn `/mcp`, mocked Open-Meteo cache/fallback, merged group guardrails & SSE); `ruff` & `npm run build` clean |
| 2026-12-27 | Local audit & hardening: cross-city ETA parity, `/api/eval/token` city fallback, numeric Hinglish edits, truncation recovery, WebP imagery | Antigravity coding assistant | Added regression & image tests (130 `pytest` passing), live TCP `/mcp` 8-tool smoke test, browser E2E audit (`0` console/request errors), and post-B1–B4 25-intent eval (`96.0%`, `0` violations) |
| 2026-12-27 | Google OAuth 2.0 (PKCE + JWKS) & proxy origin hardening, Resend SDK Email OTP, Dual-Pipeline Onboarding, MCP OAuth 2.1 + PKCE + DCR, `v1.0.1` release | Antigravity coding assistant | Added OAuth/OTP/Onboarding & MCP OAuth suites (`test_auth_oauth_otp_and_onboarding.py`, `test_mcp_oauth_and_clients.py`), preflight script `verify_google_oauth.py`, verified all **148 passing `pytest` tests** and `verify_mcp_clients.py` |

---

## License

Released under the [MIT License](./LICENSE).
