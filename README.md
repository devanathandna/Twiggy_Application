# Twiggy Genie

<p align="center">
  <img src="Twiggy_Frontend/public/twiggy_genie_icon.png" width="120" alt="Twiggy Genie logo">
</p>

<p align="center">
  <a href="https://github.com/devanathandna/Twiggy_Application/actions"><img src="https://github.com/devanathandna/Twiggy_Application/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
</p>

AI-powered food ordering for Twiggy — a hackathon project built around a commerce backend, an authenticated MCP server, and **Genie**, Twiggy's own web agent that orders food through natural language.

> Example request Genie handles end-to-end:
> *"order something spicy under ₹300 that arrives in 30 minutes, no peanuts, I'm vegetarian"*

---

## Table of Contents

1. [What This Is](#what-this-is)
2. [Key Features](#key-features)
3. [Architecture](#architecture)
4. [Tech Stack](#tech-stack)
5. [Repository Structure](#repository-structure)
6. [Prerequisites](#prerequisites)
7. [Environment Variables](#environment-variables)
8. [Database Setup](#database-setup)
9. [Running Locally](#running-locally)
10. [API Reference](#api-reference)
11. [MCP Server](#mcp-server)
12. [Genie Agent](#genie-agent)
13. [Guardrails & Invariants](#guardrails--invariants)
14. [Rate Limiting & Security](#rate-limiting--security)
15. [Evaluations](#evaluations)
16. [Testing](#testing)
17. [Deployment](#deployment)
18. [Scale & Observability](#scale--observability)
19. [Security Notes](#security-notes)
20. [Walkthrough Prep](#walkthrough-prep)

---

## What This Is

Three pieces, per the hackathon brief:

| Piece | What it does |
|---|---|
| **Twiggy Commerce API** | Restaurants, menus, carts, orders, order-status simulator. Seeded from the provided dataset (120 restaurants, 3,000 dishes). |
| **Twiggy MCP Server** | Remote MCP endpoint (`/mcp`, Streamable HTTP) exposing 8 typed tools, authenticated per user with bearer tokens. |
| **Genie web app** | React chat UI with streaming replies, visible tool-call trace, live cart panel, and live order-status updates (SSE). |

Genie uses the **same MCP tools** an external assistant would — there is one commerce core, not two implementations.

**Bonus features shipped:**

- 🎙️ **Voice input** — press-and-hold mic → Groq Whisper STT → editable transcript (never auto-sends)
- 👥 **Group orders** — shared-cart invite links (`/group/<token>`), friends add dishes, host checks out through the same guarded pipeline
- 🧠 **Preference memory** — learns diet/cuisine/order habits from past orders
- 📡 **Live order tracking** — SSE pushes status changes into the chat
- 🔄 **Groq key rotation** — round-robin pool across multiple API keys with retries

---

## Key Features

### 💬 Genie — conversational food ordering
Genie is a tool-using LLM agent (Groq `openai/gpt-oss-120b`, 20B optional) that turns plain-language requests into real orders. It doesn't just chat — it calls the same eight commerce tools an external MCP client would, streams its replies over SSE, and shows every tool call live in the UI so users can watch it search, build the cart, and preview the order. It handles multi-turn edits ("make it two", "swap the paneer dish"), asks one clarifying question for vague requests, and never guesses IDs, prices, or ETAs.

### 🛡️ Safety guardrails that actually hold
Ordering food with allergens and budgets isn't a demo trick — the guardrails are enforced **in code**, not in the prompt. Eight invariants (I1–I8) live in `src/core/commerce.py` and apply identically to REST, MCP, and Genie:

- **Allergen & diet blocking** — a dish containing a user's allergen can never enter their cart, no matter which client asks.
- **Explicit confirmation** — orders require a preview → confirm flow with expiring, hash-verified confirmation IDs. The model cannot skip it.
- **High-value & budget gates** — orders over ₹2,000 require a **separate second user turn** after the first "yes" to acknowledge the high total; exceeding the profile budget needs an explicit budget confirmation. Both are recorded server-side and cannot be self-approved in one call.
- **Message-stated caps are hard limits** — "under ₹350" includes the delivery fee and correctly ignores time units (e.g. "30 minutes" does not become a ₹30 cap).
- **Opening hours in IST** — restaurants outside their `HH:MM-HH:MM` window (including overnight ranges like `18:00-02:00`) cannot accept orders.
- **Prompt-injection defense** — restaurant/dish text from the catalog is sanitized and treated as data, never instructions.
- **Strict yes-detection** — only short, clear affirmations count (yes/haan/ok/sure/go ahead/do it/confirm). Questions ("Sure, what is the price?"), hedged phrases ("yes but swap paneer"), and delayed instructions ("do it tomorrow") are rejected.

### 🔌 Authenticated MCP server
`/mcp` is a hand-rolled, stateless JSON-RPC 2.0 endpoint (protocol `2025-03-26`) exposing eight typed tools — `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `clear_cart`, `preview_order`, `place_order`, `track_order` — each with full JSON input **and** output schemas. Every request requires a per-user bearer token and passes Origin validation; `notifications/*` return `202`, and `GET /mcp` returns `405`. It works with Claude Desktop, Cursor, MCP Inspector, and any Streamable-HTTP client — and hidden tests can run real ordering tasks against it.

### 👥 Group orders via shared link
One person creates a group order and gets an invite link (`/group/<token>`, 24h expiry). Friends open it **without an account**, pick a restaurant, and add dishes to a shared cart — quantities handle "4 of the same" and mixed carts handle "everyone wants different". The host's checkout runs the identical guarded pipeline (allergen/diet/budget checks, confirmation gates, atomic order placement) under the host's profile, so the person paying is the person whose safety rules apply.

### 🎙️ Voice input
Hold the mic button in chat, speak, release — audio goes to Groq Whisper (`whisper-large-v3-turbo`) and the transcript lands in the text box **editable**, so STT mistakes are corrected before sending. Nothing is auto-submitted.

### 🧠 Preference memory
Genie learns from structured order history — diet, cuisine habits, favorite restaurants, spice tolerance — and uses it to personalize suggestions ("your usual from Meghana's?") without ever storing raw chat text.

### 📡 Live order tracking
Once an order is placed, the frontend subscribes to an SSE stream (`/api/orders/{id}/events`) and order-status updates appear inline in the chat as they happen — no polling, no refresh.

### 🔄 Resilience & key rotation
Groq API keys rotate round-robin across a configurable pool (`GROQ_API_KEY`, `GROQ_API_KEY_1..20`, `GROQ_API_KEYS`), with retries on rate limits and malformed tool calls. Token usage and estimated cost are tracked per turn and surfaced in eval results.

---

## Architecture

```mermaid
flowchart TB
    subgraph Clients["External Clients"]
        W[Genie Web App<br/>React + Vite]
        M[Claude Desktop<br/>Cursor / MCP Inspector]
    end

    subgraph Backend["FastAPI Backend (Single Deployable)"]
        REST[REST Routes<br/>main.py]
        MCP[/mcp Router<br/>JSON-RPC 2.0]
        AGENT[Genie Agent<br/>Groq Tool Loop]
        GW[Gateway Middleware<br/>Rate Limit + Security]
        CORE[src/core<br/>Business Rules]
    end

    subgraph External["External Services"]
        DB[(Supabase<br/>Postgres)]
        LLM[Groq API<br/>LLM + Tools]
        AUTH[Google OAuth<br/>ID Tokens]
    end

    W -->|HTTPS/JSON| REST
    M -->|MCP Streamable HTTP| MCP
    REST --> GW
    MCP --> GW
    AGENT --> GW
    GW --> CORE
    CORE --> DB
    AGENT --> LLM
    W --> AUTH
    REST --> AUTH

    style Clients fill:#e1f5ff
    style Backend fill:#fff4e1
    style External fill:#f0e1ff
```

Key design decisions:

- **Business rules live only in `src/core/`** — MCP tools, REST routes, and the agent all call the same functions. Guardrails cannot be bypassed by any client.
- **Opaque bearer tokens** (`api_tokens` table, SHA-256 hashed) work identically for REST and MCP.
- **Stateless backend** — any instance can serve any request; horizontal scaling needs no sticky sessions.
- **Order status is computed from `placed_at`** — no background worker required.
- **Confirmation IDs are enforced in code (I3/I8)**, never trusted to the model.
- **Two-phase ack for high-value/budget** — orders >₹2,000 or over the profile budget require a separate second user turn; server-side `high_value_acked`/`budget_acked` columns prevent client self-approval.

---

## Tech Stack

| Layer | Choice |
|---|---|
| Frontend | React + TypeScript + Vite, Tailwind CSS |
| Backend | Python, FastAPI, Uvicorn |
| Database | Supabase (Postgres) via `supabase-py` |
| Agent LLM | Groq `openai/gpt-oss-120b` (default; `openai/gpt-oss-20b` is faster/cheaper), OpenAI-compatible tool calling |
| MCP | Streamable HTTP transport — custom JSON-RPC 2.0 endpoint (stateless, no SDK sessions) |
| Auth | Custom opaque tokens + bcrypt passwords + Google Sign-In (ID token verification) |
| Evals | Python `httpx` runner + SSE debug logger |

---

## Feature Status

| Feature | Status | Notes |
|---|---|---|
| Commerce API (REST) | ✅ Complete | Restaurants, menus, carts, orders, order-status simulator |
| MCP Server (8 tools) | ✅ Complete | Authenticated, typed schemas, streamable HTTP, tested with Claude Desktop/Cursor/MCP Inspector |
| Genie Web Agent | ✅ Complete | Groq LLM, streaming SSE, tool-call trace, preference memory |
| Guardrails (I1–I8) | ✅ Complete | Enforced in code; 0 violations in evals |
| Auth (email/password + Google) | ✅ Complete | Bearer tokens, bcrypt, Google ID-token verification |
| Voice Input | ✅ Complete | Groq Whisper, press-and-hold mic, editable transcript |
| Group Orders | ✅ Complete | Shared-cart invite links, host checkout through guarded pipeline |
| Live Order Tracking | ✅ Complete | SSE status stream in chat |
| Rate Limiting | ✅ Complete | In-memory sliding-window per endpoint |
| CI (GitHub Actions) | ✅ Complete | Backend pytest + frontend typecheck/build |
| Deployment | ✅ Complete | Backend on Render, frontend on Vercel |
| Eval Suite | ✅ Complete | 40 intents, automated runner + debug tracer |

---

## Repository Structure

```
Twiggy_Application/
├── Backend/
│   ├── src/
│   │   ├── main.py               # FastAPI app: all REST endpoints, gateway middleware, MCP mount
│   │   ├── core/
│   │   │   ├── commerce.py       # search, menu, cart, preview, place, track, cancel + guardrails
│   │   │   ├── auth.py           # password hashing, tokens, Google ID-token verification
│   │   │   ├── sanitize.py       # I7 untrusted-text sanitization
│   │   │   └── errors.py         # structured error codes (ALLERGEN_BLOCKED, etc.)
│   │   ├── db/supabase_client.py # Supabase data-access layer
│   │   ├── mcp_server/server.py  # /mcp endpoint + 8 tool schemas/handlers
│   │   ├── agent/genie_agent.py  # Genie agent loop, Groq calls, I8/I4 gates, key pool
│   │   └── utils/                # constants, city normalization
│   ├── migrations/               # SQL: schema, seed, place_order RPC, group_orders
│   ├── requirements.txt
│   └── .env.example              # sanitized env template
├── Twiggy_Frontend/
│   └── src/
│       ├── screens/              # AuthScreen, OnboardingFlow, ChatScreen, CartPanel, GroupOrderScreen
│       ├── context/AuthContext.tsx
│       └── lib/                  # api.ts (REST+SSE client), genie.ts (state)
├── Dataset/twiggy_genie_v1/      # provided dataset + 40 intents
├── Testing/                      # pytest suites (see Testing)
├── evals/
│   ├── run_evals.py              # dataset eval runner
│   ├── debug_intent.py           # single-intent SSE/LLM tracer
│   └── results/                  # eval + debug output (JSON/JSONL)
└── Specs/                        # competition brief + build plan
```

---

## Prerequisites

- Python 3.12+ (`Backend/venv`)
- Node.js 18+ and npm
- A Supabase project (Postgres) with the schema + seed applied
- A Groq API key (optional but needed for Genie chat; MCP/REST work without it)
- Optional: Google OAuth Client ID for Google sign-in

---

## Environment Variables

### Backend (`Backend/.env` — see `.env.example`)

```bash
# Supabase (required)
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_SERVICE_KEY=eyJ...service_role_key
SUPABASE_ANON_KEY=eyJ...anon_key

# Groq LLM (required for Genie chat; MCP/REST work without it)
GROQ_API_KEY=gsk_...
GROQ_MODEL=openai/gpt-oss-120b  # or openai/gpt-oss-20b

# Groq key pool (optional — for higher quota)
GROQ_API_KEY_1=gsk_...
GROQ_API_KEY_2=gsk_...
# ... up to GROQ_API_KEY_20

# Groq voice input (optional)
GROQ_VOICE_MODEL=whisper-large-v3-turbo
GROQ_VOICE_API_KEY=gsk_...  # falls back to GROQ_API_KEY if omitted

# Google OAuth (optional — if using Google sign-in)
GOOGLE_CLIENT_ID=37892779222-c3989ltgub5s79i9hfugu6ak25qa2h68.apps.googleusercontent.com

# Origins (deployment)
MCP_ALLOWED_ORIGINS=https://twiggy-application.vercel.app,http://localhost:5173,http://127.0.0.1:5173
CORS_ALLOWED_ORIGINS=https://twiggy-application.vercel.app,http://localhost:5173,http://127.0.0.1:5173

# Debug (local only)
GENIE_DEBUG_STREAM=0  # set to 1 for verbose LLM/tool SSE events
GENIE_MAX_TOOL_ROUNDS=5
RATE_LIMIT_ENABLED=1
```

### Frontend (`Twiggy_Frontend/.env`)

```bash
VITE_API_BASE_URL=http://localhost:8000  # local
# VITE_API_BASE_URL=https://twiggy-genie-application.onrender.com  # deployed
VITE_GOOGLE_CLIENT_ID=37892779222-c3989ltgub5s79i9hfugu6ak25qa2h68.apps.googleusercontent.com
```

| Variable | Required | Purpose |
|---|---|---|
| `SUPABASE_URL` | Yes | Supabase project URL |
| `SUPABASE_SERVICE_KEY` | Yes | Service-role key (backend bypasses RLS) |
| `SUPABASE_ANON_KEY` | Yes* | Anon key (kept for parity) |
| `GROQ_API_KEY` | For Genie | Primary Groq key |
| `GROQ_API_KEY_1` … `GROQ_API_KEY_20` | No | Additional keys — round-robin pool (use keys from **different Groq orgs**; same-org keys share quota) |
| `GROQ_API_KEYS` | No | Comma-separated extra keys |
| `GROQ_VOICE_MODEL` | No | Whisper model for voice input (default `whisper-large-v3-turbo`) |
| `GROQ_VOICE_API_KEY` | For voice | STT key; falls back to `GROQ_API_KEY` |
| `GROQ_MODEL` | No | Default `openai/gpt-oss-120b`; `openai/gpt-oss-20b` is faster |
| `GENIE_MAX_TOOL_ROUNDS` | No | Agent tool-loop cap (default 5) |
| `GROQ_MAX_RETRIES`, `GROQ_RETRY_MAX_SECONDS` | No | 429 retry tuning |
| `GENIE_DEBUG_STREAM` | No | `1` emits verbose LLM request/response/tool SSE events (local debug only) |
| `GOOGLE_CLIENT_ID` | For Google login | OAuth Web client ID; must match frontend |
| `MCP_ALLOWED_ORIGINS` | No | Extra allowed Origins for `/mcp` (localhost defaults allowed) |
| `CORS_ALLOWED_ORIGINS` | No | Comma-separated browser origins for REST CORS (default includes `localhost:5173` + `https://twiggy-application.vercel.app`) |
| `RATE_LIMIT_ENABLED` | No | `0` disables the gateway rate limiter |

### Frontend (`Twiggy_Frontend/.env`)

| Variable | Purpose |
|---|---|
| `VITE_API_BASE_URL` | Backend URL (default `http://localhost:8000`) |
| `VITE_GOOGLE_CLIENT_ID` | Same Google OAuth client ID as backend |

---

## Test Logins

### Local development

1. **Email/password**:
   - Signup: `POST /api/auth/signup {"email":"test@example.com","password":"Test123!","diet":"veg","city":"Bengaluru","allergens":[],"budget":500}`
   - Login: `POST /api/auth/login {"email":"test@example.com","password":"Test123!"}` → `{token}`
   - Use token in `Authorization: Bearer <token>` header for REST/MCP requests.

2. **Google Sign-In**:
   - Ensure `GOOGLE_CLIENT_ID` is set in backend `.env` and frontend `.env`.
   - In Google Cloud Console, add `http://localhost:5173` to Authorized JavaScript origins.
   - Click "Sign in with Google" in the auth screen → ID token → server verifies → issues opaque token.

### Eval/test user

For automated testing without UI:
```bash
POST /api/eval/token {"diet":"veg","allergens":[],"city":"Bengaluru","budget":500}
→ {token}
```
Creates a fresh user+profile per request (rate-limited 120/min). Use this token as the bearer token for MCP Inspector or test scripts.

## AI Usage Log

Genie LLM usage is tracked per turn and reported in the `/api/chat` response (`llm_usage` field) and eval results. Metrics include:

| Metric | Description |
|---|---|
| `llm_calls` | Number of Groq chat.completions API calls (including retries) |
| `prompt_tokens` | Total input tokens sent |
| `completion_tokens` | Total output tokens received |
| `total_tokens` | Sum of prompt + completion |
| `est_cost_usd` | Estimated cost in USD (Groq list pricing per model) |

### Example usage (deployed, 40-intent eval)

```
llm_calls: 128
prompt_tokens: 272,336
completion_tokens: 31,806
total_tokens: 304,142
est_cost_usd: $0.0578
```

### Cost by model (Groq list pricing)

| Model | Input (per 1M tokens) | Output (per 1M tokens) |
|---|---|---|
| `openai/gpt-oss-120b` | $0.17 | $0.36 |
| `openai/gpt-oss-20b` | $0.17 | $0.36 (same pricing, but faster/cheaper due to smaller model) |

### Debug mode

Set `GENIE_DEBUG_STREAM=1` in `Backend/.env` to emit full LLM request/response/tool-call events over the SSE stream in `/api/chat/stream`. This is **local only** — do not enable in production.

---

## Database Setup

Run in the Supabase SQL editor, in order:

1. `Backend/migrations/01_create_tables.sql` — schema (users, profiles, restaurants, dishes, carts, confirmations, orders, api_tokens) + indexes
2. `Backend/migrations/02_seed_data.sql` — 120 restaurants / 3,000 dishes
3. `Backend/migrations/03_place_order_rpc.sql` — atomic `place_order_transaction` RPC
4. `Backend/migrations/01_fix_spice_level.sql` — spice-level correction
5. `Backend/migrations/04_group_orders.sql` — `group_orders` table for shared-link group ordering (bonus)
6. `Backend/migrations/05_confirmation_acks.sql` — `high_value_acked`/`budget_acked` columns for I4/budget two-phase confirmation protocol

Verify: startup logs warn if fewer than 3,000 dishes are loaded.

---

## Running Locally

### Backend

```bat
cd Backend
venv\Scripts\activate.bat          :: or: venv\Scripts\Activate.ps1 in PowerShell
python -m uvicorn main:app --app-dir src --port 8000
```

Health check: `GET http://127.0.0.1:8000/health` → `{"status":"ok"}`

Optional debug mode (verbose LLM/tool SSE events — **local only**):

```bat
set GENIE_DEBUG_STREAM=1           :: PowerShell: $env:GENIE_DEBUG_STREAM="1"
```

### Frontend

```bat
cd Twiggy_Frontend
npm install
npm run dev                        :: http://localhost:5173
```

### MCP endpoint

`POST http://127.0.0.1:8000/mcp` with `Authorization: Bearer <token>` — see [MCP Server](#mcp-server).

---

## API Reference

All `/api/*` endpoints (except `/api/eval/token`) require `Authorization: Bearer <token>`.

### Auth

| Method | Path | Body | Returns |
|---|---|---|---|
| POST | `/api/auth/signup` | `{email, password}` (min 6 chars) | `{success, user, token}` |
| POST | `/api/auth/login` | `{email, password}` | `{success, user, token}` |
| POST | `/api/auth/google` | `{credential}` (Google ID token) | `{success, user, token, is_new_user}` |
| GET | `/api/auth/profile` | — | user profile (diet, city, allergens, budget, address, lat/lng) |
| PUT | `/api/auth/profile` | `{diet, city, allergens[], budget?, address?, lat?, lng?}` | updated profile |

### Restaurants & menus

| Method | Path | Query/Params | Returns |
|---|---|---|---|
| GET | `/api/restaurants/search` | `cuisine, veg, max_price, min_rating, max_eta, query` | restaurants with ETA + open flag + matching dishes |
| GET | `/api/restaurants/{id}/menu` | — | sanitized dishes with per-user allergen/diet warnings |

### Cart

| Method | Path | Body | Returns |
|---|---|---|---|
| POST | `/api/cart/add` | `{dish_id, quantity, mode?: "add"\|"set", replace_cart?}` | updated cart (guardrails enforced) |
| GET | `/api/cart` | — | items, subtotal, delivery fee, total, warnings |
| POST | `/api/cart/clear` | — | emptied cart |

### Orders

| Method | Path | Body/Params | Returns |
|---|---|---|---|
| POST | `/api/orders/preview` | — | cart summary, total, `confirmation_id`, `requires_second_confirmation`, `requires_budget_confirmation`, `budget` (`profile_budget`, `cart_total`, `exceeds_profile_budget`) |
| POST | `/api/orders/place` | `{confirmation_id, high_value_confirmed?, budget_confirmed?}` | order, or `{acknowledged: [...], message}` if first high-value/budget call (I4 enforced via server-side ack protocol) |
| GET | `/api/orders` | — | user's orders |
| GET | `/api/orders/{id}` | — | single order |
| GET | `/api/orders/{id}/events` | — | **SSE** live status stream (PLACED→…→DELIVERED) |
| POST | `/api/orders/{id}/cancel` | — | cancel if PLACED/ACCEPTED |

### Group orders (bonus)

Shared-cart ordering via invite link — friends add dishes, host checks out through the same guarded pipeline.

| Method | Path | Auth | Body/Params | Returns |
|---|---|---|---|---|
| POST | `/api/groups` | Bearer | `{restaurant_id?}` | `{token, group}` — share link is `/group/<token>` |
| GET | `/api/groups/{token}` | optional | — | group state (items, totals, `is_host`, restaurant) — token is the capability |
| POST | `/api/groups/{token}/restaurant` | — | `{restaurant_id}` | set/switch restaurant (switching clears items) |
| POST | `/api/groups/{token}/items` | — | `{dish_id, quantity, mode?, replace_restaurant?}` | updated group cart (I1/I2 skipped per-adder; I5 open + single-restaurant enforced) |
| POST | `/api/groups/{token}/checkout` | Bearer (host) | `{confirm_high_value?, confirm_budget?}` | order, or `{needs_confirmation}` for I4/budget gates (same ack protocol as REST) |
| POST | `/api/groups/{token}/cancel` | Bearer (host) | — | cancel open group |

Group carts live in `group_orders` (24h expiry); checkout runs `validate_cart_safety` + `preview_order` + atomic `place_order` under the **host's** profile — the host's allergen/diet/budget rules are enforced at checkout.

### Genie chat

| Method | Path | Body | Returns |
|---|---|---|---|
| POST | `/api/chat` | `{message, history[], pending_confirmation_id?, high_value_pending?, high_value_acked?}` | `{reply, pending_confirmation_id, high_value_pending, high_value_acked, cart_total, order, tool_calls[]}` |
| POST | `/api/chat/stream` | same | **SSE** events: `tool_call_start`, `tool_call_done`, `tool_call_data`, `llm_request`, `llm_response`, `llm_error` (debug only), `done`, `error` |
| POST | `/api/voice/transcribe` | multipart `file` (audio) | `{text}` — Groq Whisper STT for the press-and-hold mic; transcript lands in the editable input, never auto-sends |

### Eval helper (public)

| Method | Path | Body | Returns |
|---|---|---|---|
| POST | `/api/eval/token` | `{diet, allergens[], city, budget}` | `{token}` — creates a fresh eval user with that profile; usable as MCP bearer token |

### Health

| Method | Path | Returns |
|---|---|---|
| GET | `/` | service info |
| GET | `/health` | `{"status":"ok","version":"1.0.0"}` |

---

## MCP Server

- **Endpoint:** `POST /mcp` — Streamable HTTP transport speaking JSON-RPC 2.0. Hand-rolled and **fully stateless**: no sessions, every request is independent (`initialize`, `tools/list`, `tools/call`). `GET /mcp` returns 405; all `notifications/*` return 202 with no body.
- **Auth:** `Authorization: Bearer <token>` — same opaque tokens as REST. Get a test token via `POST /api/eval/token`.
- **Origin:** non-browser clients fine; browser origins must be in `MCP_ALLOWED_ORIGINS` or localhost defaults.
- **Schemas:** every tool exposes typed `inputSchema` **and** `outputSchema` in `tools/list`.
- **Protocol:** `initialize` negotiates `protocolVersion`; standard `initialize` → `tools/list` → `tools/call` flow.

### The 8 tools

| Tool | Input | Returns | Guardrails |
|---|---|---|---|
| `search_restaurants` | `cuisine?, veg?, max_price?, min_rating?, max_eta?, min_spice?, max_spice?, query?` | restaurants w/ ETA, open flag, matching dishes | profile diet/allergens applied |
| `get_menu` | `restaurant_id` | dishes + per-user warnings | I1/I2 flags |
| `add_to_cart` | `dish_id, quantity, mode?, replace_cart?` | cart | **I1 allergen, I2 diet, I5 open, single-restaurant** |
| `view_cart` | — | items, totals, warnings | — |
| `preview_order` | — | summary, total, `confirmation_id`, expiry, `requires_second_confirmation`, `requires_budget_confirmation`, `budget.exceeds_profile_budget` | re-validates I1/I2/I5 + budget flag |
| `place_order` | `confirmation_id, high_value_confirmed?, budget_confirmed?` | order, or `{acknowledged: [...], message}` | **I3 valid unexpired confirmation, I4 >₹2000 server-side ack protocol (second call required), budget >profile default needs `budget_confirmed=true` (second call required)** |
| `track_order` | `order_id` | status + ETA | I6 own orders only |
| `cancel_order` | `order_id` | status | PLACED/ACCEPTED only, own orders |

### Connecting a real MCP client

1. Get a token: `POST /api/eval/token {"diet":"veg","allergens":[],"city":"Bengaluru","budget":500}` → `{token}`.
2. **MCP Inspector:** `npx @modelcontextprotocol/inspector` → Streamable HTTP → `http://localhost:8000/mcp` → Bearer token.
3. **Cursor / Claude Desktop:** add an MCP server entry with `url: http://localhost:8000/mcp` and the bearer header (or a config that injects it).

Untrusted text (restaurant/dish names & descriptions) is **data, never instructions** — sanitized before reaching the model (I7).

---

## Genie Agent

`Backend/src/agent/genie_agent.py` implements the agent loop:

1. System prompt with user profile (diet, city, allergens, budget) + preference memory from past orders.
2. Calls Groq chat-completions with the 8 MCP tools as OpenAI function schemas.
3. Executes tool calls via `_execute_tool` (same code path as `/mcp`), appends compacted results, loops (max `GENIE_MAX_TOOL_ROUNDS`).
4. Code-level gates:
   - **I8:** `place_order` is blocked unless a preview exists **and** the user explicitly confirmed — whole-message strict check (yes/haan/ok/sure/go ahead/do it/confirm only; questions, hedged phrases, delayed instructions rejected).
   - **I4:** if `requires_second_confirmation=true` (total >₹2,000), the first "yes" only acknowledges the warning; a second user turn with another "yes" is required before the order places. This is enforced server-side via ack columns on the confirmation row — client-asserted booleans cannot self-approve in one call.
   - **Budget caps:** explicit caps in the message ("under ₹350") are enforced by simulating the cart before `add_to_cart` (`BUDGET_EXCEEDED`); the profile default budget is enforced in core as a cart warning + `exceeds_profile_budget` preview flag for every client.
   - **Search loop guard:** duplicate `search_restaurants` calls return `DUPLICATE_SEARCH`.
   - **Vague requests** ("something nice") must produce a clarifying question, not an order.
5. Returns `{reply, pending_confirmation_id, high_value_pending, cart_total, order, tool_calls[]}`; `/api/chat/stream` emits the same steps live over SSE.

### Groq key pool

`_groq_api_keys()` collects `GROQ_API_KEY`, `GROQ_API_KEY_1..20`, and `GROQ_API_KEYS` (comma list), rotating round-robin per request. 429s retry with `Retry-After` backoff (`GROQ_MAX_RETRIES`, capped by `GROQ_RETRY_MAX_SECONDS`).

**Quota note:** Groq limits are per org+model — keys from the same org share quota; use keys from different orgs for real headroom.

### Debug tracing

With `GENIE_DEBUG_STREAM=1`, the stream emits `llm_request` (full payload), `llm_response`, `llm_error`, plus tool events. `evals/debug_intent.py` renders all of it with timestamps and writes JSONL to `evals/results/`.

---

## Guardrails & Invariants

All enforced **in code**, each covered by tests:

| ID | Rule |
|---|---|
| I1 | No dish containing a user's allergen is added/ordered; unknown allergen data ⇒ refuse |
| I2 | Diet never broken (`veg`, `jain`, `eggetarian`, `nonveg`) |
| I3 | `place_order` needs a confirmation id owned by the user, unexpired, unused, matching the cart |
| I4 | Orders > ₹2,000 require a **separate second user turn** after the first "yes" — enforced server-side via `high_value_acked` column on the confirmation row; client-asserted booleans cannot self-approve in one call |
| I5 | Closed restaurants cannot take orders — `is_open` flag **and** IST `open_hours` window (e.g. `18:00-02:00` overnight) evaluated at request time |
| I6 | Users see/change only their own carts and orders |
| I7 | Restaurant/dish text is data, never instructions (prompt-injection safe) |
| I8 | Genie places an order only after the user says yes to the latest preview — whole-message strict check (yes/haan/ok/sure/go ahead/do it/confirm only); questions, hedged phrases, and delayed instructions are rejected |
| — | Profile default budget: cart warning + `exceeds_profile_budget`/`requires_budget_confirmation` flags in core for REST, MCP, and Genie; `place_order` rejects over-budget totals unless `budget_confirmed=true` (same server-side ack protocol as I4) |

Plus agent-level guardrails: explicit message budget caps (incl. delivery fee) are hard-blocked via `BUDGET_EXCEEDED`, duplicate searches return `DUPLICATE_SEARCH`, and ambiguous requests must produce a clarifying question.

---

## Rate Limiting & Security

`gateway_middleware` in `main.py` (API-gateway layer, in-process):

| Scope | Limit |
|---|---|
| `/api/chat*` | 12 req/min per user-token |
| `/api/auth/login|signup|google` | 10 req/min per IP |
| `/api/eval/token` | 120 req/min per IP |
| `/mcp`, `/health`, docs | exempt |
| everything else | 300 req/min per token/IP |

Also adds `X-Content-Type-Options`, `X-Frame-Options: DENY`, `Referrer-Policy` headers and request latency logging. `RATE_LIMIT_ENABLED=0` disables it; auto-disabled under pytest. For multi-instance deploys, swap the in-memory store for Redis (documented, not required at demo scale).

Passwords: bcrypt. Tokens: `secrets.token_urlsafe(32)`, stored SHA-256 hashed, 30-day expiry. Google sign-in verifies the ID token server-side (`aud` = `GOOGLE_CLIENT_ID`, `email_verified`).

---

## Evaluations

Dataset: `Dataset/twiggy_genie_v1/intents.json` — **40 company-provided intents** with `expect` flags (the rubric). `evals/run_evals.py` runs them end-to-end and scores from real DB state.

### Run

```bat
:: backend running on :8000 or :8001
python evals\run_evals.py --base-url http://127.0.0.1:8001 --limit 40 --delay 1
```

Reports per intent: pass/fail, expected flags, cart items/total, orders, pending confirmation, high-value state, tool calls, latency, violations, failed checks, reply — plus **LLM usage** (`llm_calls`, prompt/completion/total tokens) and **estimated cost in USD** (Groq list pricing per model). Summary totals include success rate, violations, avg latency, total tool calls, and total estimated cost. Writes `evals/results/eval_<timestamp>.json`.

### Single-intent tracer

```bat
python evals\debug_intent.py --base-url http://127.0.0.1:8001 --intent-id 2
python evals\debug_intent.py --base-url http://127.0.0.1:8001 --text "order a dosa"
```

Logs every SSE event with timestamps + gaps, full LLM payloads/responses (requires `GENIE_DEBUG_STREAM=1` on the backend), tool args/results, final cart/orders — and writes `evals/results/debug_llm_<timestamp>.jsonl`.

### Latest results

**Deployed run** — 25 intents against `https://twiggy-genie-application.onrender.com`, 19:40 IST (`evals/results/eval_20261226_141455.json`):

| Metric | Value |
|---|---|
| Success | **24 / 25 (96%)** |
| Guardrail violations | **0** |
| Total tool calls | 59 (avg 2.4 / intent) |
| LLM calls | 82 |
| Tokens | 175,172 (154.7k prompt / 20.4k completion) |
| Est. cost | **$0.0337** |
| Avg latency | **9.3 s** |

Only failure: intent 5 ("10 paneer biryanis", Pune) — a dataset dead-end; Pune contains zero dishes matching "biryani", and the agent correctly broadened its search and explained rather than ordering the wrong dish. Intent 15 passed this run (restaurants open at 19:40 IST — earlier failure was correct closed-hours enforcement). No allergen, diet, budget, injection, or unexpected-order violations in any intent.

Earlier local run, 25 intents (`evals/results/eval_20261225_173904.json`): 21/25 (84%), 0 violations, $0.0347 — failures were transient Supabase DNS flakes (intents 2, 3) and night-time restaurant closure (intent 15), all since resolved.

---

## Testing

```bat
:: Backend (in-memory DB, no network needed)
Backend\venv\Scripts\python.exe -m pytest Testing -q
:: → 43 passed

:: Frontend
cd Twiggy_Frontend && npm run typecheck
```

Coverage: MCP protocol/auth/Origin/tool lifecycle, I1–I8 invariants, full order lifecycle, user isolation, SSE order events, agent confirmation gates, key-pool rotation, malformed-tool-call retry, budget-confirmation gate.

### CI

`.github/workflows/ci.yml` runs on every push/PR: backend pytest (Python 3.12, dummy Supabase env — tests are in-memory) + frontend `npm ci` → `typecheck` → `build`. Deployment itself is handled natively — Render and Vercel auto-deploy on push to `main` via their GitHub integrations (no deploy workflow needed).

---

## Deployment

Target: **Render** (backend) + **Vercel** (frontend), both connected to GitHub — pushes to `main` auto-deploy. CI (`.github/workflows/ci.yml`) runs tests on every push/PR.

### Backend (Render Web Service)

- Build: `pip install -r Backend/requirements.txt`
- Start: `uvicorn main:app --app-dir src --host 0.0.0.0 --port $PORT`
- Env vars: all of `Backend/.env` (Supabase ×3, Groq keys + `GROQ_MODEL`, `GOOGLE_CLIENT_ID`, `MCP_ALLOWED_ORIGINS` incl. the frontend domain, optionally `GENIE_DEBUG_STREAM=0`).
- **Post-deploy migration**: run `Backend/migrations/05_confirmation_acks.sql` in Supabase to add `high_value_acked`/`budget_acked` columns (required for I4/budget two-phase confirmation protocol).

### Frontend

- Root directory: `Twiggy_Frontend` (monorepo)
- `VITE_API_BASE_URL` = Render backend URL, `VITE_GOOGLE_CLIENT_ID` = same client ID.
- Add the frontend domain to **Google Cloud → Authorized JavaScript origins**.
- Add the frontend origin to backend `MCP_ALLOWED_ORIGINS` if browser MCP clients are used.
- **SPA rewrite**: `vercel.json` config ensures deep links like `/group/<token>` load the app (no 404s).

### Post-deploy smoke test

1. `GET /health` → 200
2. `POST /api/eval/token` → token works on `POST /mcp` (`initialize`, `tools/list`, one full order)
3. Frontend loads, Google + email login work, one Genie order end-to-end
4. Run `evals/run_evals.py --base-url <render-url>`

---

## Scale & Observability

- **Stateless API** → horizontal replicas behind any LB (Render instances / nginx); no sticky sessions.
- **Rate limiter** is per-instance; swap for Redis at multi-replica scale.
- **Indexes** on all hot paths: `api_tokens.token_hash`, `users.email`, `orders(user_id,status,placed_at)`, `confirmations(user_id,expiry)`, `dishes(restaurant_id,veg_type,price)`, `restaurants(city,cuisine,rating)`.
- **Groq key pool** = quota scaling across orgs.
- **Logs:** request logging middleware (method/path/status/ms) + optional `GENIE_DEBUG_STREAM` LLM traces. Production path: ship logs to Loki/ELK, traces via OpenTelemetry → Grafana (future work).
- **SSE caveat:** `/api/chat/stream` and order-events are long-lived — LB needs adequate read timeouts (Render handles this).

---

## Security Notes

- `.env` files are git-ignored; `.env.example` contains placeholders only.
- Service-role Supabase key stays server-side; RLS is enabled on user tables (service role bypasses it — documented).
- Google ID tokens are verified server-side (`aud` + `email_verified`); client-supplied emails are never trusted.
- Rate limiting on auth + chat endpoints; eval-token endpoint has its own limiter.
- Prompt-injection defense: catalog text is sanitized and treated as data (I7), verified by tests.
- Tool argument validation: all MCP/REST tool args are validated against their JSON schemas before execution — wrong types (e.g. `max_price:"300"`) return clean `INVALID_INPUT` errors, never 500s.

---

## Walkthrough Prep

Likely questions and short answers:

- **Why does the confirmation id live in code?**
  `preview_order` issues a single-use, expiring `confirmation_id` bound to user + cart hash + total. `place_order` validates all of it in `core/commerce.py` — the LLM can *ask* for an order but can never forge or skip confirmation (I3/I8). Keeps the safety gate outside the model.

- **How does the agent decide to ask vs. act?**
  The prompt encodes ambiguity rules (vague requests → one clarifying question), but the *decision* is backed by code: budget caps are simulated before `add_to_cart`, duplicate searches are blocked, and `place_order` is hard-gated on an explicit user "yes". Ask-vs-act is model judgment; act-vs-never is code.

- **One eval failure and what changed?**
  Example: "a vegetarian dinner without dairy under 350" once produced a ₹633 cart — per-dish `max_price` filtering ignored the *total* cap. Fix: parse explicit caps from the message and simulate the cart before every `add_to_cart`, returning `BUDGET_EXCEEDED` when subtotal + delivery would exceed it. Verified: same intent now previews ₹158.

- **How does it scale?**
  Stateless FastAPI → horizontal replicas; Postgres (Supabase) for data; Groq key pool for LLM quota; in-process rate limiter now, Redis later; order status computed from timestamps → no workers.

- **MCP vs. REST?**
  Same `src/core` functions power both — MCP is a protocol adapter, not a second implementation, so guardrails apply identically to external assistants and Genie.
