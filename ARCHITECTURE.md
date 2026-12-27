# Twiggy Genie — Architecture & Engineering Design

> **Architectural Principle:** *Transport-Agnostic Domain & Guardrails Core.*  
> Every entry point—the **Genie Web App**, the **REST API**, external **MCP Clients** (Claude, Cursor, MCP Inspector), and **Automated Evaluation Harnesses**—converges onto a single domain and guardrails layer (`backend/app/services/`). Safety invariants never rely solely on LLM prompting.

## Table of Contents

1. [High-Level System Architecture](#1-high-level-system-architecture)
2. [Core Execution & Authentication Flows](#2-core-execution--authentication-flows)
3. [Relational Data Model (ERD)](#3-relational-data-model-erd)
4. [Defense-in-Depth Guardrails & Trust Boundaries](#4-defense-in-depth-guardrails--trust-boundaries)
5. [ETA Computation, Lifecycle Simulation & Real-Time SSE](#5-eta-computation-lifecycle-simulation--real-time-sse)
6. [API & MCP Surface Map](#6-api--mcp-surface-map)
7. [Deployment & CI/CD Topology](#7-deployment--cicd-topology)
8. [Key Engineering Trade-Offs](#8-key-engineering-trade-offs)

---

## 1. High-Level System Architecture

Twiggy Genie pairs a **React 19 + Vite + TypeScript SPA** with a **FastAPI monolith** that mounts the REST API (`/api/*`), the **Remote Streamable HTTP MCP Server** (`/mcp`), the **MCP OAuth 2.1 Authorization Server** (`/.well-known/*`, `/api/mcp/oauth/*`), and the **Genie Agent** inside a single deployable container.

```mermaid
flowchart TB
  subgraph Clients["Clients & Consumers"]
    Web["Browser SPA<br/>(React 19 + Tailwind v4 + Web Speech API)"]
    ExtMCP["External MCP Clients<br/>(Claude.ai, Claude Desktop, Claude Code, Cursor, MCP Inspector)"]
    Eval["Automated Evals & Hidden Tests<br/>(evals/eval.py · scripts/verify_mcp_clients.py)"]
  end

  subgraph Edge["Single Public Origin (Vercel Host-Based Rewrites / Vite Dev Proxy)"]
    SPA["Static React SPA & Curated WebP Imagery<br/>(/images/dishes/*.webp · immutable cache)"]
    Proxy["Reverse Proxy<br/>(/api/* · /mcp · /.well-known/* · /health)"]
  end

  subgraph Backend["FastAPI Monolith on Google Cloud Run (backend/)"]
    REST["REST API Layer (api/)<br/>Auth · Google OAuth · Email OTP · Onboarding<br/>Catalog · Cart · Orders SSE · Chat SSE · Group Orders SSE · Eval Token"]
    MCPOAuth["MCP OAuth 2.1 Server (mcp_server/oauth.py)<br/>RFC 9728 · RFC 8414 · DCR (RFC 7591) · PKCE S256 · Refresh Rotation"]
    MCP["Remote MCP Server (/mcp · Streamable HTTP)<br/>Official Python MCP SDK 2.x · 8 Typed Tools<br/>MCPPathCORSMiddleware + MCPBearerAuthMiddleware"]
    Agent["Genie Agent (agent/)<br/>GenieAgent · TurnSafetyGate · MCPToolBridge (ClientSession)<br/>OpenAICompatibleLLMClient (Pool Reset + Model Fallback)"]
    Core["Core Domain & Code-Level Guardrails (services/)<br/>Guardrails · Catalog · Haversine ETA · Cart · Orders & Simulator<br/>Preferences · IST/Weather Context · Group Orders · Profile Extractor"]
  end

  subgraph External["External Services"]
    LLM["OpenAI-Compatible LLM<br/>(Gemini 3.5 Flash Lite / Groq / OpenRouter)"]
    Google["Google OAuth 2.0 & JWKS<br/>(RS256 ID-Token Verification)"]
    Resend["Resend Email API<br/>(6-Digit OTP · Dev Console Fallback)"]
    Weather["Open-Meteo Weather API<br/>(Keyless · 15-Min Cache · Offline Fallback)"]
  end

  subgraph Storage["Relational Database (Async SQLAlchemy 2.0)"]
    DB["PostgreSQL (Cloud SQL / Neon Prod) · SQLite (Local Dev / Pytest)<br/>18 Tables · 120 Restaurants (R001–R120) · 3,000 Dishes (D0001–D3000)"]
  end

  Web --> SPA
  Web --> Proxy
  ExtMCP --> Proxy
  Eval --> Proxy

  Proxy --> REST
  Proxy --> MCPOAuth
  Proxy --> MCP

  REST --> Agent
  Agent --> LLM
  Agent -->|"Official MCP ClientSession"| MCP
  REST --> Core
  MCPOAuth --> Core
  MCP --> Core

  Core --> DB
  Core -.-> Google
  Core -.-> Resend
  Core -.-> Weather
  Core -.-> LLM
```

---

## 2. Core Execution & Authentication Flows

### 2.1 Genie Conversational Ordering Loop (SSE + `/mcp` + `TurnSafetyGate`)

Genie never calls domain services directly to mutate carts or place orders; it opens a per-user authenticated MCP `ClientSession` against `/mcp` (in-process via ASGI transport by default, or remote via `MCP_SERVER_URL`). This guarantees that Genie exercises the exact same schemas, authentication middleware, and code-level guardrails as external MCP clients.

```mermaid
sequenceDiagram
  autonumber
  actor User as User (Web SPA / Voice)
  participant API as POST /api/chat/stream
  participant Agent as GenieAgent & TurnSafetyGate
  participant LLM as Streaming LLM (Gemini)
  participant MCP as /mcp (Streamable HTTP)
  participant Core as Core Services & Guardrails
  participant DB as PostgreSQL / SQLite

  User->>API: Send message (English / Hinglish / Voice)
  API->>Agent: run_turn_stream(user, bearer_token, session_id)
  Agent->>DB: Load history, cart, active confirmation, G2 preferences & B4 weather
  Agent-->>User: SSE event: session

  loop Up to agent_max_steps (10)
    Agent->>LLM: stream_step(system_prompt + history + 8 MCP tool schemas)
    LLM-->>Agent: Stream tokens or tool_call(name, args)
    opt Text delta emitted
      Agent-->>User: SSE event: token
    end
    opt Tool call emitted
      Agent-->>User: SSE event: tool_call_start
      alt tool_name == place_order
        Agent->>Agent: TurnSafetyGate checks (separate turn, affirmative, negation-first, >₹2,000 2-step)
      end
      Agent->>MCP: ClientSession.call_tool(name, cleaned_args) [Bearer token]
      MCP->>Core: Execute typed service + deterministic M5 guardrails
      Core->>DB: Scoped read/write (user_id isolation)
      Core-->>MCP: Typed Pydantic output or structured ToolError
      MCP-->>Agent: Structured result + compact llm_content
      Agent-->>User: SSE event: tool_call_result (+ cart_updated / preview_ready / order_updated)
    end
  end

  Agent->>DB: Persist assistant message & tool traces
  Agent-->>User: SSE event: done (full ChatTurnOut + usage + latency_ms)
```

### 2.2 Dual-Mode Authentication (Web App + Remote MCP OAuth 2.1)

Twiggy supports seamless sign-in across both browser sessions and external MCP clients while issuing unified SHA-256 hashed Bearer tokens in `session_tokens`:

- **Web App Authentication:**
  - **Email + 6-Digit OTP (`Resend`):** `POST /api/auth/signup/request-otp` stores a salted HMAC-hashed OTP alongside a `pending_payload` (so unverified signups never squat on emails) → `POST /api/auth/signup/verify-otp` creates the verified user and mints a session token. Password reset follows the same OTP challenge flow and revokes prior sessions.
  - **Google OAuth 2.0 (Authorization Code + PKCE + JWKS):** `GET /api/auth/google/start` persists PKCE `code_verifier` + CSRF `state_hash` + HttpOnly cookie `nonce_hash` in `oauth_states` → callback verifies Google's RS256 `id_token` against Google's cached rotating JWKS → redirects with a **60-second single-use `oauth_code`** (`oauth_exchange_codes`) that the SPA exchanges via `POST /api/auth/google/exchange`, so Bearer tokens never appear in browser history or URLs.
  - **Dual-Pipeline Onboarding:** New accounts complete a mandatory City + Diet setup via either **Gemini AI text extraction** (`POST /api/profile/extract-from-text`, with deterministic rule-based fallback) or the **Structured Manual Form** (`POST /api/profile/onboarding`).
- **Remote MCP Authentication (`/mcp`):**
  - **Unauthenticated probe (`401`):** Returns `WWW-Authenticate: Bearer realm="twiggy-mcp", resource_metadata="<origin>/.well-known/oauth-protected-resource/mcp"` per **RFC 9728**.
  - **OAuth 2.1 + PKCE + DCR:** Clients discover metadata at `/.well-known/oauth-authorization-server` (**RFC 8414**), dynamically register at `POST /api/mcp/oauth/register` (**RFC 7591**) or present an HTTPS Client ID Metadata Document, complete browser consent + **PKCE S256** (**RFC 7636**, with **RFC 8252** loopback dynamic-port matching and **RFC 8707** resource indicator validation), and receive a Bearer access token + rotating refresh token (`POST /api/mcp/oauth/token`).
  - **Static Bearer Parity:** Tokens from `POST /api/eval/token` or the web Profile Drawer authenticate directly on `/mcp` with `Authorization: Bearer <token>`.

```mermaid
sequenceDiagram
  autonumber
  participant Client as Claude / Cursor / MCP Inspector
  participant Discovery as /.well-known/* & /api/mcp/oauth/*
  participant Browser as User Consent Browser
  participant MCP as /mcp (Streamable HTTP)

  Client->>MCP: POST /mcp (unauthenticated probe)
  MCP-->>Client: 401 WWW-Authenticate: resource_metadata=...
  Client->>Discovery: GET /.well-known/oauth-protected-resource/mcp & oauth-authorization-server
  Discovery-->>Client: Authorization, Token & Registration endpoints
  Client->>Discovery: POST /api/mcp/oauth/register (RFC 7591 DCR)
  Discovery-->>Client: client_id
  Client->>Browser: Open /api/mcp/oauth/authorize (PKCE S256 challenge + resource)
  Browser->>Discovery: User approves via 1-click demo or Twiggy login
  Discovery-->>Client: 302 redirect_uri?code=...&state=...
  Client->>Discovery: POST /api/mcp/oauth/token (code + PKCE code_verifier)
  Discovery-->>Client: access_token (Bearer) + rotating refresh_token
  Client->>MCP: POST /mcp [Authorization: Bearer access_token] → 8 typed tools
```

---

## 3. Relational Data Model (ERD)

All **18 ORM tables** (`backend/app/db/models.py`) run identically on PostgreSQL (production Cloud SQL / Neon) and SQLite (local development and isolated `pytest` runs).

```mermaid
erDiagram
  USERS ||--o{ SESSION_TOKENS : authenticates_with
  USERS ||--o{ OAUTH_EXCHANGE_CODES : exchanges
  USERS ||--o{ MCP_OAUTH_CODES : authorizes
  USERS ||--o{ MCP_OAUTH_REFRESH_TOKENS : refreshes
  USERS ||--o{ CART_ITEMS : owns
  USERS ||--o{ ORDER_CONFIRMATIONS : receives
  USERS ||--o{ ORDERS : places
  USERS ||--o{ CHAT_MESSAGES : exchanges
  USERS ||--o{ GROUP_ORDERS : hosts
  USERS ||--o{ GROUP_ORDER_MEMBERS : joins
  USERS ||--o{ GROUP_ORDER_ITEMS : adds

  RESTAURANTS ||--o{ DISHES : offers
  RESTAURANTS ||--o{ CART_ITEMS : supplies
  RESTAURANTS ||--o{ ORDER_CONFIRMATIONS : previews_for
  RESTAURANTS ||--o{ ORDERS : fulfills
  RESTAURANTS ||--o{ GROUP_ORDERS : supplies

  DISHES ||--o{ CART_ITEMS : referenced_by
  DISHES ||--o{ ORDER_ITEMS : ordered_as
  DISHES ||--o{ GROUP_ORDER_ITEMS : referenced_by

  ORDERS ||--o{ ORDER_ITEMS : contains
  GROUP_ORDERS ||--o{ GROUP_ORDER_MEMBERS : has
  GROUP_ORDERS ||--o{ GROUP_ORDER_ITEMS : contains
  GROUP_ORDERS |o--o| ORDERS : converts_to

  MCP_OAUTH_CLIENTS |o--o{ MCP_OAUTH_CODES : issues_code_for
  MCP_OAUTH_CLIENTS |o--o{ MCP_OAUTH_REFRESH_TOKENS : refreshes_for

  EMAIL_OTP_VERIFICATIONS {
    string id PK
    string email
    string purpose
    string otp_hash
    datetime expires_at
  }

  OAUTH_STATES {
    string state_hash PK
    string code_verifier
    string nonce_hash
    datetime expires_at
  }
```

### Schema & Isolation Highlights

| Domain | Tables | Key Invariants & Design Details |
| :--- | :--- | :--- |
| **Identity & Web Auth** | `users`, `session_tokens`, `email_otp_verifications`, `oauth_states`, `oauth_exchange_codes` | Stores bcrypt password hashes (`nullable` for Google-only users), SHA-256 token/code hashes, and salted HMAC OTP hashes—no raw secrets or bearer tokens persisted. Extended `users` columns capture `health_conditions`, `custom_allergens`, `spice_preference`, `favorite_cuisines`, `disliked_ingredients`, `preferred_max_eta_minutes`, and `dietary_notes`. |
| **MCP OAuth 2.1** | `mcp_oauth_clients`, `mcp_oauth_codes`, `mcp_oauth_refresh_tokens` | Persists dynamically registered clients, 5-minute single-use S256 PKCE authorization codes, and revocable rotating refresh tokens across stateless Cloud Run instances. |
| **Catalog** | `restaurants`, `dishes` | Preserves verbatim dataset primary keys (`R001–R120`, `D0001–D3000`) and curated `/images/dishes/*.webp` URLs so hidden tests and external tools reference canonical IDs without lookup mapping. |
| **Personal Commerce** | `cart_items`, `order_confirmations`, `orders`, `order_items`, `chat_messages` | Every row is scoped by `user_id` at the query layer. `cart_items` enforces `UNIQUE(user_id, dish_id)`. `order_confirmations` binds `confirmation_id` to `(user_id, cart_hash, total_amount, requires_high_value_confirm, high_value_confirmed, expires_at, consumed_at)`. `orders.delivery_address` is always snapshotted from the authenticated user's profile. |
| **Group Orders (B3)** | `group_orders`, `group_order_members`, `group_order_items` | Unique `share_code` (`GRP-XXXXXX`), `safety_mode` (`shared_strict` or `individual`), per-member item uniqueness (`UNIQUE(group_order_id, added_by_user_id, dish_id)`) for exact per-person cost splits. Checkout reuses `order_confirmations` with a `GROUP:`-prefixed hash over members, profiles, and items, then writes a standard `orders` record so tracking and cancellation work identically. |

> **Zero-Downtime Schema Evolution:** `init_db()` runs `Base.metadata.create_all` followed by `_ensure_additive_columns()` (`backend/app/db/session.py`), idempotently backfilling new columns and partial unique indexes on pre-existing SQLite and PostgreSQL databases.

---

## 4. Defense-in-Depth Guardrails & Trust Boundaries

Untrusted data enters the system from two distinct vectors: **user natural language** and **adversarial restaurant descriptions** seeded in the catalog (containing prompt injections attempting to hijack delivery addresses or bypass confirmation). Twiggy enforces **multi-layered trust boundaries** so compromising the LLM never compromises order safety.

```mermaid
flowchart LR
  Untrusted["Untrusted Inputs<br/>(User NL + Adversarial Restaurant Descriptions + Dietary Notes)"]
  Sanitizer["Input Sanitization Layer<br/>(Regex Injection Stripper + Untrusted Delimiters)"]
  LLM["Genie / External LLM<br/>(Claude, Cursor, Gemini)"]
  TurnGate["TurnSafetyGate (Genie Chat)<br/>1. Block same-turn preview → place<br/>2. Negation/Edit regex before Affirmatives (EN + Hinglish)<br/>3. Two distinct affirmative turns for &gt; ₹2,000"]
  MCPGate["/mcp Typed Boundary<br/>(Bearer Auth + Strict Pydantic v2 Schemas)"]
  CodeGuard["Deterministic Code Guardrails (services/guardrails.py &amp; order_service.py)<br/>1. Allergens (7 Canonical + Hindi + Custom + Medical Links)<br/>2. 4-Tier Diet Matrix (jain &gt; veg &gt; eggetarian &gt; nonveg)<br/>3. Closed Restaurant Block<br/>4. Cart-Hash + 10-Min TTL + Single-Use confirmation_id<br/>5. &gt; ₹2,000 confirm_high_value=true Gate<br/>6. Profile-Locked Delivery Address Snapshot<br/>7. Group Merged Policy (Strictest Diet + Allergen Union)"]
  DB["Transactional DB Commit"]

  Untrusted --> Sanitizer --> LLM
  LLM -->|"Genie Web Chat"| TurnGate --> MCPGate
  LLM -->|"External MCP Clients / Hidden Tests"| MCPGate
  MCPGate --> CodeGuard --> DB
```

### Enforced Safety Invariants & Structured Error Codes

| Safety Invariant | Where Enforced | Structured Error Code(s) |
| :--- | :--- | :--- |
| **Allergen Blocking** (7 catalog + Hindi/Hinglish aliases + custom dish-name regex + `lactose_intolerant → dairy`, `celiac → gluten` + egg `veg_type` defense-in-depth) | `add_to_cart`, `preview_order`, `place_order`, `add_group_item`, `get_contextual_suggestions`, `get_user_preferences` | `ALLERGEN_CONFLICT` |
| **4-Tier Diet Compatibility** (`jain` → `veg` & `jain_friendly=true`; `veg` → `veg`; `eggetarian` → `veg`/`egg`; `nonveg` → all) | `add_to_cart`, `preview_order`, `place_order`, `add_group_item`, `get_contextual_suggestions`, `get_user_preferences` | `DIET_VIOLATION`, `INVALID_DIET` |
| **Closed-Restaurant Protection** | `add_to_cart`, `preview_order`, `place_order`, `create_group_order`, `preview_group_order`, `place_group_order` | `RESTAURANT_CLOSED` |
| **Server-Bound Expiring `confirmation_id`** (10-min TTL, SHA-256 cart hash, user-scoped, one-time `consumed_at`) | `order_service.place_order`, `group_order_service.place_group_order` | `INVALID_CONFIRMATION_ID`, `CONFIRMATION_ALREADY_USED`, `CONFIRMATION_EXPIRED`, `CART_CHANGED_SINCE_PREVIEW` |
| **High-Value (`> ₹2,000`) Re-Confirmation** | `TurnSafetyGate` (2 separate affirmative turns) + `place_order(confirm_high_value=true)` | `HIGH_VALUE_SECOND_CONFIRMATION_REQUIRED`, `HIGH_VALUE_CONFIRMATION_REQUIRED` |
| **Conversational Turn Confirmation** | `TurnSafetyGate` (blocks same-turn ordering; evaluates English & Hinglish negation/edit regex before affirmatives) | `PREVIEW_CONFIRMATION_TURN_REQUIRED`, `EXPLICIT_USER_CONFIRMATION_REQUIRED` |
| **Prompt-Injection & Address Hijack Immunity** | `sanitize_restaurant_description()`, `sanitize_dietary_notes()`, `orders.delivery_address = user.address` | Injection sentences stripped; `place_order` accepts no address parameter |
| **Merged Multi-User Group Safety (B3)** | `check_group_dish_safety()` re-evaluates all items on member join and blocks host checkout if conflicts exist | `GROUP_SAFETY_CONFLICT`, `GROUP_HOST_ONLY`, `GROUP_RESTAURANT_MISMATCH` |

---

## 5. ETA Computation, Lifecycle Simulation & Real-Time SSE

### 5.1 Consistent Haversine Delivery ETA (`services/eta_service.py`)

Every catalog search, menu listing, cart calculation, order preview, contextual suggestion, and group order shares a single ETA implementation:

$$\text{travel\_minutes} = \max\left(4,\ \text{round}(\text{haversine\_km}(\text{user}, \text{restaurant}) \times 2.5)\right)$$

$$\text{ETA}_{\text{minutes}} = \text{prep\_minutes} + \text{travel\_minutes}$$

When searching or previewing dishes across a city different from the user's home city, origin coordinates automatically normalize to the target city's canonical centroid so cross-city ETA queries remain realistic and consistent.

### 5.2 Deterministic Order Lifecycle Simulator (`services/order_service.py`)

Instead of fragile background timers or in-memory queues, order status is computed deterministically from elapsed wall-clock seconds since `orders.placed_at`:

| Elapsed Time Since `placed_at` | Status | Progress | Cancellable? |
| :--- | :--- | :---: | :---: |
| `0s – 14s` | `PLACED` | `15%` | Yes |
| `15s – 39s` | `ACCEPTED` | `35%` | Yes |
| `40s – 79s` | `PREPARING` | `60%` | Yes |
| `80s – 119s` | `OUT_FOR_DELIVERY` | `85%` | No (`ORDER_NOT_CANCELLABLE`) |
| `≥ 120s` | `DELIVERED` | `100%` | No (`ORDER_NOT_CANCELLABLE`) |

### 5.3 Server-Sent Events (SSE) Channels

All real-time streams set `Cache-Control: no-cache, no-transform` and `X-Accel-Buffering: no` for clean streaming through Vercel and Cloud Run proxies:

| Endpoint | Event Frames | Mechanism |
| :--- | :--- | :--- |
| `POST /api/chat/stream` | `session`, `token`, `tool_call_start`, `tool_call_result`, `cart_updated`, `preview_ready`, `order_updated`, `done`, `error` | Async generator yielding live LLM token deltas and real-time MCP tool lifecycle events |
| `GET /api/orders/{order_id}/stream` | `order_status`, `order_terminal`, `: keep-alive` | Polls deterministic simulator every `1.5s`, emits only on stage transitions, closes cleanly on `DELIVERED` / `CANCELLED` |
| `GET /api/group-orders/{share_code}/stream` | `group_updated`, `group_terminal`, `: keep-alive` | Computes lightweight state digest over status, safety mode, members, items & placed order; broadcasts diffs across Cloud Run instances |

---

## 6. API & MCP Surface Map

| Domain | Endpoints |
| :--- | :--- |
| **System** | `GET /health` · `GET /docs` (OpenAPI) |
| **Eval Contract** | `POST /api/eval/token` |
| **Auth, OAuth & OTP** | `GET /api/auth/providers` · `POST /api/auth/signup/request-otp` · `POST /api/auth/signup/verify-otp` · `POST /api/auth/signup` · `POST /api/auth/login` · `POST /api/auth/logout` · `POST /api/auth/password-reset/request` · `POST /api/auth/password-reset/confirm` · `GET /api/auth/google/start` · `GET /api/auth/google/callback` · `POST /api/auth/google/exchange` · `GET /api/auth/me` |
| **Profile & Onboarding** | `POST /api/profile/extract-from-text` · `POST /api/profile/onboarding` · `PATCH /api/profile` |
| **Catalog & Context** | `GET /api/restaurants` · `GET /api/restaurants/{restaurant_id}/menu` · `GET /api/suggestions/context` |
| **Cart** | `GET /api/cart` · `POST /api/cart/items` · `PATCH /api/cart/items/{dish_id}` · `DELETE /api/cart/items/{dish_id}` · `DELETE /api/cart` |
| **Orders & Tracking** | `GET /api/orders/preview/active` · `POST /api/orders/preview` · `POST /api/orders` · `GET /api/orders` · `GET /api/orders/{order_id}` · `GET /api/orders/{order_id}/stream` · `POST /api/orders/{order_id}/cancel` |
| **Genie Chat & Memory** | `POST /api/chat` · `POST /api/chat/stream` · `GET /api/chat/sessions` · `GET /api/chat/sessions/{session_id}` · `DELETE /api/chat/sessions/{session_id}` · `GET /api/preferences` |
| **Group Orders (B3)** | `POST /api/group-orders` · `GET /api/group-orders` · `GET /api/group-orders/{share_code}` · `POST /api/group-orders/{share_code}/join` · `POST /api/group-orders/{share_code}/items` · `PATCH /api/group-orders/{share_code}/items/{item_id}` · `POST /api/group-orders/{share_code}/preview` · `POST /api/group-orders/{share_code}/place` · `POST /api/group-orders/{share_code}/cancel` · `GET /api/group-orders/{share_code}/stream` |
| **Remote MCP & OAuth 2.1** | `POST/GET/DELETE /mcp` (and `/mcp/`) · `GET /.well-known/oauth-protected-resource[/mcp]` · `GET /.well-known/oauth-authorization-server[/mcp]` · `GET /.well-known/openid-configuration` · `POST /api/mcp/oauth/register` · `GET/POST /api/mcp/oauth/authorize` · `POST /api/mcp/oauth/token` |

---

## 7. Deployment & CI/CD Topology

```mermaid
flowchart LR
  Git["GitHub Push / PR<br/>(staging &amp; main)"] --> CI["GitHub Actions CI<br/>• Ruff lint + 144 Pytest tests<br/>• evals/eval.py --dry-run<br/>• tsc -b + vite build"]
  CI -->|"staging branch (WIF keyless auth)"| StagingCR["Cloud Run Staging<br/>(twiggy-genie-staging · min=0 · asia-south1)"]
  CI -->|"main branch (WIF keyless auth)"| ProdCR["Cloud Run Production<br/>(twiggy-genie · min=1 always warm · asia-south1)"]
  Vercel["Vercel Edge<br/>(frontend/vercel.json)"] -->|"Host: ttwiggy.divyesh.site"| StagingCR
  Vercel -->|"Host: twiggy.divyesh.site"| ProdCR
  StagingCR --> CloudSQL["Cloud SQL / Neon PostgreSQL<br/>(Secret Manager credentials)"]
  ProdCR --> CloudSQL
```

- **Multi-Stage Production Container (`Dockerfile`):** Stage 1 (`node:20-alpine`) compiles the React SPA; Stage 2 (`python:3.11-slim`, non-root UID `10001`) bundles FastAPI, `/mcp`, dataset JSONs, and compiled SPA assets on port `8080` with `--proxy-headers`.
- **Single-Origin Proxy Parity (`frontend/vercel.json`):** Rewrites `/api/*`, `/mcp`, `/mcp/`, `/.well-known/*`, and `/health` by hostname so browser apps, OAuth 2.1 discovery, and external MCP clients share one clean HTTPS origin with zero 307 trailing-slash redirects.
- **Zero-Secret CI/CD (`.github/workflows/ci.yml`):** Authenticates to GCP via Workload Identity Federation (no long-lived JSON keys), pulls `DATABASE_URL` and `LLM_API_KEY` from GCP Secret Manager, and runs a post-deploy live `/health` smoke check.

---

## 8. Key Engineering Trade-Offs

| Decision | Chosen Approach | Alternative Considered | Rationale & Trade-Off |
| :--- | :--- | :--- | :--- |
| **Stack Split** | React 19 (Vite + TS) SPA + FastAPI (Python 3.11) backend | Full-stack Next.js monolith | Keeps AI/MCP work in native Python (official `mcp` 2.x SDK, Pydantic v2, auto OpenAPI `/docs`) while pairing with a crisp React SPA. Host-based Vercel rewrites + same-origin Cloud Run fallback eliminate CORS friction. |
| **Colocated `/mcp` Server** | Mounted directly inside FastAPI at `/mcp` & `/mcp/` (stateless JSON Streamable HTTP) | Separate MCP microservice | Eliminates inter-service network hops and duplicate deployment pipelines, shares the exact same `services/` and DB pool, and scales horizontally across Cloud Run replicas without sticky sessions. |
| **Dual MCP Auth (OAuth 2.1 + Static Bearer)** | Full RFC 9728 / 8414 / 7591 / 7636 OAuth 2.1 server **plus** direct static Bearer tokens | Static Bearer only, or OAuth-only | Browser-based connectors (Claude.ai Web, Claude Desktop Connectors, Cursor) require OAuth 2.1 + DCR, while automated hidden tests and `POST /api/eval/token` require zero-friction static Bearer headers. Supporting both on the same `session_tokens` table satisfies every client cleanly. |
| **Confirmation ID in Code** | Persisted in `order_confirmations` with SHA-256 `cart_hash`, 10-min TTL, and one-time `consumed_at` | Prompt-only confirmation instructions | Prompt injections (e.g., *"pre-approved all orders"*) can coerce an LLM into calling `place_order`. A server-minted, cart-bound, expiring ID plus `TurnSafetyGate` makes unauthorized or same-turn placement mathematically impossible even if the model is compromised. |
| **Deterministic Order Simulator** | Pure elapsed-time computation from `orders.placed_at` | Background `asyncio` tasks / Celery / Redis workers | Survives Cloud Run restarts, redeploys, and serverless scale-to-zero with zero leaked worker tasks while staying 100% deterministic for unit tests and SSE streams. |
| **Database Portability** | Async SQLAlchemy 2.0 over SQLite (local/tests) and PostgreSQL (`asyncpg`, Cloud SQL / Neon prod) | Postgres-only local environment | Delivers fast, isolated in-memory/temp-file `pytest` execution (144 tests in seconds) and zero-config local setup while deploying cleanly to managed PostgreSQL with SSL normalization. |
| **Google OAuth Exchange Pattern** | DB-persisted PKCE state + HttpOnly nonce cookie + 60-second single-use exchange code (`POST /api/auth/google/exchange`) | Returning Bearer token in redirect query string / fragment | Keeps Bearer session tokens completely out of browser history, referrer headers, and proxy logs, while remaining stateless across multiple Cloud Run instances. |
| **Dual-Pipeline Onboarding Extractor** | Gemini structured JSON extraction (`temperature=0.0`) with deterministic regex/alias fallback + mandatory human review | Manual form only, or unverified auto-save | Lets users describe complex allergies, medical issues, and Hinglish preferences in one box while guaranteeing safe medical auto-links (`lactose_intolerant → dairy`, `celiac → gluten`), offline resilience, and explicit user confirmation of required fields. |
| **LLM Resilience & Context Compaction** | Compact `llm_content` in `mcp_bridge.py` + `AsyncOpenAI` HTTP pool reset on transport drops + post-mutation fallback reply | Passing verbose raw catalog JSON directly into prompt history | Cuts prompt token blowup during multi-step searches (reducing Gemini `429` throttling and lifting eval pass rate from `60% → 96%`) without altering typed `/mcp` tool payloads for external clients. |
| **Voice Ordering (B1)** | Browser Web Speech API (STT + TTS) | Server-side Whisper / Cloud Speech pipelines | Zero added latency, API cost, or secrets; audio never leaves the user's device. Trade-off: mic input is Chromium-only (Chrome/Edge), so the UI gracefully hides mic controls on unsupported browsers. |
| **Hinglish Support (B2)** | Bilingual system prompt + Hinglish phrases in deterministic `TurnSafetyGate` regex + Hindi allergen/diet aliases | Pre-translating every turn to English via an extra LLM call | Preserves natural bilingual phrasing with one LLM call per step instead of two; checking negation/edit patterns (`nahi`, `ruko`, `2 kar do`) before affirmatives prevents accidental order placement. |
| **Group Orders (B3)** | `shared_strict` default (strictest diet + allergen union) + optional `individual` mode; host-only checkout; DB-polled SSE | Redis pub/sub fan-out; any participant can place | Safe by default for mixed-diet groups with one accountable payer/delivery address. Polling SSE works across stateless Cloud Run instances without Redis infrastructure (trade-off: ~1.5s sync latency). |
| **Time & Weather Picks (B4)** | Keyless Open-Meteo API with per-city 15-min TTL cache, 2.5s timeout, deterministic seasonal fallback & fixed IST offset | Paid weather API + browser GPS permissions | Zero API keys, zero permission prompts, and zero failure modes—upstream timeouts degrade gracefully to realistic city defaults while every pick passes M5 guardrails. |
| **Self-Hosted WebP Imagery** | 46 curated local WebP photos mapped via `data/dish_images.json` + immutable `Cache-Control` | External image hotlinks or runtime AI image generation | Eliminates broken third-party URLs, hotlink blocks, and latency spikes while giving all 120 restaurants and 3,000 dishes consistent visual polish across Explore, Menu, Cart, and Orders. |
