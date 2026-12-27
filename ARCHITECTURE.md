# Twiggy Genie — Architecture

This document describes how the system is built, why it is built that way, and how each requirement maps to code. Read `README.md` for setup/run instructions; this file is the design reference.

---

## 1. System Context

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

**One core, three front doors.** REST endpoints, MCP tools, and the Genie agent all call the same `src/core` functions. There is no second implementation of business logic anywhere — this is the single most important architectural decision.

---

## 2. Component Map

| Component | File(s) | Responsibility |
|---|---|---|
| FastAPI app | `Backend/src/main.py` | All REST endpoints, gateway middleware, error handlers, MCP mount, SSE streams |
| Commerce core | `Backend/src/core/commerce.py` | search, menu, cart, preview, place, track, cancel — all guardrails |
| Auth core | `Backend/src/core/auth.py` | bcrypt passwords, opaque token issue/verify helpers, Google ID-token verification |
| Sanitizer | `Backend/src/core/sanitize.py` | strips untrusted catalog text (I7) |
| Errors | `Backend/src/core/errors.py` | `TwiggyError` hierarchy → stable JSON error codes |
| Data layer | `Backend/src/db/supabase_client.py` | all Postgres access (service role) |
| MCP server | `Backend/src/mcp_server/server.py` | `/mcp` JSON-RPC endpoint, 8 tool schemas + handlers |
| Genie agent | `Backend/src/agent/genie_agent.py` | LLM tool-loop, confirmation gates, key pool, retry, debug events |
| Group orders | `group_orders` table + `/api/groups*` routes + `/group/:token` screen | shared-cart bonus: token-capability invites, host-only checkout through the same guarded pipeline |
| Frontend | `Twiggy_Frontend/src/` | React UI: auth, onboarding, chat, cart panel, SSE client |
| Evals | `evals/run_evals.py`, `evals/debug_intent.py` | dataset runner + single-intent tracer |
| Tests | `Testing/` | pytest: invariants, MCP, e2e, agent |

---

## 3. Request Flows

### 3.1 Genie chat turn (`POST /api/chat` and `/api/chat/stream`)

```
user message
   │
   ▼
run_genie_turn(user_id, message, history, db)
   │  1. build messages: system prompt (profile + rules + preference memory)
   │     + last 4 history turns + user message
   │  2. loop ≤ GENIE_MAX_TOOL_ROUNDS:
   │       Groq chat.completions (tools=8 MCP schemas, tool_choice=auto)
   │         ├─ text reply            → done
   │         └─ tool_calls            → execute via _execute_tool (same as /mcp)
   │              ├─ code gates FIRST (I8 place_order, duplicate search, budget cap)
   │              ├─ commerce.*       → Supabase
   │              └─ append compacted result → next Groq call
   │  3. if rounds exhausted → one final "summarize" call (tool_choice=none)
   ▼
{reply, tool_calls[], cart, cart_preview, order,
 pending_confirmation_id, high_value_pending, model, llm_usage}
```

- `/api/chat` returns the result JSON.
- `/api/chat/stream` wraps the same function and emits every step as SSE: `tool_call_start`, `tool_call_done`, `tool_call_data`, `llm_request`, `llm_response`, `llm_error` (debug only), `done`, `error`.
- `llm_usage` carries token counts + estimated cost (Groq `usage` field × list pricing).

### 3.2 MCP tool call (`POST /mcp`)

Hand-rolled JSON-RPC 2.0 over plain POST — deliberately **stateless** (no MCP SDK session transport):

```
Authorization: Bearer <token>  (required on every request)
{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"add_to_cart","arguments":{...}}}
   │
   ▼
authenticate(token) → user_id          (api_tokens hash lookup)
_execute_tool(name, args, user_id, db) → core.commerce.*
   │
   ▼
{"jsonrpc":"2.0","id":1,"result":{"content":[...],"structuredContent":{...},"isError":false}}
```

Supported methods: `initialize` (protocolVersion negotiation), `notifications/*` (202, no body), `ping`, `tools/list` (typed `inputSchema` + `outputSchema` per tool), `tools/call`. `GET /mcp` → 405. Origin header checked against `MCP_ALLOWED_ORIGINS` + localhost defaults.

### 3.3 Order lifecycle

```
preview_order ──► confirmations row (id, cart_hash, total, expiry=10min, used_at=NULL,
                   high_value_acked=false, budget_acked=false)
place_order    ──► pending_order_acks checks high_value_acked/budget_acked columns
                   if acks pending and asserted flags present → update confirmation row,
                     return {acknowledged: [...], message} (repeat call required)
                   if all acks satisfied → validate_order_before_place: expiry, cart_hash,
                     total match, validate_cart_safety (I1/I2/I5 re-check)
                 ──► atomic place_order_transaction RPC (single-use confirmation)
                 ──► orders row (price snapshot, address, placed_at, eta)
track_order    ──► status computed from placed_at timeline (no worker)
                  PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED
cancel_order   ──► allowed only in PLACED/ACCEPTED
```

`GET /api/orders/{id}/events` streams status transitions over SSE (G3).

---

## 4. Data Model (Supabase/Postgres)

| Table | Key columns | Notes |
|---|---|---|
| `users` | id, email (unique), password_hash | bcrypt; OAuth users get random unusable hash |
| `profiles` | user_id PK→users, diet, city, allergens[], budget, address, lat/lng | diet ∈ veg/jain/eggetarian/nonveg |
| `restaurants` | id (R001–R120), city, cuisine, lat/lng, rating, is_open, open_hours | seeded |
| `dishes` | id (D0001–D3000), restaurant_id FK, veg_type, jain_friendly, spice_level, allergens[], price, prep_minutes | seeded |
| `carts` | user_id PK, restaurant_id, items JSONB, subtotal, delivery_fee, total, warnings JSONB | one active cart/user |
| `confirmations` | id, user_id, cart_hash, total, expiry, used_at, high_value_acked, budget_acked | single-use, 10-min TTL; ack columns for I4/budget two-phase confirmation protocol |
| `orders` | id, user_id, restaurant snapshot, items JSONB, totals, address, status, placed_at, eta, cancelled_at | price snapshot at order time |
| `api_tokens` | user_id, token_hash (unique), expires_at | SHA-256 of opaque token |

Indexes on all hot paths: `api_tokens.token_hash`, `users.email`, `orders(user_id,status,placed_at)`, `confirmations(user_id,expiry)`, `dishes(restaurant_id,veg_type,price)`, `restaurants(city,cuisine,rating)`. RLS enabled on user tables (backend uses service role, which bypasses RLS — documented trade-off).

---

## 5. Guardrails — where each invariant lives

| ID | Rule | Enforced in |
|---|---|---|
| I1 | No allergen dish added/ordered; unknown allergen data ⇒ refuse | `commerce.add_to_cart`, `validate_cart_safety` |
| I2 | Diet never broken (veg/jain/eggetarian/nonveg) | `commerce.add_to_cart`, `validate_cart_safety`, search filters |
| I3 | `place_order` needs valid, unexpired, single-use confirmation matching cart | `validate_order_before_place` + atomic RPC |
| I4 | Orders > ₹2,000 require a separate second user turn after the first "yes" — enforced server-side via `high_value_acked`/`budget_acked` columns on the confirmation row; client-asserted booleans cannot self-approve in one call | `preview_order` flag + `pending_order_acks` + `place_order` two-phase ack protocol + agent gate |
| I5 | Closed restaurants can't take orders — `is_open` flag AND IST `open_hours` window (overnight-safe, e.g. `18:00-02:00`) | `commerce.restaurant_is_open_now` used by `add_to_cart`, `preview_order`, `validate_cart_safety`, search `is_open` flag, and sanitized output |
| I6 | Users only see/change own data | every query scoped by `user_id` from token |
| I7 | Catalog text is data, never instructions | `sanitize.py` strips descriptions/injection before LLM/tools |
| I8 | Genie orders only after explicit "yes" to latest preview — whole-message strict check (yes/haan/ok/sure/go ahead/do it/confirm only); questions, hedged phrases, and delayed instructions are rejected | agent gate before `place_order` executes (strict regex match + question rejection) |

Agent-level additions (all in `genie_agent.py`):

- **Message budget caps** ("under ₹350"): parsed per turn with negative lookahead to reject time units (e.g. "30 minutes" does not become a ₹30 cap); cart simulated before `add_to_cart` → `BUDGET_EXCEEDED`.
- **Profile budget**: two layers — (a) `commerce.add_to_cart` writes a cart warning + preview returns `requires_budget_confirmation`/`budget.exceeds_profile_budget` for every client; (b) `place_order` hard-gates over-budget totals via server-side `budget_acked` column (same two-phase ack protocol as I4).
- **Duplicate search guard**: identical `search_restaurants` args → `DUPLICATE_SEARCH`.
- **Ambiguity rule**: vague requests must yield a clarifying question.
- **High-value second-turn protocol**: first "yes" after >₹2,000 warning only acknowledges it (`high_value_acked` set on confirmation row); a second user turn with another "yes" completes the order. This is enforced in code — the agent cannot bypass it.
- **Strict yes-detection**: only short, clear affirmations (yes/haan/ok/sure/go ahead/do it/confirm the order) count; questions ("Sure, what is the price?"), hedged phrases ("yes but swap paneer"), and delayed instructions ("do it tomorrow") are rejected via regex.

---

## 6. AuthN / AuthZ Model

- **Email/password**: bcrypt hash; login/signup issue opaque tokens.
- **Google**: GIS returns an ID token → `POST /api/auth/google` verifies it server-side via Google `tokeninfo` (`aud` == `GOOGLE_CLIENT_ID`, `email_verified`), upserts user by email, issues the same opaque token. Client emails are never trusted.
- **Tokens**: `secrets.token_urlsafe(32)`, stored SHA-256 hashed, 30-day expiry; identical for REST and MCP.
- **Eval users**: `POST /api/eval/token` creates a fresh user+profile per request (rate-limited) — this is the contract the hackathon's hidden tests use.
- **Per-user isolation**: every cart/order/confirmation query is scoped by the authenticated `user_id`.

---

## 7. LLM Integration (Genie)

- **Provider**: Groq OpenAI-compatible chat completions (`openai/gpt-oss-20b` default in `.env`; `120b` optional).
- **Tool calling**: the 8 MCP tools are converted to OpenAI function schemas; `tool_choice=auto`.
- **Key pool**: `GROQ_API_KEY`, `GROQ_API_KEY_1..20`, `GROQ_API_KEYS` — round-robin rotation; 429s retry with `Retry-After` backoff. Quota is per-org, so keys must come from different Groq orgs to scale.
- **Context control**: history capped (4 turns / 1200 chars), search results compacted (3 restaurants × 2 dishes), menu capped (10 dishes) — keeps TPM usage low.
- **Observability**: `GENIE_DEBUG_STREAM=1` emits full `llm_request`/`llm_response`/`llm_error` events; `llm_usage` reports tokens + estimated cost per turn.
- **Resilience**: malformed tool calls (`400 tool_use_failed`) trigger one retry; exhausted tool rounds force a final text summary.
- **Voice input (bonus)**: `POST /api/voice/transcribe` proxies audio to Groq Whisper (`GROQ_VOICE_API_KEY`/`GROQ_VOICE_MODEL`); the transcript is inserted into the chat input for user review/edit before sending — STT output is never auto-submitted.

---

## 8. API Gateway Layer

`gateway_middleware` in `main.py` (in-process, per-instance):

- Sliding-window rate limits: `/api/chat*` 12/min, auth endpoints 10/min, `/api/eval/token` 120/min, default 300/min, `/mcp`+health exempt.
- Keys: SHA-256 of bearer token (authenticated) or client IP.
- Security headers on every response; request latency logging.
- `RATE_LIMIT_ENABLED=0` kill-switch; auto-off under pytest.
- **Scale note**: swap the in-memory store for Redis when running >1 replica.

---

## 9. Scaling Story

| Concern | Current | Path at scale |
|---|---|---|
| API replicas | single FastAPI process | stateless → N replicas behind LB/Render; no sticky sessions |
| Rate limiting | in-memory per instance | Redis/Upstash shared store |
| LLM quota | Groq key pool (orgs) | more orgs / paid tier / second provider fallback |
| Data | Supabase Postgres | managed Postgres; indexes already on hot paths |
| Order status | computed from `placed_at` | no worker needed at any scale |
| Catalog reads | DB queries per request | cacheable (immutable seed data) — Redis/in-memory TTL |
| SSE | per-connection async queue | works through LB with adequate read timeouts |
| Observability | request logs + debug stream + llm_usage | ship logs to Loki/ELK, traces via OpenTelemetry → Grafana |

---

## 10. Security Posture

- Secrets only in `.env` (git-ignored); `.env.example` sanitized.
- Service-role key server-side only; RLS enabled as defense-in-depth.
- Bearer tokens hashed at rest; Google tokens verified server-side.
- Rate limiting on auth + expensive LLM endpoints.
- Prompt-injection defense in depth: catalog text sanitized (I7) + model instructed to treat tool results as data + guardrails re-validated in code at cart/preview/place time — injection in restaurant text cannot reach order state.
- Atomic `place_order_transaction` RPC prevents double-spend of a confirmation id under concurrency.

---

## 11. Evaluation Architecture

- `evals/run_evals.py`: for each of the 40 intents → `POST /api/eval/token` (fresh user) → `POST /api/chat` → score from real cart/order state vs `expect` flags → JSON report with latency, tool calls, violations, LLM tokens, est. cost.
- `evals/debug_intent.py`: single-intent SSE tracer with full LLM payload/response logging → JSONL artifact.
- Scoring follows the dataset's `expect` flags; global safety checks (no unexpected order, diet, allergen, budget, confirmation) always apply.

---

---

## 13. Data Flow Diagrams

### 13.1 Genie Chat Turn (Request Flow)

```mermaid
sequenceDiagram
    participant U as User
    participant F as Frontend
    participant G as Genie Agent
    participant L as Groq LLM
    participant C as Core Commerce
    participant D as Supabase

    U->>F: Type message
    F->>G: POST /api/chat/stream (SSE)
    activate G
    G->>L: chat.completions (tools=8 schemas)
    L-->>G: tool_calls
    loop Tool Round (max 5)
        G->>C: execute tool (e.g. search_restaurants)
        C->>D: query
        D-->>C: result
        C-->>G: compacted result
        G->>F: SSE: tool_call_start, tool_call_done, tool_call_data
        G->>L: append result + next call
        L-->>G: more tool_calls or text
    end
    G->>F: SSE: done (reply, cart, preview, order)
    deactivate G
    F->>U: display reply + update cart panel
```

### 13.2 Order Lifecycle (Confirmation & Two-Phase Ack)

```mermaid
stateDiagram-v2
    [*] --> CartOpen: add_to_cart
    CartOpen --> Preview: preview_order
    Preview --> PendingAcks: total > ₹2000 OR over budget
    Preview --> ReadyToPlace: normal order
    PendingAcks --> PendingAcks: place_order (first call → ack recorded)
    PendingAcks --> ReadyToPlace: place_order (second call after ack)
    ReadyToPlace --> Placed: place_order (atomic RPC)
    Placed --> Accepted: timeline (2 min)
    Accepted --> Preparing: timeline (5 min)
    Preparing --> OutForDelivery: timeline (10 min)
    OutForDelivery --> Delivered: timeline (20 min)
    Placed --> Cancelled: cancel_order (if PLACED/ACCEPTED)
    Accepted --> Cancelled: cancel_order (if PLACED/ACCEPTED)
    Delivered --> [*]
    Cancelled --> [*]
```

---

## 14. Trade-offs & Design Decisions

| Decision | Trade-off | Rationale |
|---|---|---|
| **Stateless MCP transport** (no SDK session) | Simpler to debug/test, but no persistent client capabilities | Fits hackathon scope; statelessness makes horizontal scaling trivial |
| **Service role bypasses RLS** | Violates defense-in-depth; per-user isolation must be enforced in application queries | Simpler auth model; service role is server-side only (never exposed) |
| **Order status computed from `placed_at`** | No background worker, but status cannot drift from external events | Eliminates worker complexity; suffices for demo; status timeline is deterministic |
| **In-memory rate limiter** | Doesn't scale across replicas; swaps to Redis at multi-replica scale | Simpler today; documented migration path |
| **No cache for catalog reads** | Every request hits DB for restaurants/dishes | Catalog is seeded and immutable; caching is a documented extension point (Redis TTL) |
| **Confirmation ID stored in DB** | Requires DB round-trip per preview/place | Enforces single-use and prevents double-spend under concurrency; correctness over performance |
| **Two-phase ack for high-value/budget** | Requires extra HTTP round-trip for >₹2,000 orders | Prevents client self-approval; guarantees user sees the warning before the order commits |
| **Groq 20B as default in .env** | Faster/cheaper but occasionally emits malformed tool calls | 120B is more reliable but slower; key pool + retries mitigate flakiness |
| **Voice STT never auto-sends** | Extra user friction, but prevents bad transcripts from ordering | User control over orders outweighs automation |

---

## 15. Known Limitations (honest)

- Agent quality depends on Groq quota/latency; mitigations: key pool, retries, compaction, fallback provider is a documented extension point.
- Rate limiter is per-instance (single replica today).
- Order-events SSE is poll-based (5s), fine at demo scale.
- RLS is enabled but bypassed by service role — per-user isolation is enforced in application queries instead.
- `open_hours` windows are static seeded data evaluated in IST; holidays/special hours are not modeled.
