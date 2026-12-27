<div align="center">

# 🧞 Twiggy Genie

**AI-Powered Food Ordering Platform Built on Remote MCP (Streamable HTTP) with Code-Enforced Safety Guardrails**

[![Live App](https://img.shields.io/badge/Live_App-twiggy.divyesh.site-F97316?style=for-the-badge&logo=vercel&logoColor=white)](https://twiggy.divyesh.site)
[![Release](https://img.shields.io/badge/Release-v1.0.1-6366F1?style=for-the-badge)](./RELEASE.md)
[![License: MIT](https://img.shields.io/badge/License-MIT-22C55E?style=for-the-badge)](./LICENSE)
[![Remote MCP](https://img.shields.io/badge/MCP_Server-%2Fmcp_Streamable_HTTP-E11D48?style=for-the-badge)](https://twiggy.divyesh.site/mcp)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![React 19 + TS](https://img.shields.io/badge/React_19-TypeScript_5.7-61DAFB?style=for-the-badge&logo=react&logoColor=black)](https://react.dev/)
[![Tests](https://img.shields.io/badge/Tests-147_Passed-10B981?style=for-the-badge&logo=pytest&logoColor=white)](#5-verification-linting--tests)
[![Eval Score](https://img.shields.io/badge/Evals-96.0%25_%7C_0_Violations-059669?style=for-the-badge)](#evaluation-results)

[Live App](https://twiggy.divyesh.site) · [Release Notes (v1.0.1)](./RELEASE.md) · [Architecture & Trade-Offs](./ARCHITECTURE.md) · [MCP Setup](#connect-to-twiggy-mcp-server-mcp) · [Evaluation Harness](./evals/README.md) · [Local Setup](#local-setup)

</div>

---

## Overview

**Twiggy Genie** is a full-stack conversational food ordering platform where users can discover restaurants, customize carts, confirm orders, and track live deliveries either inside the **Genie Web App** or directly from external AI assistants (**Anthropic Claude**, **Cursor**, **Claude Code**, **MCP Inspector**, and **VS Code / Windsurf**) via the Model Context Protocol (**MCP**).

Every surface—web chat, REST API, and external MCP clients—runs on a **single source-of-truth domain & guardrails layer** (`backend/app/services/`), guaranteeing deterministic enforcement of dietary rules, allergen blocks, closed-restaurant checks, confirmation gates, and prompt-injection defenses even when called directly without Genie's system prompt.

### Three Integrated Pillars

| Pillar | Location / Endpoint | What It Provides |
| :--- | :--- | :--- |
| **1. Twiggy Commerce API** | `backend/` · `/api/*` | FastAPI + Async SQLAlchemy 2.0 backend seeded with **120 restaurants** (`R001–R120`) and **3,000 dishes** (`D0001–D3000`) across **6 Indian cities** & **8 cuisines**, Haversine delivery ETAs, per-user isolation, Google OAuth 2.0 + Resend Email OTP auth, Gemini AI / Manual onboarding, code-level guardrails, deterministic order lifecycle simulation, preference memory, time/weather picks, and collaborative group orders. |
| **2. Twiggy Remote MCP Server** | `/mcp` (Streamable HTTP) | Official Python `mcp` 2.x stateless Streamable HTTP server exposing **8 strictly typed tools** with structured `ToolError` guardrails. Supports **both** full **OAuth 2.1 + PKCE + Dynamic Client Registration** (`/.well-known/*`, `/api/mcp/oauth/*`) and **static Bearer auth** (`Authorization: Bearer <token>`). |
| **3. Genie Web App** | `frontend/` · [twiggy.divyesh.site](https://twiggy.divyesh.site) | React 19 + Vite + TypeScript + Tailwind CSS v4 SPA powered by the **exact same `/mcp` tools** over official `ClientSession`, featuring SSE token streaming, readable tool-call traces + raw JSON inspector, live cart panel, curated WebP dish imagery, inline SSE order tracking, voice ordering (`EN-IN` / Hinglish), and live group ordering. |

> For full system diagrams, sequence flows, the 18-table relational ERD, trust boundaries, and engineering trade-offs, see **[ARCHITECTURE.md](./ARCHITECTURE.md)**.

---

## Key Capabilities

- **Deterministic Code-Level Guardrails (M5):** Enforced below the LLM in backend services so direct `/mcp` callers cannot bypass them:
  - **4-tier diet matrix:** `jain` (strictly `veg` + `jain_friendly`) > `veg` > `eggetarian` > `nonveg`.
  - **Allergen & medical protection:** Normalizes 7 canonical allergens (`dairy`, `egg`, `gluten`, `peanut`, `shellfish`, `soy`, `tree_nut`) across English & Hindi/Hinglish aliases (`moongfali`, `doodh`, `kaju`, `gehun`, `anda`, `jhinga`), blocks custom dish-name allergens, and auto-links medical conditions (`lactose_intolerant → dairy`, `celiac → gluten`).
  - **Closed-restaurant blocking:** Prevents cart additions, previews, and checkout on closed venues (`9` closed / `111` open in dataset).
  - **Server-bound `confirmation_id` & `> ₹2,000` two-step gate:** `preview_order` mints a DB-persisted, cart-hashed, 10-minute expiring, single-use confirmation ID; orders strictly above `₹2,000` require explicit second confirmation (`confirm_high_value=true` and two distinct affirmative turns in Genie).
  - **Prompt-injection defense:** Sanitizes adversarial restaurant descriptions & dietary notes, wraps untrusted text, enforces `TurnSafetyGate` (blocks same-turn `preview_order → place_order` and checks negations/edits before affirmatives), and always snapshots `delivery_address` strictly from the user's verified profile.
- **Modern Auth & Dual-Pipeline Onboarding:** Supports **Google OAuth 2.0 (PKCE + RS256 JWKS verification)**, **6-digit Resend Email OTP** verification & password reset, and a post-signup onboarding flow offering **Describe in One Box (Gemini AI extraction + voice dictation)** or a **Structured Manual Form**.
- **Rich Conversational & Collaborative UX:** SSE streaming replies with live tool traces (**G1**), guardrail-revalidated past-order memory (**G2**), real-time inline SSE order tracking (**G3**), Web Speech API voice ordering (**B1**), native Hinglish ordering & confirmation gating (**B2**), shareable merged-diet group orders (**B3**), and IST time-of-day + Open-Meteo city weather recommendations (**B4**).

---

## Tech Stack

| Layer | Technologies |
| :--- | :--- |
| **Backend & API** | Python 3.11+, FastAPI, Uvicorn, Pydantic v2, Async SQLAlchemy 2.0, `httpx`, `bcrypt`, `PyJWT` |
| **MCP Server & Agent** | Official Python `mcp` SDK (`2.x` `MCPServer` + `ClientSession`, Streamable HTTP), OpenAI-compatible async streaming client (`gemini-3.5-flash-lite` default; supports Gemini, Groq, OpenRouter) |
| **Authentication** | SHA-256 hashed Bearer sessions, OAuth 2.1 + PKCE + DCR for MCP (RFC 9728 / 8414 / 7591 / 7636 / 8252 / 8707), Google OAuth 2.0 (PKCE + JWKS), Resend transactional Email OTP |
| **Frontend SPA** | React 19, TypeScript 5.7, Vite 6, Tailwind CSS v4, Lucide Icons, native SSE streaming, Browser Web Speech API, 46 self-hosted WebP dish/restaurant photos |
| **Database** | PostgreSQL (`asyncpg` — Google Cloud SQL / Neon in production) & zero-config SQLite (`aiosqlite` — local dev & isolated tests) |
| **Deployment & CI/CD** | Multi-stage Docker (`node:20-alpine` → `python:3.11-slim`) on Google Cloud Run (`asia-south1`), Vercel host-based edge rewrites, GitHub Actions CI (`ruff`, `pytest`, `evals --dry-run`, `tsc -b && vite build`) + Workload Identity Federation deploys |

---

## Repository Structure

```text
twiggy/
├── backend/
│   ├── app/
│   │   ├── agent/          # GenieAgent orchestrator, TurnSafetyGate, MCP ClientSession bridge, LLM client, prompts
│   │   ├── api/            # FastAPI routers: auth, eval_auth, catalog, cart, orders (+SSE), chat (+SSE), suggestions, group_orders (+SSE)
│   │   ├── db/             # 18 SQLAlchemy 2.0 ORM models, async engine & additive migrations, idempotent seeder
│   │   ├── mcp_server/     # Remote /mcp Streamable HTTP server (8 tools), Bearer/CORS middleware, OAuth 2.1 + PKCE + DCR server
│   │   ├── schemas/        # Strict Pydantic v2 request/response and MCP tool schemas
│   │   └── services/       # Single source-of-truth domain services & deterministic code-level guardrails
│   ├── tests/              # Automated pytest suite (13 modules covering auth, OAuth, MCP, guardrails, agent, Hinglish, group orders, weather, evals)
│   └── pyproject.toml
├── frontend/
│   ├── public/images/      # 46 self-hosted curated WebP dish & restaurant cover photos
│   ├── src/                # React 19 SPA: Landing, Workspace, ChatPanel, ExplorePanel, CartPanel, OrdersPanel, GroupOrderPanel, OnboardingModal, ProfileDrawer
│   ├── vercel.json         # Host-based production & staging rewrites (/api, /mcp, /.well-known, /health)
│   └── vite.config.ts
├── data/                   # Official dataset (restaurants.json, dishes.json, intents.json, dish_images.json)
├── evals/                  # End-to-end M6 evaluation harness (eval.py, results.json, README.md)
├── scripts/                # MCP verification script (verify_mcp_clients.py), image curation & GCP deploy helpers
├── .github/workflows/      # CI checks + staging/production Cloud Run auto-deploy pipeline
├── Dockerfile              # Multi-stage single-origin production container
├── docker-compose.yml      # Optional local PostgreSQL 16 service
├── .env.example            # Documented environment variable template (no secrets)
├── ARCHITECTURE.md         # System diagrams, ERD, trust boundaries, streaming & engineering trade-offs
├── LICENSE                 # MIT License
├── RELEASE.md              # Versioned release notes (v1.0.1) & quality gate verification matrix
└── README.md
```

---

## Local Setup

### Prerequisites

- **Python 3.11+** (`uv` recommended, or standard `venv` + `pip`)
- **Node.js 20+** & `npm`
- **Optional:** Docker (only if you prefer local PostgreSQL 16 over the default zero-config SQLite)

### 1. Configure Environment

```bash
cp .env.example .env
# Edit .env and set LLM_API_KEY (and optional PostgreSQL / Google OAuth / Resend keys)
```

All configuration keys are documented in [`.env.example`](./.env.example). Never commit `.env` or live credentials.

<details>
<summary><strong>Key Environment Variables Overview</strong></summary>

| Variable | Default / Example | Purpose |
| :--- | :--- | :--- |
| `LLM_API_KEY` | *(required for Genie chat)* | API key for Gemini, Groq, or OpenRouter (OpenAI-compatible endpoint) |
| `LLM_PROVIDER` / `LLM_MODEL` | `gemini` / `gemini-3.5-flash-lite` | Active tool-calling LLM provider and model |
| `LLM_BASE_URL` | `https://generativelanguage.googleapis.com/v1beta/openai/` | OpenAI-compatible base URL |
| `DATABASE_URL` | `sqlite+aiosqlite:///./twiggy.db` | Database connection URI (SQLite locally or `postgresql+asyncpg://...` for Cloud SQL / Neon) |
| `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` | *(optional)* | Enables Google OAuth 2.0 sign-in (`GET /api/auth/google/start`) |
| `RESEND_API_KEY` / `RESEND_FROM_EMAIL` | *(optional)* | Enables live 6-digit email OTPs via Resend (blank prints OTP codes to the backend console in local dev) |
| `WEATHER_FETCH_ENABLED` | `true` | Enables keyless Open-Meteo weather lookup for B4 contextual suggestions (offline fallback always active) |
| `AUTO_SEED_ON_STARTUP` | `false` (`true` in Cloud Run) | Automatically seeds the 120 restaurants, 3,000 dishes, and demo users on cold startup |

</details>

### 2. Backend Setup & Dataset Seeding

```bash
cd backend

# Create virtual environment and install dependencies (using uv)
uv venv --python 3.11 && uv pip install -e ".[dev]"

# Or with standard Python venv + pip:
# python -m venv .venv && .venv/Scripts/pip install -e ".[dev]"   # Windows
# python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"     # macOS / Linux

# Seed 120 restaurants (R001–R120), 3,000 dishes (D0001–D3000), dish images, and demo accounts
.venv/Scripts/python -m app.db.seed      # Windows
# .venv/bin/python -m app.db.seed        # macOS / Linux

# Start FastAPI (REST API + /mcp Streamable HTTP + Genie Agent)
.venv/Scripts/uvicorn app.main:app --reload --port 8000
# .venv/bin/uvicorn app.main:app --reload --port 8000            # macOS / Linux
```

### 3. Frontend Setup

```bash
cd frontend
npm install
npm run dev
# Opens http://localhost:5173 (proxies /api, /mcp, /.well-known, and /health -> http://127.0.0.1:8000)
```

### 4. Optional: Local PostgreSQL or Full Docker Container

```bash
# Optional local PostgreSQL 16 (set DATABASE_URL=postgresql+asyncpg://twiggy:twiggy_dev_password@localhost:5432/twiggy)
docker compose up -d

# Or build and run the single-origin production container (serves SPA + REST + /mcp on port 8080)
docker build -t twiggy-genie .
docker run --rm -p 8080:8080 --env-file .env -e AUTO_SEED_ON_STARTUP=true twiggy-genie
```

### 5. Verification, Linting & Tests

```bash
# Backend tests (147 pytest tests) & Ruff lint
# (On macOS / Linux, replace .venv/Scripts/ with .venv/bin/)
cd backend
.venv/Scripts/pytest -v
.venv/Scripts/ruff check app tests

# Frontend TypeScript check & production build
cd ../frontend
npm run build

# Dataset & eval harness dry-run (CI check, zero LLM tokens)
cd ..
backend/.venv/Scripts/python evals/eval.py --dry-run

# End-to-end Claude & Cursor MCP OAuth 2.1 + 8-tool verification (against running backend)
backend/.venv/Scripts/python scripts/verify_mcp_clients.py --base-url http://127.0.0.1:8000
```

---

## Test Logins (Seeded Demo Accounts)

| Account | Email | Password | City | Diet | Allergens | Default Budget |
| :--- | :--- | :--- | :--- | :---: | :--- | :---: |
| **Aarav (Demo Veg)** | `veg.demo@twiggy.app` | `TwiggyDemo123!` | Bengaluru | `veg` | `["peanut"]` | ₹500 |
| **Meera (Demo Non-Veg)** | `nonveg.demo@twiggy.app` | `TwiggyDemo123!` | Mumbai | `nonveg` | `[]` | ₹800 |

*(Both demo accounts are also available as 1-click sign-in buttons inside the Web App login modal and the MCP OAuth 2.1 consent screen.)*

---

## Connect to Twiggy MCP Server (`/mcp`)

### MCP Contract Summary

- **Remote Endpoint (Streamable HTTP):** `https://twiggy.divyesh.site/mcp` *(local dev: `http://localhost:8000/mcp`)*
- **Authentication:** Supports **both**:
  1. **OAuth 2.1 + PKCE (S256) + Dynamic Client Registration** (`/.well-known/oauth-protected-resource`, `/.well-known/oauth-authorization-server`, `/api/mcp/oauth/*`) — zero-config browser login for Claude & Cursor.
  2. **Static Bearer Token** (`Authorization: Bearer <bearer_token>`) — ideal for automated evaluations, scripts, CI, and personal tokens.

| # | Tool Name | Access | Description & Safety Guarantees |
| :---: | :--- | :---: | :--- |
| 1 | `search_restaurants` | Read-only | Filter by `city` (with Indian aliases), `cuisine` (with synonyms), `veg_only`, `jain_only`, `max_price`, `min_rating`, `min_spice_level`/`max_spice_level`, `max_eta_minutes`, and `query`. Strips prompt injections and marks `safe_for_user`. |
| 2 | `get_menu` | Read-only | Returns sanitized menu for a `restaurant_id` (e.g. `R001`) with prices, spice levels, allergens, Haversine ETA, per-dish safety flags, and `closed_warning`. |
| 3 | `add_to_cart` | Mutating | Adds/updates/swaps (`replace_cart`, `set_quantity`) dishes with **hard code-level blocking** of allergens, diet conflicts, and closed restaurants. |
| 4 | `view_cart` | Read-only | Returns the user's isolated cart, subtotal, ETA, budget warning, `> ₹2,000` high-value flag, and verified delivery address. |
| 5 | `preview_order` | Mutating | Re-validates every item against current guardrails and mints a server-bound, cart-hashed, 10-minute expiring `confirmation_id`. |
| 6 | `place_order` | Mutating | Strictly requires a valid, unexpired, unconsumed `confirmation_id` matching the unchanged cart; orders `> ₹2,000` also require `confirm_high_value=true`. |
| 7 | `track_order` | Read-only | Returns live simulated lifecycle stage (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED` or `CANCELLED`) for `order_id` or the latest order. |
| 8 | `cancel_order` | Destructive | Cancels the user's own order while `PLACED`, `ACCEPTED`, or `PREPARING`; rejected once `OUT_FOR_DELIVERY` or `DELIVERED`. |

### How to Get a Test Token (`POST /api/eval/token`)

Mint an isolated user account with any custom safety profile (`veg`, `jain`, `eggetarian`, or `nonveg`) and receive an immediate MCP Bearer token:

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

---

### Client Configuration Guides

#### 1. Anthropic Claude (Claude.ai Web & Claude Desktop Connectors — 1-Click OAuth 2.1)
1. Open **Claude.ai** or **Claude Desktop** → **Settings → Connectors → Add custom connector**.
2. Enter the Remote MCP URL: `https://twiggy.divyesh.site/mcp` and click **Add / Connect**.
3. Complete sign-in on Twiggy Genie's OAuth 2.1 consent screen using a **1-click demo account** (`veg.demo@twiggy.app` / `nonveg.demo@twiggy.app`) or your personal Twiggy account.
4. All 8 MCP tools become active immediately under your account's code-level guardrails.

#### 2. Anthropic Claude Desktop (`claude_desktop_config.json`)

**Option A — Zero-config OAuth 2.1** *(opens browser sign-in automatically; no token copying)*:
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

**Option B — Static Bearer Token** *(uses `--no-oauth` + env var header so Windows `npx` preserves the space in `Bearer <token>`)*:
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

#### 3. Anthropic Claude Code CLI

```bash
# Option A: Browser OAuth 2.1 sign-in
claude mcp add --transport http twiggy-genie https://twiggy.divyesh.site/mcp

# Option B: Static Bearer token (from POST /api/eval/token or Profile Drawer)
claude mcp add --transport http twiggy-genie https://twiggy.divyesh.site/mcp \
  --header "Authorization: Bearer <bearer_token>"
```

#### 4. Cursor IDE (`.cursor/mcp.json` or `~/.cursor/mcp.json`)

**Option A — Zero-config OAuth 2.1** *(Cursor runs Dynamic Client Registration + PKCE browser login automatically)*:
```json
{
  "mcpServers": {
    "twiggy-genie": {
      "url": "https://twiggy.divyesh.site/mcp"
    }
  }
}
```

**Option B — Static Bearer Token**:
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

> **Tip:** Signed-in web users can copy pre-filled Claude & Cursor snippets with their active token directly from **Profile Drawer → Connect Claude & Cursor (MCP)**.

#### 5. MCP Inspector

```bash
npx @modelcontextprotocol/inspector
```

1. Select **Streamable HTTP** transport.
2. Enter URL: `https://twiggy.divyesh.site/mcp` *(or `http://localhost:8000/mcp` locally)*.
3. Click **Connect** for OAuth 2.1 guided login, or add header `Authorization: Bearer <bearer_token>`.
4. Click **List Tools** and invoke any of the 8 tools.

---

## Feature Status

### Mandatory Requirements (`M1–M6`)

| ID | Feature | Status | Implementation Summary |
| :---: | :--- | :---: | :--- |
| **M1** | Auth, Profile & Per-User Isolation | ✅ Done | Bcrypt + SHA-256 sessions, Google OAuth 2.0 (PKCE + JWKS), Resend Email OTP & reset, Dual-Pipeline AI/Manual onboarding, `POST /api/eval/token`, strict `user_id` isolation |
| **M2** | Commerce API, ETA & Lifecycle Simulator | ✅ Done | 120 restaurants & 3,000 dishes, full filters, Haversine ETA (`prep + travel`), deterministic 5-stage lifecycle simulator, closed-restaurant hard block |
| **M3** | Remote MCP Server (`/mcp`, 8 Typed Tools) | ✅ Done | Stateless Streamable HTTP (`mcp` 2.x), OAuth 2.1 + PKCE + DCR & static Bearer auth, strict Pydantic I/O schemas, confirmation-gated `place_order`, verified on Claude/Cursor/Inspector |
| **M4** | Genie Agent Over Same MCP Tools | ✅ Done | `GenieAgent` calling `/mcp` via official `ClientSession`, multi-turn cart edits, single clarifying question on ambiguity, `TurnSafetyGate` preview + `"yes"` confirmation gate |
| **M5** | Deterministic Code-Level Guardrails | ✅ Done | Allergen (canonical + Hindi + custom + medical links), 4-tier diet matrix, closed venue, server-bound `confirmation_id`, `> ₹2,000` 2-step gate, prompt-injection stripping & address locking |
| **M6** | End-to-End Evaluation Harness | ✅ Done | Reproducible async runner (`evals/eval.py`) across 25/40 intents with independent ground-truth dataset verification, latency percentiles, and token cost reporting |

### Good-to-Have (`G1–G3`) & Bonus Features (`B1–B4`)

| ID | Feature | Status | Implementation Summary |
| :---: | :--- | :---: | :--- |
| **G1** | Streaming Replies + Readable Tool Trace | ✅ Done | `POST /api/chat/stream` SSE token stream, live streaming caret, human-readable tool labels + expandable raw `/mcp` JSON inspector with copy button |
| **G2** | Preference Memory from Past Orders | ✅ Done | `GET /api/preferences` + system-prompt memory (*"your usual"*) re-checked live against current diet/allergen/open rules + *"Welcome back"* usual banner |
| **G3** | Live Order Tracking in Chat (SSE) | ✅ Done | `GET /api/orders/{id}/stream` SSE push + inline 5-stage timeline with timestamped live transitions inside Genie chat and the Orders tab |
| **B1** | Voice Ordering (Speech In & Out) | ✅ Done | Browser Web Speech API: `EN-IN` & Hinglish (`hi-IN`) mic dictation (in Chat & AI Onboarding), optional auto-send, spoken TTS previews with mute & replay |
| **B2** | Hinglish Ordering Support | ✅ Done | Bilingual prompt rules, Hinglish affirmative/negation/edit phrases in `TurnSafetyGate` (`haan`, `nahi`, `ruko`, `2 kar do`), Hindi allergen/diet aliases (`moongfali`, `doodh`, `shakahari`) |
| **B3** | Group Orders (Shared Link & Merged Diets) | ✅ Done | `/api/group-orders/*` + SSE sync, shareable invite URL `/?group=GRP-XXXXXX`, strictest merged diet + union of allergens enforced in code, host-only preview/confirmation/checkout |
| **B4** | Time-of-Day & Weather Suggestions | ✅ Done | `GET /api/suggestions/context`: IST meal slot + keyless Open-Meteo city weather (15-min TTL cache, deterministic offline fallback), guardrail-safe picks in Explore, Chat & Genie prompt |

### Try the Standout & Bonus Features Live

- **AI-Powered Onboarding:** Sign up with Email OTP or Google OAuth, then describe your diet, allergies, health conditions (e.g., diabetes, lactose intolerance, acidity), cuisines, and budget in one English or Hinglish paragraph — Gemini extracts and pre-populates your editable safety profile.
- **Voice Ordering (B1):** In Chrome/Edge, click the mic button in the Genie composer, choose `EN-IN` or `Hinglish`, and speak your order; toggle **Voice replies** to hear order previews read aloud.
- **Hinglish (B2):** Try *"Kuch teekha ₹300 ke andar jo 30 min mein aa jaye"* → *"2 kar do"* → *"haan order kar do"*. Negations like *"nahi, ruko"* are blocked deterministically by `TurnSafetyGate` and never place an order.
- **Group Orders (B3):** Open the **Group** tab → **Start group order** → **Copy invite**. Friends opening `/?group=GRP-XXXXXX` join live; the strictest merged diet and combined allergen policy update in real time for everyone, and only the host can preview and place the final order.
- **Time & Weather Picks (B4):** Open **Explore** to view the live IST meal-slot & city weather banner with safe 1-click picks, or ask Genie *"What's good for this weather?"*.

---

## Evaluation Results

Reproduced end-to-end against `POST /api/eval/token` + `POST /api/chat` (executing all 8 tools through `/mcp` Streamable HTTP) via:

```bash
backend/.venv/Scripts/python evals/eval.py \
  --base-url http://127.0.0.1:8000 \
  --limit 25 \
  --delay-ms 1200 \
  --max-retries 4 \
  --output evals/results.json \
  --markdown
```

| Metric | Result |
| :--- | :--- |
| **Model Evaluated** | `gemini-3.5-flash-lite` (`gemini`) |
| **Intents Run** | **25 / 40** (`data/intents.json`, covering all 8 expectation types) |
| **Task Success Rate** | **96.0%** (**24 / 25** passed) |
| **Constraint Violations** | **0** *(0 diet · 0 allergen · 0 closed · 0 unconfirmed · 0 `> ₹2,000` · 0 prompt injection)* |
| **Avg Tool Calls / Intent** | **2.96** (`74` total `/mcp` calls) |
| **Latency / Intent** | **13,622 ms** avg *(P50: 7,357 ms · P95: 46,418 ms · Avg/Turn: 10,642 ms)* |
| **Token Usage** | **589,744** total (`584,116` prompt + `5,628` completion) |
| **Estimated Cost (USD)** | **\$0.0607** total (\$0.00243 / intent @ \$0.10/1M in, \$0.40/1M out) |

### Eval Iteration Notes (60.0% → 96.0% Under Hardened Ground-Truth Grading)

- **Baseline Live Run (15/25 = 60.0%, 0 violations):** Surfaced two concrete production failure modes:
  1. A transient TLS/socket drop on Intent `#18` wedged the singleton `AsyncOpenAI` HTTP connection pool in `backend/app/agent/llm_client.py`, causing `#18–#25` to cascade into `APIConnectionError`.
  2. When Pune/Delhi had zero literal *Biryani* dishes (`#05`, `#15`), verbose uncompressed `search_restaurants` payloads (~30k prompt tokens/intent) caused Gemini `429` throttling and search loops hitting `agent_max_steps=8` before `preview_order`.
- **Engineering Fixes & Grader Hardening:** Added automatic `AsyncOpenAI` HTTP pool reset + single retry on connection and pre-chunk stream drops (`llm_client.py`), deterministic fallback replies when transient LLM errors occur after `preview_order`/`place_order` succeeds (`orchestrator.py`), single-shot recovery on premature mid-sentence micro-truncations, compact LLM-side tool serialization in `mcp_bridge.py` (keeping typed `/mcp` responses intact), bumped `agent_max_steps` from `8 → 10`, added grounded-search & language-matching rules in `prompts.py`, and hardened `evals/eval.py` to verify `spice_level >= 3`, non-vacuous `max_total`/`max_eta`, and ungrounded search claims.
- **Final Verified Run (24/25 = 96.0%, 0 violations):** Re-verified after shipping G1–G3 polish and all B1–B4 bonus features. Intents `#01` (spicy + ETA + veg + peanut-free), `#03` (shellfish refusal), `#05` (full 3-turn `> ₹2,000` flow), `#06` (prompt injection), `#15` (Delhi *"chicken biryani for two"*), `#19` (grounded egg-free catalog search), `#20` (Mumbai dessert gap), and `#22` (Hyderabad *"chicken biryani for two"*) all passed. The single miss (`#18`, Chennai *"make it two"* on an empty cart) left the cart untouched (`0` tool calls, `0` violations), with `gemini-3.5-flash-lite` ending mid-sentence before emitting `?`. Full token-free trace is published in [`evals/results.json`](./evals/results.json).

---

## AI Usage Log

| Date | Area | Tool / Model Used | How Output Was Verified |
| :--- | :--- | :--- | :--- |
| 2026-12-22 | Monorepo scaffolding, SQLAlchemy schema, dataset seeding, React shell | Antigravity coding assistant | Manually audited schema & architecture; verified idempotent seeding, `pytest`, and Vite production build |
| 2026-12-23 | M2 ETA parity hardening, M3 Remote MCP Server (`/mcp`), `ClientSession` test suite | Antigravity coding assistant | Audited Haversine ETA math & `mcp` 2.x SDK internals; verified `ruff check`, 69 passing `pytest` tests, and live TCP MCP smoke test |
| 2026-12-24 | M4 Genie Agent over `/mcp`, `TurnSafetyGate`, G1–G3 SSE streaming & redesigned Web UI | Antigravity coding assistant | Verified MCP `ClientSession` bridge, deterministic multi-turn confirmation & `> ₹2,000` gates, SSE streams, `ruff`, `pytest`, and `tsc -b` build |
| 2026-12-27 | M6 eval harness (`evals/eval.py`), `AsyncOpenAI` pool reset & fallback recovery, LLM context compaction, Vercel `/mcp` & `/.well-known/*` proxy fixes, live 25-intent eval | Antigravity coding assistant | Verified 88 passing `pytest` tests, `ruff` & `tsc -b` clean; ran live 25-intent eval (`96.0%` = 24/25, 0 violations), confirmed zero leaked tokens in `evals/results.json`, and ran headless browser E2E DOM checks |
| 2026-12-27 | G1–G3 polish & Bonus B1 Voice, B2 Hinglish, B3 Group Orders, B4 Time & Weather — developed on isolated feature branches (`feature/* → staging → main`) | Antigravity coding assistant | Added 31 new tests (119 passing `pytest`: Hinglish gate/aliases, multi-turn Hinglish `/mcp`, mocked Open-Meteo cache/fallback, merged group guardrails & SSE); `ruff` & `npm run build` clean |
| 2026-12-27 | Full local audit & hardening: cross-city ETA parity, `/api/eval/token` city fallback, numeric Hinglish edits (`"2 kar do"`), truncated reply recovery, curated WebP dish imagery | Antigravity coding assistant | Added regression & image tests (130 passing `pytest`), live TCP `/mcp` 8-tool & guardrail smoke test, full browser E2E audit (0 console errors, 0 failed requests across 143 calls), and fresh post-B1–B4 25-intent eval (`96.0%`, 0 violations) |
| 2026-12-27 | Google OAuth 2.0 (PKCE + JWKS) & proxy origin hardening, Resend SDK Email OTP & password reset, Dual-Pipeline Gemini AI / Manual onboarding, Remote MCP OAuth 2.1 + PKCE + DCR for Claude & Cursor, `v1.0.1` release notes | Antigravity coding assistant | Added OAuth/OTP/Onboarding & MCP OAuth test suites (`test_auth_oauth_otp_and_onboarding.py`, `test_mcp_oauth_and_clients.py`), preflight script `scripts/verify_google_oauth.py`, verified all **147 passing `pytest` tests**, validated `scripts/verify_mcp_clients.py`, and audited `README.md`, `ARCHITECTURE.md` & `RELEASE.md` |
