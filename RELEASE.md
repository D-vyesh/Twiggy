# Release Notes — Twiggy Genie

All notable releases of **Twiggy Genie** are documented in this file.  
This project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [v1.0.1] — 2026-12-27

**Production Release · Auth Hardening, Remote MCP OAuth 2.1, Resend OTP & Production Polish**

- **Production App:** [https://twiggy.divyesh.site](https://twiggy.divyesh.site)
- **Staging App:** [https://ttwiggy.divyesh.site](https://ttwiggy.divyesh.site)
- **Remote MCP Endpoint (Streamable HTTP):** `https://twiggy.divyesh.site/mcp`
- **Release Tag:** `v1.0.1` (`staging` promoted cleanly to `main`)

### Highlights

`v1.0.1` promotes the full authentication, Remote MCP OAuth 2.1, and production reliability upgrade from `staging` to `main`, making **Twiggy Genie** zero-config for external MCP clients (**Anthropic Claude.ai**, **Claude Desktop**, **Claude Code**, **Cursor IDE**, and **MCP Inspector**) while hardening Google OAuth 2.0 behind reverse proxies and moving transactional OTP delivery to the official Resend Python SDK.

### Added

- **Remote MCP OAuth 2.1 + PKCE + Dynamic Client Registration (`backend/app/mcp_server/oauth.py`):**
  - Implemented standards-compliant OAuth 2.1 discovery and authorization for `/mcp`: Protected Resource Metadata (`RFC 9728`), Authorization Server Metadata (`RFC 8414`), Dynamic Client Registration (`RFC 7591`), PKCE `S256` (`RFC 7636`), loopback redirect support (`RFC 8252`), Resource Indicators (`RFC 8707`), and refresh token rotation.
  - Preserves full backward compatibility with static Bearer authentication (`Authorization: Bearer <token>`) and `POST /api/eval/token`.
  - Added interactive OAuth consent UI with 1-click demo login support and pre-filled Claude/Cursor MCP setup snippets inside `ProfileDrawer`.
  - Added `scripts/verify_mcp_clients.py` to validate Claude & Cursor OAuth 2.1 + all 8 MCP tools end-to-end.
- **Google OAuth 2.0, Resend Email OTP & Dual-Pipeline Onboarding:**
  - Added Google OAuth 2.0 Authorization Code + PKCE flow with RS256 JWKS ID-token verification (`backend/app/services/google_oauth_service.py`).
  - Integrated the official Resend Python SDK (`resend[async]`) for 6-digit email verification & password-reset OTPs (`backend/app/services/email_service.py`) with branded HTML emails and automatic console fallback in local development.
  - Added Dual-Pipeline Onboarding (`frontend/src/components/OnboardingModal.tsx` & `backend/app/services/profile_extractor_service.py`) supporting **Describe in One Box** (Gemini AI extraction + EN-IN/Hinglish voice dictation) alongside a **Structured Manual Form** with medical-condition allergen auto-linking.
- **Google OAuth Preflight Diagnostics (`scripts/verify_google_oauth.py`):**
  - Added a CLI diagnostic utility to audit `ALLOWED_OAUTH_ORIGINS`, emit exact Google Cloud Console redirect URIs, optionally verify Google JWKS reachability, and probe live `/api/auth/providers` & `/api/auth/google/start` endpoints.
- **Brand Identity & UI Polish (`frontend/src/components/ui/GenieLogo.tsx`):**
  - Introduced the custom Aladdin Genie SVG emblem across the landing hero, navigation header, auth modals, and MCP OAuth consent screen.
- **Release Documentation (`RELEASE.md`):**
  - Added versioned release notes and synchronized version metadata (`1.0.1`) across FastAPI (`backend/app/main.py`), Python packaging (`backend/pyproject.toml`), and the React SPA (`frontend/package.json`).

### Fixed & Hardened

- **Reverse-Proxy-Aware Google OAuth Origin Inference (`backend/app/api/auth.py`, `backend/app/services/google_oauth_service.py`):**
  - Added `infer_request_origin()` (`Origin` → `Referer` → `X-Forwarded-Host` → `Host`) and multi-hop `X-Forwarded-Proto` HTTPS detection (`is_https_request()`) so Vercel rewrites, Cloud Run, Vite dev proxy, and direct `localhost:8000` sessions emit the exact matching `redirect_uri` and secure cookie flags.
  - Surfaced explicit OAuth failure slugs (`google_redirect_uri_mismatch`, `google_token_exchange_failed`, `google_token_invalid`, `google_email_missing`, `google_network_error`) with clear, actionable messages in `frontend/src/context/AuthContext.tsx`.
- **Menu Cover Layout & Cross-Platform WebP Serving (`frontend/src/explore/MenuDrawer.tsx`, `backend/app/main.py`):**
  - Fixed restaurant cover header proportions in `MenuDrawer` and explicitly registered `.webp → image/webp` MIME handling for Windows & cross-platform static serving.
- **Cloud Run Staging & Production CI/CD (`.github/workflows/ci.yml`, `scripts/deploy-gcp.ps1`):**
  - Wired `RESEND_API_KEY`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `RESEND_FROM_EMAIL`, and `PUBLIC_APP_URL` cleanly into Cloud Run staging and production deployments via Google Secret Manager and Workload Identity Federation.
- **Documentation & Schema Synchronization (`README.md`, `ARCHITECTURE.md`, `.env.example`):**
  - Aligned documentation with the 18-table relational ERD, OAuth 2.1 flows, local `:8000` OAuth origin allowlist, and updated test counts.

### Verification & Quality Gates

| Check | Scope | Result |
| :--- | :--- | :--- |
| **Backend Unit & Integration Tests** | `pytest -v` across 13 test modules (auth, Google OAuth, Resend OTP, onboarding, MCP OAuth 2.1, 8 MCP tools, M5 guardrails, Genie agent, Hinglish, group orders, weather, imagery) | **147 passed / 0 failed** |
| **Backend Static Lint** | `ruff check app tests` | **0 warnings / 0 errors** |
| **Frontend Typecheck & Production Build** | `tsc -b && vite build` (React 19 + TypeScript 5.7 + Tailwind v4) | **Clean build (`dist/` generated)** |
| **Eval Dataset & Harness Dry-Run** | `python evals/eval.py --dry-run` | **40 intents verified (25 selected)** |
| **Live End-to-End Evaluation (M6)** | 25 intents via `POST /api/eval/token` + `POST /api/chat` → `/mcp` (`gemini-3.5-flash-lite`) | **96.0% success (24/25) · 0 constraint violations · 2.96 avg tool calls · $0.0607 total cost** |

### Compatibility & Upgrade Notes

- **Zero Breaking Changes:** All 8 required MCP tool contracts (`search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`), `POST /api/eval/token`, and existing REST endpoints remain 100% backward compatible.
- **Additive Schema Migrations:** Startup `init_db()` automatically provisions new OAuth/OTP/onboarding tables and columns without requiring destructive migrations.
- **Environment Configuration:** See [`.env.example`](./.env.example) for optional `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `RESEND_API_KEY`, `RESEND_FROM_EMAIL`, and `ALLOWED_OAUTH_ORIGINS` settings.

---

## [v1.0.0] — 2026-12-27 *(Initial Production Milestone)*

Initial full-stack production launch of **Twiggy Genie** across the three integrated pillars:

- **Twiggy Commerce API (`M1`, `M2`, `M5`):** FastAPI + Async SQLAlchemy 2.0 seeded with **120 restaurants** (`R001–R120`) and **3,000 dishes** (`D0001–D3000`) across **6 Indian cities** & **8 cuisines**, Haversine distance-based ETAs, deterministic 5-stage order lifecycle simulator (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED` / `CANCELLED`), strict per-user isolation, and deterministic code-level guardrails (4-tier diet matrix, canonical + Hindi/Hinglish + custom allergens + medical links, closed-restaurant blocking, server-bound cart-hashed 10-minute single-use `confirmation_id`, `> ₹2,000` two-step confirmation, prompt-injection stripping, and verified profile address locking).
- **Remote Streamable HTTP MCP Server (`M3`):** Stateless `mcp` 2.x server at `/mcp` exposing all 8 strictly typed tools with structured `ToolError` safety responses and `MCPPathCORSMiddleware`.
- **Genie Conversational Agent & Web App (`M4`, `G1–G3`, `B1–B4`):** React 19 + Tailwind v4 SPA backed by `GenieAgent` calling `/mcp` over official `ClientSession`, featuring `TurnSafetyGate`, SSE token streaming with readable tool traces & raw JSON inspector (**G1**), guardrail-revalidated preference memory (**G2**), live inline SSE order tracking (**G3**), Web Speech API voice ordering (**B1**), native Hinglish ordering & confirmation gating (**B2**), collaborative merged-diet Group Orders (`/?group=GRP-XXXXXX`) with host confirmation & live SSE sync (**B3**), IST time-of-day + keyless Open-Meteo city weather suggestions (**B4**), and 46 self-hosted curated WebP dish & restaurant photos.
- **Evaluation Harness & Production Deployment (`M6`):** Reproducible async eval runner (`evals/eval.py`) with independent ground-truth dataset verification (`96.0%` pass rate, `0` violations), multi-stage Docker container on Google Cloud Run (`asia-south1`), Vercel host-based edge rewrites, and automated GitHub Actions CI/CD.
