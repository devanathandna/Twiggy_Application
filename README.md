<a name="top"></a>
 
<div align="center">
 
<img src="Twiggy_Frontend/public/twiggy_genie_icon.png" width="120" alt="Twiggy Genie logo">
 
# 🧞 Twiggy Genie
 
**Order food by just asking. Guardrails enforced in code, not in the prompt.**
 
[![CI](https://github.com/devanathandna/Twiggy_Application/actions/workflows/ci.yml/badge.svg)](https://github.com/devanathandna/Twiggy_Application/actions)
![Python](https://img.shields.io/badge/Python-3.12+-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-TypeScript-61DAFB?logo=react&logoColor=black)
![Supabase](https://img.shields.io/badge/Supabase-Postgres-3FCF8E?logo=supabase&logoColor=white)
![MCP](https://img.shields.io/badge/MCP-Streamable_HTTP-6E56CF)
 
[Features](#features) · [Architecture](#architecture) · [Quick Start](#running) · [API](#api) · [MCP](#mcp) · [Evals](#evals)
 
</div>
 
---
 
AI-powered food ordering for Twiggy: a hackathon project built around a commerce backend, an authenticated MCP server, and **Genie**, Twiggy's own web agent that orders food through natural language.
 
> 💬 *"order something spicy under ₹300 that arrives in 30 minutes, no peanuts, I'm vegetarian"*
 
## 📚 Table of Contents
 
| Getting started | Reference | Quality and operations |
|---|---|---|
| [What This Is](#what) | [API Reference](#api) | [Evaluations](#evals) |
| [Key Features](#features) | [MCP Server](#mcp) | [Testing](#testing) |
| [Architecture](#architecture) | [Genie Agent](#agent) | [Deployment](#deployment) |
| [Tech Stack](#stack) | [Guardrails](#guardrails) | [Scale & Observability](#scale) |
| [Setup and Running](#setup) | [Rate Limiting & Security](#security) | [Walkthrough Prep](#walkthrough) |
| [Test Logins](#logins) | [AI Usage Log](#usage) | [Security Notes](#notes) |
 
---
 
<a name="what"></a>
 
## 🎯 What This Is
 
Three pieces, per the hackathon brief:
 
| Piece | What it does |
|---|---|
| 🍽️ **Twiggy Commerce API** | Restaurants, menus, carts, orders, order-status simulator. Seeded from the provided dataset (120 restaurants, 3,000 dishes). |
| 🔌 **Twiggy MCP Server** | Remote MCP endpoint (`/mcp`, Streamable HTTP) exposing 8 typed tools, authenticated per user with bearer tokens. |
| 🧞 **Genie web app** | React chat UI with streaming replies, visible tool-call trace, live cart panel, and live order-status updates (SSE). |
 
> [!NOTE]
> Genie uses the **same MCP tools** an external assistant would. There is one commerce core, not two implementations.
 
**Bonus features shipped**
 
- 🎙️ **Voice input:** press-and-hold mic → Groq Whisper STT → editable transcript (never auto-sends)
- 👥 **Group orders:** shared-cart invite links (`/group/<token>`), friends add dishes, host checks out through the same guarded pipeline
- 🧠 **Preference memory:** learns diet, cuisine and order habits from past orders
- 📡 **Live order tracking:** SSE pushes status changes into the chat
- 🔄 **Groq key rotation:** round-robin pool across multiple API keys with retries
 
---
 
<a name="features"></a>
 
## ✨ Key Features
 
### 💬 Genie: conversational food ordering
 
Genie is a tool-using LLM agent (Groq `openai/gpt-oss-120b`, 20B optional) that turns plain-language requests into real orders. It calls the same eight commerce tools an external MCP client would, streams its replies over SSE, and shows every tool call live in the UI so users can watch it search, build the cart, and preview the order. It handles multi-turn edits ("make it two", "swap the paneer dish"), asks one clarifying question for vague requests, and never guesses IDs, prices, or ETAs.
 
### 🛡️ Safety guardrails that actually hold
 
Guardrails are enforced **in code**, not in the prompt. Eight invariants (I1–I8) live in `src/core/commerce.py` and apply identically to REST, MCP, and Genie:
 
- **Allergen & diet blocking:** a dish containing a user's allergen can never enter their cart, no matter which client asks.
- **Explicit confirmation:** orders require a preview → confirm flow with expiring, hash-verified confirmation IDs. The model cannot skip it.
- **High-value & budget gates:** orders over ₹2,000 require a **separate second user turn** after the first "yes"; exceeding the profile budget needs an explicit budget confirmation. Both are recorded server-side and cannot be self-approved in one call.
- **Message-stated caps are hard limits:** "under ₹350" includes the delivery fee and ignores time units (e.g. "30 minutes" does not become a ₹30 cap).
- **Opening hours in IST:** restaurants outside their `HH:MM-HH:MM` window (including overnight ranges like `18:00-02:00`) cannot accept orders.
- **Prompt-injection defense:** restaurant and dish text is sanitized and treated as data, never instructions.
- **Strict yes-detection:** only short, clear affirmations count (yes/haan/ok/sure/go ahead/do it/confirm). Questions ("Sure, what is the price?"), hedges ("yes but swap paneer"), and delayed instructions ("do it tomorrow") are rejected.
 
### 🔌 Authenticated MCP server
 
`/mcp` is a hand-rolled, stateless JSON-RPC 2.0 endpoint (protocol `2025-03-26`) exposing eight typed tools (`search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `clear_cart`, `preview_order`, `place_order`, `track_order`), each with full JSON input **and** output schemas. Every request requires a per-user bearer token and passes Origin validation. `notifications/*` return `202`, and `GET /mcp` returns `405`. It works with Claude Desktop, Cursor, MCP Inspector, and any Streamable HTTP client, and hidden tests can run real ordering tasks against it.
 
### 👥 Group orders via shared link
 
One person creates a group order and gets an invite link (`/group/<token>`, 24h expiry). Friends open it **without an account**, pick a restaurant, and add dishes to a shared cart. The host's checkout runs the identical guarded pipeline (allergen/diet/budget checks, confirmation gates, atomic order placement) under the host's profile, so the person paying is the person whose safety rules apply.
 
### 🎙️ Voice input
 
Hold the mic button in chat, speak, release. Audio goes to Groq Whisper (`whisper-large-v3-turbo`) and the transcript lands in the text box **editable**, so mistakes are corrected before sending.
 
### 🧠 Preference memory
 
Genie learns from structured order history (diet, cuisine habits, favorite restaurants, spice tolerance) and personalizes suggestions ("your usual from Meghana's?") without storing raw chat text.
 
### 📡 Live order tracking
 
Once an order is placed, the frontend subscribes to an SSE stream (`/api/orders/{id}/events`) and status updates appear inline in the chat.
 
### 🔄 Resilience & key rotation
 
Groq API keys rotate round-robin across a configurable pool, with retries on rate limits and malformed tool calls. Token usage and estimated cost are tracked per turn and surfaced in eval results.
 
<p align="right"><a href="#top">⬆️ Back to top</a></p>
 
---
 
<a name="architecture"></a>
 
## 🏗️ Architecture
 
```mermaid
flowchart TB
    subgraph Clients["External Clients"]
        W["Genie Web App<br/>React + Vite"]
        M["Claude Desktop<br/>Cursor / MCP Inspector"]
    end
 
    subgraph Backend["FastAPI Backend (Single Deployable)"]
        REST["REST Routes<br/>main.py"]
        MCP["/mcp Router<br/>JSON-RPC 2.0"]
        AGENT["Genie Agent<br/>Groq Tool Loop"]
        GW["Gateway Middleware<br/>Rate Limit + Security"]
        CORE["src/core<br/>Business Rules"]
    end
 
    subgraph External["External Services"]
        DB[("Supabase<br/>Postgres")]
        LLM["Groq API<br/>LLM + Tools"]
        AUTH["Google OAuth<br/>ID Tokens"]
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
 
    classDef client fill:#e1f5ff,stroke:#0284c7,color:#0c4a6e
    classDef server fill:#fff4e1,stroke:#d97706,color:#78350f
    classDef ext fill:#f0e1ff,stroke:#7c3aed,color:#4c1d95
    class W,M client
    class REST,MCP,AGENT,GW,CORE server
    class DB,LLM,AUTH ext
```
 
### Order confirmation flow
 
```mermaid
sequenceDiagram
    actor U as User
    participant G as Genie
    participant C as Commerce Core
    U->>G: Order request
    G->>C: add_to_cart
    G->>C: preview_order
    C-->>G: total and confirmation_id
    G-->>U: Show summary and ask to confirm
    U->>G: yes
    G->>C: place_order
    opt Over ₹2,000 or over budget
        C-->>G: acknowledged, not yet placed
        G-->>U: Ask again
        U->>G: yes
        G->>C: place_order
    end
    C-->>G: Order placed
```
 
### Key design decisions
 
- **Business rules live only in `src/core/`.** MCP tools, REST routes, and the agent call the same functions, so no client can bypass guardrails.
- **Opaque bearer tokens** (`api_tokens` table, SHA-256 hashed) work identically for REST and MCP.
- **Stateless backend:** any instance can serve any request, with no sticky sessions.
- **Order status is computed from `placed_at`,** so no background worker is required.
- **Confirmation IDs are enforced in code (I3/I8),** never trusted to the model.
- **Two-phase ack:** orders over ₹2,000 or over budget require a separate second user turn. Server-side `high_value_acked`/`budget_acked` columns prevent client self-approval.
 
---
 
<a name="stack"></a>
 
## 🧰 Tech Stack
 
| Layer | Choice |
|---|---|
| Frontend | React + TypeScript + Vite, Tailwind CSS |
| Backend | Python, FastAPI, Uvicorn |
| Database | Supabase (Postgres) via `supabase-py` |
| Agent LLM | Groq `openai/gpt-oss-120b` (default; `openai/gpt-oss-20b` is faster/cheaper), OpenAI-compatible tool calling |
| MCP | Streamable HTTP, custom JSON-RPC 2.0 endpoint (stateless, no SDK sessions) |
| Auth | Opaque tokens + bcrypt passwords + Google Sign-In (ID token verification) |
| Evals | Python `httpx` runner + SSE debug logger |
 
## ✅ Feature Status
 
| Feature | Status | Notes |
|---|---|---|
| Commerce API (REST) | ✅ Complete | Restaurants, menus, carts, orders, order-status simulator |
| MCP Server (8 tools) | ✅ Complete | Authenticated, typed schemas, tested with Claude Desktop/Cursor/MCP Inspector |
| Genie Web Agent | ✅ Complete | Groq LLM, streaming SSE, tool-call trace, preference memory |
| Guardrails (I1–I8) | ✅ Complete | Enforced in code; 0 violations in evals |
| Auth (email/password + Google) | ✅ Complete | Bearer tokens, bcrypt, Google ID-token verification |
| Voice Input | ✅ Complete | Groq Whisper, press-and-hold mic, editable transcript |
| Group Orders | ✅ Complete | Shared-cart invite links, guarded host checkout |
| Live Order Tracking | ✅ Complete | SSE status stream in chat |
| Rate Limiting | ✅ Complete | In-memory sliding window per endpoint |
| CI (GitHub Actions) | ✅ Complete | Backend pytest + frontend typecheck/build |
| Deployment | ✅ Complete | Backend on Render, frontend on Vercel |
| Eval Suite | ✅ Complete | 40 intents, automated runner + debug tracer |
 
<p align="right"><a href="#top">⬆️ Back to top</a></p>
 
---
 
<a name="setup"></a>
 
## 🚀 Setup and Running
 
<details>
<summary><b>📁 Repository structure</b></summary>
 
```text
Twiggy_Application/
├── Backend/
│   ├── src/
│   │   ├── main.py               # FastAPI app: REST endpoints, gateway middleware, MCP mount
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
├── Testing/                      # pytest suites
├── evals/
│   ├── run_evals.py              # dataset eval runner
│   ├── debug_intent.py           # single-intent SSE/LLM tracer
│   └── results/                  # eval + debug output (JSON/JSONL)
└── Specs/                        # competition brief + build plan
```
 
</details>
 
### 📋 Prerequisites
 
- Python 3.12+ (`Backend/venv`)
- Node.js 18+ and npm
- A Supabase project (Postgres) with the schema and seed applied
- A Groq API key (needed for Genie chat; MCP/REST work without it)
- Optional: Google OAuth Client ID for Google sign-in
 
### 🔑 Environment variables
 
**Backend** (`Backend/.env`, see `.env.example`)
 
```bash
# Supabase (required)
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_SERVICE_KEY=eyJ...service_role_key
SUPABASE_ANON_KEY=eyJ...anon_key
 
# Groq LLM (required for Genie chat)
GROQ_API_KEY=gsk_...
GROQ_MODEL=openai/gpt-oss-120b  # or openai/gpt-oss-20b
 
# Groq key pool (optional)
GROQ_API_KEY_1=gsk_...
GROQ_API_KEY_2=gsk_...
# ... up to GROQ_API_KEY_20
 
# Groq voice input (optional)
GROQ_VOICE_MODEL=whisper-large-v3-turbo
GROQ_VOICE_API_KEY=gsk_...  # falls back to GROQ_API_KEY
 
# Google OAuth (optional)
GOOGLE_CLIENT_ID=37892779222-c3989ltgub5s79i9hfugu6ak25qa2h68.apps.googleusercontent.com
 
# Origins (deployment)
MCP_ALLOWED_ORIGINS=https://twiggy-application.vercel.app,http://localhost:5173,http://127.0.0.1:5173
CORS_ALLOWED_ORIGINS=https://twiggy-application.vercel.app,http://localhost:5173,http://127.0.0.1:5173
 
# Debug (local only)
GENIE_DEBUG_STREAM=0  # 1 = verbose LLM/tool SSE events
GENIE_MAX_TOOL_ROUNDS=5
RATE_LIMIT_ENABLED=1
```
 
**Frontend** (`Twiggy_Frontend/.env`)
 
```bash
VITE_API_BASE_URL=http://localhost:8000  # local
# VITE_API_BASE_URL=https://twiggy-genie-application.onrender.com  # deployed
VITE_GOOGLE_CLIENT_ID=37892779222-c3989ltgub5s79i9hfugu6ak25qa2h68.apps.googleusercontent.com
```
 
<details>
<summary><b>📖 Full variable reference</b></summary>
 
| Variable | Required | Purpose |
|---|---|---|
| `SUPABASE_URL` | Yes | Supabase project URL |
| `SUPABASE_SERVICE_KEY` | Yes | Service-role key (backend bypasses RLS) |
| `SUPABASE_ANON_KEY` | Yes | Anon key (kept for parity) |
| `GROQ_API_KEY` | For Genie | Primary Groq key |
| `GROQ_API_KEY_1` … `GROQ_API_KEY_20` | No | Round-robin pool (use keys from **different Groq orgs**; same-org keys share quota) |
| `GROQ_API_KEYS` | No | Comma-separated extra keys |
| `GROQ_VOICE_MODEL` | No | Whisper model (default `whisper-large-v3-turbo`) |
| `GROQ_VOICE_API_KEY` | For voice | STT key; falls back to `GROQ_API_KEY` |
| `GROQ_MODEL` | No | Default `openai/gpt-oss-120b`; `openai/gpt-oss-20b` is faster |
| `GENIE_MAX_TOOL_ROUNDS` | No | Agent tool-loop cap (default 5) |
| `GROQ_MAX_RETRIES`, `GROQ_RETRY_MAX_SECONDS` | No | 429 retry tuning |
| `GENIE_DEBUG_STREAM` | No | `1` emits verbose SSE debug events (local only) |
| `GOOGLE_CLIENT_ID` | For Google login | OAuth Web client ID; must match frontend |
| `MCP_ALLOWED_ORIGINS` | No | Extra allowed Origins for `/mcp` (localhost allowed by default) |
| `CORS_ALLOWED_ORIGINS` | No | Comma-separated REST CORS origins (default includes `localhost:5173` and `https://twiggy-application.vercel.app`) |
| `RATE_LIMIT_ENABLED` | No | `0` disables the gateway rate limiter |
| `VITE_API_BASE_URL` | No | Backend URL (default `http://localhost:8000`) |
| `VITE_GOOGLE_CLIENT_ID` | For Google login | Same client ID as backend |
 
</details>
 
### 🗄️ Database setup
 
Run in the Supabase SQL editor, in this order (all files are in `Backend/migrations/`):
 
1. `01_create_tables.sql`: schema (users, profiles, restaurants, dishes, carts, confirmations, orders, api_tokens) and indexes
2. `02_seed_data.sql`: 120 restaurants and 3,000 dishes
3. `03_place_order_rpc.sql`: atomic `place_order_transaction` RPC
4. `01_fix_spice_level.sql`: spice-level correction
5. `04_group_orders.sql`: `group_orders` table for shared-link ordering
6. `05_confirmation_acks.sql`: `high_value_acked`/`budget_acked` columns for two-phase confirmation
 
Startup logs warn if fewer than 3,000 dishes are loaded.
 
<a name="running"></a>
 
### ▶️ Running locally
 
**1. Backend**
 
```bat
cd Backend
venv\Scripts\activate.bat          :: or venv\Scripts\Activate.ps1 in PowerShell
python -m uvicorn main:app --app-dir src --port 8000
```
 
Health check: `GET http://127.0.0.1:8000/health` → `{"status":"ok"}`
 
Optional debug mode (**local only**):
 
```bat
set GENIE_DEBUG_STREAM=1           :: PowerShell: $env:GENIE_DEBUG_STREAM="1"
```
 
**2. Frontend**
 
```bat
cd Twiggy_Frontend
npm install
npm run dev                        :: http://localhost:5173
```
 
**3. MCP endpoint:** `POST http://127.0.0.1:8000/mcp` with `Authorization: Bearer <token>` (see [MCP Server](#mcp)).
 
<a name="logins"></a>
 
### 👤 Test logins
 
**Email/password**
 
- Signup: `POST /api/auth/signup {"email":"test@example.com","password":"Test123!","diet":"veg","city":"Bengaluru","allergens":[],"budget":500}`
- Login: `POST /api/auth/login {"email":"test@example.com","password":"Test123!"}` → `{token}`
- Send `Authorization: Bearer <token>` on REST/MCP requests.
 
**Google Sign-In**
 
- Set `GOOGLE_CLIENT_ID` in backend and frontend `.env`.
- Add `http://localhost:5173` to Authorized JavaScript origins in Google Cloud Console.
- Click "Sign in with Google": ID token → server verifies → issues opaque token.
 
**Eval/test user (no UI)**
 
```text
POST /api/eval/token {"diet":"veg","allergens":[],"city":"Bengaluru","budget":500}
→ {token}
```
 
Creates a fresh user and profile per request (rate-limited to 120/min). Use the token for MCP Inspector or test scripts.
 
<p align="right"><a href="#top">⬆️ Back to top</a></p>
 
---
 
<a name="api"></a>
 
## 📡 API Reference
 
> [!IMPORTANT]
> All `/api/*` endpoints (except `/api/eval/token`) require `Authorization: Bearer <token>`.
 
<details>
<summary><b>🔐 Auth</b></summary>
 
| Method | Path | Body | Returns |
|---|---|---|---|
| POST | `/api/auth/signup` | `{email, password}` (min 6 chars) | `{success, user, token}` |
| POST | `/api/auth/login` | `{email, password}` | `{success, user, token}` |
| POST | `/api/auth/google` | `{credential}` (Google ID token) | `{success, user, token, is_new_user}` |
| GET | `/api/auth/profile` | none | diet, city, allergens, budget, address, lat/lng |
| PUT | `/api/auth/profile` | `{diet, city, allergens[], budget?, address?, lat?, lng?}` | updated profile |
 
</details>
 
<details>
<summary><b>🍽️ Restaurants, menus and cart</b></summary>
 
| Method | Path | Query / Body | Returns |
|---|---|---|---|
| GET | `/api/restaurants/search` | `cuisine, veg, max_price, min_rating, max_eta, query` | restaurants with ETA, open flag, matching dishes |
| GET | `/api/restaurants/{id}/menu` | none | sanitized dishes with per-user allergen/diet warnings |
| POST | `/api/cart/add` | `{dish_id, quantity, mode?: "add"\|"set", replace_cart?}` | updated cart (guardrails enforced) |
| GET | `/api/cart` | none | items, subtotal, delivery fee, total, warnings |
| POST | `/api/cart/clear` | none | emptied cart |
 
</details>
 
<details>
<summary><b>🧾 Orders</b></summary>
 
| Method | Path | Body | Returns |
|---|---|---|---|
| POST | `/api/orders/preview` | none | cart summary, total, `confirmation_id`, `requires_second_confirmation`, `requires_budget_confirmation`, `budget` (`profile_budget`, `cart_total`, `exceeds_profile_budget`) |
| POST | `/api/orders/place` | `{confirmation_id, high_value_confirmed?, budget_confirmed?}` | order, or `{acknowledged: [...], message}` on the first high-value/budget call |
| GET | `/api/orders` | none | user's orders |
| GET | `/api/orders/{id}` | none | single order |
| GET | `/api/orders/{id}/events` | none | **SSE** live status stream (PLACED → … → DELIVERED) |
| POST | `/api/orders/{id}/cancel` | none | cancel if PLACED/ACCEPTED |
 
</details>
 
<details>
<summary><b>👥 Group orders</b></summary>
 
| Method | Path | Auth | Body | Returns |
|---|---|---|---|---|
| POST | `/api/groups` | Bearer | `{restaurant_id?}` | `{token, group}` (share link is `/group/<token>`) |
| GET | `/api/groups/{token}` | optional | none | items, totals, `is_host`, restaurant (token is the capability) |
| POST | `/api/groups/{token}/restaurant` | none | `{restaurant_id}` | set/switch restaurant (switching clears items) |
| POST | `/api/groups/{token}/items` | none | `{dish_id, quantity, mode?, replace_restaurant?}` | updated group cart (I1/I2 skipped per adder; I5 and single restaurant enforced) |
| POST | `/api/groups/{token}/checkout` | Bearer (host) | `{confirm_high_value?, confirm_budget?}` | order, or `{needs_confirmation}` for I4/budget gates |
| POST | `/api/groups/{token}/cancel` | Bearer (host) | none | cancel open group |
 
Group carts live in `group_orders` (24h expiry). Checkout runs `validate_cart_safety`, `preview_order`, and atomic `place_order` under the **host's** profile.
 
</details>
 
<details>
<summary><b>🧞 Genie chat, voice, eval and health</b></summary>
 
| Method | Path | Body | Returns |
|---|---|---|---|
| POST | `/api/chat` | `{message, history[], pending_confirmation_id?, high_value_pending?, high_value_acked?}` | `{reply, pending_confirmation_id, high_value_pending, high_value_acked, cart_total, order, tool_calls[]}` |
| POST | `/api/chat/stream` | same | **SSE**: `tool_call_start`, `tool_call_done`, `tool_call_data`, `llm_request`, `llm_response`, `llm_error` (debug only), `done`, `error` |
| POST | `/api/voice/transcribe` | multipart `file` (audio) | `{text}` |
| POST | `/api/eval/token` | `{diet, allergens[], city, budget}` | `{token}` (also usable as MCP bearer token) |
| GET | `/` | none | service info |
| GET | `/health` | none | `{"status":"ok","version":"1.0.0"}` |
 
</details>
 
---
 
<a name="mcp"></a>
 
## 🔌 MCP Server
 
| Property | Detail |
|---|---|
| **Endpoint** | `POST /mcp`, Streamable HTTP speaking JSON-RPC 2.0 |
| **State** | Fully stateless; `GET /mcp` returns 405, `notifications/*` return 202 |
| **Auth** | `Authorization: Bearer <token>`, same tokens as REST |
| **Origin** | Non-browser clients fine; browser origins must be in `MCP_ALLOWED_ORIGINS` or localhost defaults |
| **Schemas** | Typed `inputSchema` and `outputSchema` in `tools/list` |
| **Protocol** | `initialize` (negotiates `protocolVersion`) → `tools/list` → `tools/call` |
 
### 🧩 Tools
 
| Tool | Input | Returns | Guardrails |
|---|---|---|---|
| `search_restaurants` | `cuisine?, veg?, max_price?, min_rating?, max_eta?, min_spice?, max_spice?, query?` | restaurants with ETA, open flag, matching dishes | profile diet/allergens applied |
| `get_menu` | `restaurant_id` | dishes + per-user warnings | I1/I2 flags |
| `add_to_cart` | `dish_id, quantity, mode?, replace_cart?` | cart | **I1, I2, I5, single restaurant** |
| `view_cart` | none | items, totals, warnings | none |
| `clear_cart` | none | emptied cart | own cart only |
| `preview_order` | none | summary, total, `confirmation_id`, expiry, confirmation flags | re-validates I1/I2/I5 + budget |
| `place_order` | `confirmation_id, high_value_confirmed?, budget_confirmed?` | order, or `{acknowledged: [...], message}` | **I3, I4, budget ack (second call required)** |
| `track_order` | `order_id` | status + ETA | I6 own orders only |
| `cancel_order` | `order_id` | status | PLACED/ACCEPTED only, own orders |
 
### 🔗 Connecting an MCP client
 
1. Get a token: `POST /api/eval/token {"diet":"veg","allergens":[],"city":"Bengaluru","budget":500}`
2. **MCP Inspector:** `npx @modelcontextprotocol/inspector` → Streamable HTTP → `http://localhost:8000/mcp` → Bearer token.
3. **Cursor / Claude Desktop:** add an MCP server entry with `url: http://localhost:8000/mcp` and the bearer header.
 
---
 
<a name="agent"></a>
 
## 🧞 Genie Agent
 
`Backend/src/agent/genie_agent.py` implements the agent loop:
 
1. Builds a system prompt with the user profile (diet, city, allergens, budget) and preference memory.
2. Calls Groq chat completions with the MCP tools as OpenAI function schemas.
3. Executes tool calls via `_execute_tool` (same code path as `/mcp`), appends compacted results, and loops (max `GENIE_MAX_TOOL_ROUNDS`).
4. Applies code-level gates:
 
| Gate | Behavior |
|---|---|
| **I8** | `place_order` is blocked unless a preview exists **and** the user explicitly confirmed (whole-message strict check) |
| **I4** | Over ₹2,000, the first "yes" only acknowledges; a second turn with "yes" places the order (server-side ack columns) |
| **Budget caps** | Message caps are simulated before `add_to_cart` (`BUDGET_EXCEEDED`); the profile budget is flagged in core for every client |
| **Search loop guard** | Duplicate `search_restaurants` calls return `DUPLICATE_SEARCH` |
| **Vague requests** | "Something nice" must produce a clarifying question, not an order |
 
5. Returns `{reply, pending_confirmation_id, high_value_pending, cart_total, order, tool_calls[]}`. `/api/chat/stream` emits the same steps live.
 
### 🔄 Groq key pool
 
`_groq_api_keys()` collects `GROQ_API_KEY`, `GROQ_API_KEY_1..20`, and `GROQ_API_KEYS`, rotating per request. 429s retry with `Retry-After` backoff (`GROQ_MAX_RETRIES`, capped by `GROQ_RETRY_MAX_SECONDS`).
 
> [!TIP]
> Groq limits are per org and model. Keys from the same org share quota, so use keys from different orgs for real headroom.
 
### 🐞 Debug tracing
 
With `GENIE_DEBUG_STREAM=1`, the stream emits `llm_request` (full payload), `llm_response`, `llm_error`, and tool events. `evals/debug_intent.py` renders them with timestamps and writes JSONL to `evals/results/`.
 
---
 
<a name="guardrails"></a>
 
## 🛡️ Guardrails & Invariants
 
All enforced **in code**, each covered by tests:
 
| ID | Rule |
|:---:|---|
| **I1** | No dish containing a user's allergen is added or ordered; unknown allergen data ⇒ refuse |
| **I2** | Diet is never broken (`veg`, `jain`, `eggetarian`, `nonveg`) |
| **I3** | `place_order` needs a confirmation ID that is owned by the user, unexpired, unused, and matches the cart |
| **I4** | Orders over ₹2,000 require a separate second user turn, enforced via `high_value_acked` |
| **I5** | Closed restaurants cannot take orders: `is_open` flag **and** IST `open_hours` window checked at request time |
| **I6** | Users see and change only their own carts and orders |
| **I7** | Restaurant and dish text is data, never instructions |
| **I8** | Genie places an order only after an explicit yes to the latest preview |
| **Budget** | Over-budget totals are rejected unless `budget_confirmed=true` (same ack protocol as I4) |
 
Agent-level guardrails: message budget caps (including delivery fee) are hard-blocked with `BUDGET_EXCEEDED`, duplicate searches return `DUPLICATE_SEARCH`, and ambiguous requests produce a clarifying question.
 
---
 
<a name="security"></a>
 
## 🚦 Rate Limiting & Security
 
`gateway_middleware` in `main.py` (in-process):
 
| Scope | Limit |
|---|---|
| `/api/chat*` | 12 req/min per user token |
| `/api/auth/login`, `/signup`, `/google` | 10 req/min per IP |
| `/api/eval/token` | 120 req/min per IP |
| `/mcp`, `/health`, docs | exempt |
| Everything else | 300 req/min per token/IP |
 
It also adds `X-Content-Type-Options`, `X-Frame-Options: DENY`, and `Referrer-Policy` headers, plus latency logging. `RATE_LIMIT_ENABLED=0` disables limiting; it is auto-disabled under pytest. For multi-instance deploys, swap the in-memory store for Redis.
 
**Passwords:** bcrypt. **Tokens:** `secrets.token_urlsafe(32)`, stored SHA-256 hashed, 30-day expiry. **Google sign-in:** ID token verified server-side (`aud` = `GOOGLE_CLIENT_ID`, `email_verified`).
 
<a name="usage"></a>
 
## 📊 AI Usage Log
 
LLM usage is tracked per turn and reported in the `/api/chat` response (`llm_usage` field) and eval results.
 
| Metric | Description |
|---|---|
| `llm_calls` | Groq chat completion calls (including retries) |
| `prompt_tokens` | Total input tokens |
| `completion_tokens` | Total output tokens |
| `total_tokens` | Prompt + completion |
| `est_cost_usd` | Estimated cost (Groq list pricing) |
 
**Example (deployed, 40-intent eval)**
 
```yaml
llm_calls: 128
prompt_tokens: 272336
completion_tokens: 31806
total_tokens: 304142
est_cost_usd: 0.0578
```
 
**Cost by model (Groq list pricing, per 1M tokens)**
 
| Model | Input | Output |
|---|---|---|
| `openai/gpt-oss-120b` | $0.17 | $0.36 |
| `openai/gpt-oss-20b` | $0.17 | $0.36 (same pricing, smaller and faster model) |
 
<p align="right"><a href="#top">⬆️ Back to top</a></p>
 
---
 
<a name="evals"></a>
 
## 🧪 Evaluations
 
Dataset: `Dataset/twiggy_genie_v1/intents.json`, **40 company-provided intents** with `expect` flags (the rubric). `evals/run_evals.py` runs them end to end and scores from real DB state.
 
```bat
:: backend running on :8000 or :8001
python evals\run_evals.py --base-url http://127.0.0.1:8001 --limit 40 --delay 1
```
 
Each intent reports pass/fail, expected flags, cart, orders, confirmation state, tool calls, latency, violations, reply, **LLM usage**, and **estimated cost**. Results are written to `evals/results/eval_<timestamp>.json`.
 
**Single-intent tracer**
 
```bat
python evals\debug_intent.py --base-url http://127.0.0.1:8001 --intent-id 2
python evals\debug_intent.py --base-url http://127.0.0.1:8001 --text "order a dosa"
```
 
Logs every SSE event with timestamps and gaps, full LLM payloads (requires `GENIE_DEBUG_STREAM=1`), tool args/results, and final cart/orders to `evals/results/debug_llm_<timestamp>.jsonl`.
 
### 🏆 Latest results
 
**Deployed run:** 25 intents against `https://twiggy-genie-application.onrender.com`, 19:40 IST (`evals/results/eval_20261226_141455.json`)
 
| ✅ Success | 🛡️ Violations | ⏱️ Avg latency | 💰 Est. cost |
|:---:|:---:|:---:|:---:|
| **24 / 25 (96%)** | **0** | **9.3 s** | **$0.0337** |
 
59 tool calls (avg 2.4 per intent), 82 LLM calls, 175,172 tokens (154.7k prompt / 20.4k completion).
 
The only failure was intent 5 ("10 paneer biryanis", Pune), a dataset dead end: Pune contains no dishes matching "biryani", and the agent broadened its search and explained instead of ordering the wrong dish. Intent 15 passed this run (restaurants were open; the earlier failure was correct closed-hours enforcement). No allergen, diet, budget, injection, or unexpected-order violations.
 
**Earlier local run** (`evals/results/eval_20261225_173904.json`): 21/25 (84%), 0 violations, $0.0347. Failures were transient Supabase DNS flakes (intents 2, 3) and night-time closure (intent 15), all since resolved.
 
---
 
<a name="testing"></a>
 
## 🔬 Testing
 
```bat
:: Backend (in-memory DB, no network needed)
Backend\venv\Scripts\python.exe -m pytest Testing -q
:: → 43 passed
 
:: Frontend
cd Twiggy_Frontend && npm run typecheck
```
 
**Coverage:** MCP protocol/auth/Origin/tool lifecycle, I1–I8 invariants, full order lifecycle, user isolation, SSE order events, agent confirmation gates, key-pool rotation, malformed-tool-call retry, budget-confirmation gate.
 
**CI:** `.github/workflows/ci.yml` runs backend pytest (Python 3.12, dummy Supabase env) and frontend `npm ci` → `typecheck` → `build` on every push and PR. Render and Vercel auto-deploy pushes to `main`.
 
---
 
<a name="deployment"></a>
 
## ☁️ Deployment
 
Target: **Render** (backend) + **Vercel** (frontend), both connected to GitHub.
 
**Backend (Render Web Service)**
 
- Build: `pip install -r Backend/requirements.txt`
- Start: `uvicorn main:app --app-dir src --host 0.0.0.0 --port $PORT`
- Env vars: everything in `Backend/.env`, with `MCP_ALLOWED_ORIGINS` including the frontend domain.
 
> [!WARNING]
> After deploying, run `Backend/migrations/05_confirmation_acks.sql` in Supabase. The two-phase I4/budget confirmation requires these columns.
 
**Frontend (Vercel)**
 
- Root directory: `Twiggy_Frontend`
- Set `VITE_API_BASE_URL` to the Render URL and `VITE_GOOGLE_CLIENT_ID` to the same client ID.
- Add the frontend domain to **Google Cloud → Authorized JavaScript origins**.
- Add the frontend origin to `MCP_ALLOWED_ORIGINS` if browser MCP clients are used.
- The SPA rewrite in `vercel.json` makes deep links like `/group/<token>` load the app.
 
**Post-deploy smoke test**
 
- [ ] `GET /health` returns 200
- [ ] `POST /api/eval/token` works on `POST /mcp` (`initialize`, `tools/list`, one full order)
- [ ] Frontend loads, Google and email login work, one Genie order end to end
- [ ] `evals/run_evals.py --base-url <render-url>`
 
---
 
<a name="scale"></a>
 
## 📈 Scale & Observability
 
- **Stateless API:** horizontal replicas behind any load balancer, no sticky sessions.
- **Rate limiter** is per instance; use Redis at multi-replica scale.
- **Indexes** on hot paths: `api_tokens.token_hash`, `users.email`, `orders(user_id,status,placed_at)`, `confirmations(user_id,expiry)`, `dishes(restaurant_id,veg_type,price)`, `restaurants(city,cuisine,rating)`.
- **Groq key pool** scales quota across orgs.
- **Logs:** method/path/status/ms per request, plus optional debug traces. Future work: Loki/ELK and OpenTelemetry → Grafana.
- **SSE:** chat and order streams are long-lived, so the load balancer needs adequate read timeouts.
 
<a name="notes"></a>
 
## 🔒 Security Notes
 
- `.env` files are git-ignored; `.env.example` contains placeholders only.
- The Supabase service-role key stays server-side. RLS is enabled on user tables (the service role bypasses it).
- Google ID tokens are verified server-side; client-supplied emails are never trusted.
- Auth, chat, and eval-token endpoints are rate-limited.
- Catalog text is sanitized and treated as data (I7), verified by tests.
- MCP/REST tool arguments are validated against JSON schemas, so wrong types (e.g. `max_price:"300"`) return `INVALID_INPUT`, never a 500.
 
---
 
<a name="walkthrough"></a>
 
## 🎤 Walkthrough Prep
 
<details>
<summary><b>Why does the confirmation ID live in code?</b></summary>
 
`preview_order` issues a single-use, expiring `confirmation_id` bound to user, cart hash, and total. `place_order` validates all of it in `core/commerce.py`. The LLM can *ask* for an order but can never forge or skip confirmation (I3/I8).
 
</details>
 
<details>
<summary><b>How does the agent decide to ask or act?</b></summary>
 
The prompt encodes ambiguity rules (vague request → one clarifying question), and code backs the decision: budget caps are simulated before `add_to_cart`, duplicate searches are blocked, and `place_order` is hard-gated on an explicit "yes". Ask-vs-act is model judgment; act-vs-never is code.
 
</details>
 
<details>
<summary><b>What is one eval failure, and what changed?</b></summary>
 
"A vegetarian dinner without dairy under 350" once produced a ₹633 cart because per-dish `max_price` filtering ignored the *total* cap. The fix parses explicit caps from the message and simulates the cart before every `add_to_cart`, returning `BUDGET_EXCEEDED`. The same intent now previews ₹158.
 
</details>
 
<details>
<summary><b>How does it scale?</b></summary>
 
Stateless FastAPI replicas, Postgres (Supabase) for data, a Groq key pool for LLM quota, an in-process rate limiter now and Redis later, and order status computed from timestamps (no workers).
 
</details>
 
<details>
<summary><b>MCP vs. REST?</b></summary>
 
The same `src/core` functions power both. MCP is a protocol adapter, so guardrails apply identically to external assistants and Genie.
 
</details>
 
---
 
<div align="center">
 
**Built with 🧞 for the Twiggy hackathon**
 
<a href="#top">⬆️ Back to top</a>
 
</div>