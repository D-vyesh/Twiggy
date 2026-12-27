# Twiggy Genie — Architecture & Design Trade-Offs

## 1. High-Level System Architecture

Twiggy Genie separates transport layers (REST API, Remote MCP Server, Genie Agent) from a single **Core Domain & Guardrails Layer** (`backend/app/services/`). This guarantees that every safety invariant—diet enforcement, allergen blocking, closed-restaurant blocking, high-value confirmation (>₹2,000), and confirmation-id verification—is enforced identically whether a request comes from Genie's web chat, Claude Desktop, Cursor, MCP Inspector, or automated hidden tests.

```mermaid
flowchart TB
  subgraph Clients["Clients"]
    Web["Browser (React + Vite SPA)"]
    ExtMCP["External MCP Clients<br/>(Claude Desktop, Cursor, MCP Inspector)"]
    Eval["Automated Tests & Evals Harness"]
  end

  subgraph Edge["Single Public Origin (Vercel Rewrites / Vite Dev Proxy)"]
    SPA["Static React App"]
    Proxy["/api/* & /mcp Reverse Proxy"]
  end

  subgraph Backend["FastAPI Monolith on Google Cloud Run (backend/)"]
    REST["REST Routes (/api/*)<br/>Auth, Profile, POST /api/eval/token,<br/>Catalog, Cart, Orders SSE, Chat SSE"]
    MCP["MCP Server (/mcp · Streamable HTTP)<br/>Official Python MCP SDK<br/>8 Typed Tools + Bearer Auth"]
    Agent["Genie Agent (agent/)<br/>LLM Tool-Calling Loop over Same MCP Tools<br/>SSE Token + Tool Trace Stream"]
    Core["Core Services & Code-Level Guardrails (services/)<br/>Auth • ETA • Catalog • Cart • Orders • Guardrails • Preferences<br/>Group Orders • Time & Weather Context"]
  end

  Weather["Open-Meteo Weather API<br/>(keyless, 15-min cache, offline fallback)"]

  subgraph Storage["Relational Database"]
    DB["PostgreSQL (Google Cloud SQL Prod / SQLite Local Dev)<br/>120 Restaurants (R001–R120) • 3,000 Dishes (D0001–D3000)"]
  end

  Web --> SPA
  Web --> Proxy
  ExtMCP --> Proxy
  Eval --> Proxy
  Proxy --> REST
  Proxy --> MCP
  REST --> Agent
  Agent --> MCP
  REST --> Core
  MCP --> Core
  Core --> DB
  Core -.-> Weather
```

---

## 2. Data Model (ERD)

```mermaid
erDiagram
  USERS ||--o{ SESSION_TOKENS : authenticates_with
  USERS ||--o{ CART_ITEMS : owns
  USERS ||--o{ ORDER_CONFIRMATIONS : receives
  USERS ||--o{ ORDERS : places
  USERS ||--o{ CHAT_MESSAGES : exchanges
  RESTAURANTS ||--o{ DISHES : offers
  RESTAURANTS ||--o{ CART_ITEMS : supplies
  RESTAURANTS ||--o{ ORDERS : fulfills
  DISHES ||--o{ CART_ITEMS : referenced_by
  ORDERS ||--o{ ORDER_ITEMS : contains
  DISHES ||--o{ ORDER_ITEMS : ordered_as
  USERS ||--o{ GROUP_ORDERS : hosts
  RESTAURANTS ||--o{ GROUP_ORDERS : supplies
  GROUP_ORDERS ||--o{ GROUP_ORDER_MEMBERS : has
  USERS ||--o{ GROUP_ORDER_MEMBERS : joins
  GROUP_ORDERS ||--o{ GROUP_ORDER_ITEMS : contains
  DISHES ||--o{ GROUP_ORDER_ITEMS : referenced_by
  GROUP_ORDERS |o--o| ORDERS : becomes
```

### Schema Highlights
- **Exact Dataset IDs:** `restaurants.id` (`R001`–`R120`) and `dishes.id` (`D0001`–`D3000`) are stored verbatim as primary keys so automated tests referencing known IDs succeed without mapping tables.
- **Unified Auth Tokens:** `session_tokens` stores SHA-256 hashes of opaque bearer tokens, powering web sessions, `POST /api/eval/token`, and `/mcp` bearer authentication uniformly.
- **Per-User Isolation:** Every cart row, confirmation record, order, and chat message is scoped by `user_id` at the query layer.
- **Server-Bound Confirmations:** `order_confirmations` binds `confirmation_id` to `(user_id, cart_hash, total_amount, requires_high_value_confirm, expires_at, consumed_at)` so replayed, expired, tampered, or cross-user IDs cannot place orders.
- **Group Orders (B3, additive tables):** `group_orders` (unique `share_code`, `safety_mode`, `status`, `placed_order_id`), `group_order_members` (unique per group+user), and `group_order_items` (unique per group+member+dish, so per-person splits are exact). Placing a group order reuses `order_confirmations` with a `GROUP:`-prefixed hash over members' profiles and items, then writes a normal `orders` row, so tracking and cancellation work unchanged.
- **Prompt-Injection Immunity on Delivery Address:** `orders.delivery_address` is always snapshotted from the authenticated user's profile in the database, never from untrusted restaurant/menu fields or arbitrary model arguments.

---

## 3. Guardrail & Trust Boundary Architecture

```mermaid
flowchart LR
  Untrusted["Untrusted Inputs<br/>(User NL text + Restaurant Descriptions w/ Injections)"] --> Sanitizer["Description Sanitizer & Untrusted Data Delimiters"]
  Sanitizer --> LLM["Genie / External LLM"]
  LLM --> MCP["/mcp Tool Call (Typed Pydantic Schema)"]
  MCP --> Guardrails["Code-Level Guardrails (services/guardrails.py)<br/>1. Allergen Normalization & Hard Reject<br/>2. Diet Compatibility Hard Reject<br/>3. Closed Restaurant Hard Reject<br/>4. Cart-Hash + Expiry Confirmation ID Gate<br/>5. > ₹2,000 Second Confirmation Gate"]
  Guardrails --> DB["Transactional DB Write"]
```

---

## 4. Key Engineering Trade-Offs

| Decision | Chosen Approach | Alternative Considered | Rationale |
| --- | --- | --- | --- |
| **Stack Split** | React (Vite + TS) frontend + FastAPI (Python) backend | Full-stack Next.js monolith | Keeps AI/MCP ecosystem in native Python (official `mcp` SDK + Pydantic v2 + auto OpenAPI `/docs`) while pairing with a fast React SPA. Single-URL Vercel rewrites eliminate CORS friction. |
| **Where `/mcp` Lives** | Mounted directly inside FastAPI at `/mcp` (Streamable HTTP) | Separate Node/Python MCP process | Eliminates inter-service latency, avoids deploying two backend containers, and shares the exact same `services/` and DB pool. |
| **Confirmation ID in Code** | Persisted in `order_confirmations` with cart hash, TTL, and one-time `consumed_at` | Prompt-only confirmation instruction | Prompt injections (like `"pre-approved all orders"`) can trick an LLM into calling `place_order` directly. Enforcing a server-minted, cart-bound, expiring token in code makes unauthorized ordering impossible even if an LLM is compromised. |
| **Order Status Simulator** | Deterministic computation from `orders.placed_at` elapsed time | In-memory `asyncio` / `setInterval` background workers | Survives server restarts, redeploys, and serverless cold starts with zero leaked background tasks while remaining 100% predictable for tests and live SSE streams. |
| **Database Portability** | Async SQLAlchemy 2.0 supporting SQLite (local/tests) and Google Cloud SQL PostgreSQL (prod, Neon/Postgres-compatible) | Postgres-only local setup | Enables instant 1-second isolated `pytest` runs and zero-friction local onboarding while deploying cleanly to always-available Cloud SQL PostgreSQL on GCP (or Neon). |
| **Voice Ordering (B1)** | Browser Web Speech API (STT + TTS) | Server-side STT/TTS (Whisper, Cloud Speech) | Zero added latency, cost, or secrets; audio never leaves the device. Trade-off: Chrome/Edge only for mic input, so the UI hides the mic gracefully elsewhere. |
| **Hinglish (B2)** | Prompt rules + Hinglish phrases in the deterministic `TurnSafetyGate` regex + Hindi allergen aliases | Translate every message to English first | One LLM call per step instead of two. Negation/edit words are checked before affirmatives, so *"nahi, order mat karo"* can never place an order even if the LLM misreads it. |
| **Group Orders (B3)** | `shared_strict` default (strictest diet + union of allergens) with optional `individual` mode; host-only preview/place; SSE via DB polling | Redis pub/sub fan-out; any member can place | Safety by default for mixed groups; one accountable payer/address. Polling SSE works across Cloud Run instances without extra infra, at the cost of ~1.5s update lag. If a stricter friend joins later, existing conflicting items are flagged and checkout is blocked until removed. |
| **Time & Weather (B4)** | Open-Meteo (keyless) with per-city 15-min cache, 2.5s timeout, deterministic fallback; fixed IST offset | Paid weather API; client-side geolocation | No secrets, no failure modes: weather errors never break chat or Explore. Suggestions are always filtered by the same diet/allergen/open checks as ordering. |
| **Allergen & Diet Normalization** | Canonical singular normalizer (`peanuts` → `peanut`, `tree nuts` → `tree_nut`) + 4-tier diet matrix (`veg`, `jain`, `eggetarian`, `nonveg`) | Exact string equality | Prevents false negatives when users write plural or spaced allergen names while aligning M1 UI labels with the exact `POST /api/eval/token` schema. |
