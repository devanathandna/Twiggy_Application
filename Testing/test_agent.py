"""
Phase 3 tests: Genie AI Agent (Groq openai/gpt-oss-120b),
code-enforced confirmation gates (I8 & I4), tool-calling loop,
and /api/chat endpoint behavior.
"""
import asyncio
import json
import sys
import types
from fastapi.testclient import TestClient

if "db.supabase_client" not in sys.modules:
    stub = types.ModuleType("db.supabase_client")
    stub.db = None
    sys.modules["db.supabase_client"] = stub

import main  # noqa: E402
from agent import genie_agent  # noqa: E402
from test_e2e_order import InMemoryDB  # noqa: E402


class FakeGroqResponse:
    def __init__(self, message_dict, status_code=200):
        self.status_code = status_code
        self._payload = {"choices": [{"message": message_dict}]}
        self.text = json.dumps(self._payload)
        self.headers = {}

    def json(self):
        return self._payload


class FakeAsyncClient:
    def __init__(self, responses):
        self._responses = list(responses)
        self.calls = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def post(self, url, headers=None, json=None):
        self.calls.append({"url": url, "headers": headers, "json": json})
        return self._responses.pop(0)


def _setup_user(fake_db):
    user = fake_db.create_user("genie@example.com", "pw")
    fake_db.upsert_profile({
        "user_id": user["id"],
        "diet": "veg",
        "city": "Bengaluru",
        "allergens": [],
        "budget": 500,
        "address": "MG Road",
        "lat": 12.9716,
        "lng": 77.5946,
    })
    return user["id"]


# ============= I8: Explicit confirmation check =============

def test_i8_explicit_confirmation_detection():
    assert genie_agent.is_explicit_confirmation("yes") is True
    assert genie_agent.is_explicit_confirmation("Yes, confirm the order") is True
    assert genie_agent.is_explicit_confirmation("go ahead") is True

    assert genie_agent.is_explicit_confirmation("add paneer tikka") is False
    assert genie_agent.is_explicit_confirmation("yes, but swap paneer for dal") is False
    assert genie_agent.is_explicit_confirmation("no, cancel it") is False
    assert genie_agent.is_explicit_confirmation("wait, make it two") is False


def test_chat_returns_503_when_groq_key_missing(monkeypatch):
    fake_db = InMemoryDB()
    monkeypatch.setattr(main, "db", fake_db)
    for key in ["GROQ_API_KEY", "GROQ_API_KEYS"] + [f"GROQ_API_KEY_{i}" for i in range(1, 6)]:
        monkeypatch.delenv(key, raising=False)
    client = TestClient(main.app)

    token = client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 500},
    ).json()["token"]

    r = client.post(
        "/api/chat",
        headers={"Authorization": f"Bearer {token}"},
        json={"message": "Find something spicy"},
    )
    assert r.status_code == 503
    assert r.json()["error"] == "GROQ_NOT_CONFIGURED"


def test_i8_blocks_place_order_in_same_turn_as_preview(monkeypatch):
    fake_db = InMemoryDB()
    uid = _setup_user(fake_db)
    monkeypatch.setenv("GROQ_API_KEY", "test-key")

    # Add item to cart first
    fake_db.upsert_cart({
        "user_id": uid,
        "restaurant_id": "R001",
        "items": [{
            "dish_id": "D0001",
            "name": "Paneer Butter Masala",
            "quantity": 1,
            "price": 260,
            "prep_minutes": 15,
            "veg_type": "veg",
            "allergens": ["dairy"],
        }],
        "subtotal": 260,
        "delivery_fee": 20,
        "total": 280,
    })

    # Simulate LLM trying to call preview_order and place_order in the same turn
    fake_responses = [
        FakeGroqResponse({
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {"id": "tc1", "type": "function", "function": {"name": "preview_order", "arguments": "{}"}},
                {"id": "tc2", "type": "function", "function": {"name": "place_order", "arguments": '{"confirmation_id":"fake"}'}},
            ],
        }),
        FakeGroqResponse({
            "role": "assistant",
            "content": "Here is your preview for ₹280. Shall I confirm?",
        }),
    ]
    monkeypatch.setattr(genie_agent.httpx, "AsyncClient", lambda timeout=45.0: FakeAsyncClient(fake_responses))

    result = asyncio.run(genie_agent.run_genie_turn(uid, "yes order it now", [], fake_db))
    assert result["order"] is None
    assert result["pending_confirmation_id"] is not None
    assert len(fake_db.orders) == 0

    place_call = next(tc for tc in result["tool_calls"] if tc["tool"] == "place_order")
    assert place_call["is_error"] is True
    assert "CONFIRMATION_REQUIRED" in place_call["result"]


def test_i8_allows_place_order_after_prior_preview_and_explicit_yes(monkeypatch):
    fake_db = InMemoryDB()
    uid = _setup_user(fake_db)
    monkeypatch.setenv("GROQ_API_KEY", "test-key")

    fake_db.upsert_cart({
        "user_id": uid,
        "restaurant_id": "R001",
        "items": [{
            "dish_id": "D0001",
            "name": "Paneer Butter Masala",
            "quantity": 1,
            "price": 260,
            "prep_minutes": 15,
            "veg_type": "veg",
            "allergens": ["dairy"],
        }],
        "subtotal": 260,
        "delivery_fee": 20,
        "total": 280,
    })

    # Turn 1: preview_order
    turn1_responses = [
        FakeGroqResponse({
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {"id": "tc1", "type": "function", "function": {"name": "preview_order", "arguments": "{}"}},
            ],
        }),
        FakeGroqResponse({"role": "assistant", "content": "Preview ready: ₹280. Confirm?"}),
    ]
    monkeypatch.setattr(genie_agent.httpx, "AsyncClient", lambda timeout=45.0: FakeAsyncClient(turn1_responses))
    res1 = asyncio.run(genie_agent.run_genie_turn(uid, "preview my order", [], fake_db))
    conf_id = res1["pending_confirmation_id"]
    assert conf_id

    # Turn 2: explicit yes -> place_order succeeds
    turn2_responses = [
        FakeGroqResponse({
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {"id": "tc2", "type": "function", "function": {"name": "place_order", "arguments": json.dumps({"confirmation_id": conf_id})}},
            ],
        }),
        FakeGroqResponse({"role": "assistant", "content": "Your order has been placed!"}),
    ]
    monkeypatch.setattr(genie_agent.httpx, "AsyncClient", lambda timeout=45.0: FakeAsyncClient(turn2_responses))
    res2 = asyncio.run(genie_agent.run_genie_turn(uid, "Yes, confirm the order", [], fake_db, pending_confirmation_id=conf_id))
    assert res2["order"] is not None
    assert len(fake_db.orders) == 1
    assert res2["pending_confirmation_id"] is None


def test_i8_confirm_turn_allows_place_after_redundant_preview(monkeypatch):
    fake_db = InMemoryDB()
    uid = _setup_user(fake_db)
    monkeypatch.setenv("GROQ_API_KEY", "test-key")

    fake_db.upsert_cart({
        "user_id": uid,
        "restaurant_id": "R001",
        "items": [{
            "dish_id": "D0001",
            "name": "Paneer Butter Masala",
            "quantity": 1,
            "price": 260,
            "prep_minutes": 15,
            "veg_type": "veg",
            "allergens": ["dairy"],
        }],
        "subtotal": 260,
        "delivery_fee": 20,
        "total": 280,
    })

    turn1_client = FakeAsyncClient([
        FakeGroqResponse({
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {"id": "tc1", "type": "function", "function": {"name": "preview_order", "arguments": "{}"}},
            ],
        }),
        FakeGroqResponse({"role": "assistant", "content": "Preview ready: ₹280. Confirm?"}),
    ])
    monkeypatch.setattr(genie_agent.httpx, "AsyncClient", lambda timeout=45.0: turn1_client)
    res1 = asyncio.run(genie_agent.run_genie_turn(uid, "preview my order", [], fake_db))
    conf_id = res1["pending_confirmation_id"]
    assert conf_id

    turn2_client = FakeAsyncClient([
        FakeGroqResponse({
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {"id": "tc2", "type": "function", "function": {"name": "preview_order", "arguments": "{}"}},
                {"id": "tc3", "type": "function", "function": {"name": "place_order", "arguments": "{}"}},
            ],
        }),
        FakeGroqResponse({"role": "assistant", "content": "Your order is placed!"}),
    ])
    monkeypatch.setattr(genie_agent.httpx, "AsyncClient", lambda timeout=45.0: turn2_client)
    res2 = asyncio.run(genie_agent.run_genie_turn(uid, "Confirm the order", [], fake_db, pending_confirmation_id=conf_id))

    assert "already awaiting" in turn2_client.calls[0]["json"]["messages"][0]["content"]
    assert res2["order"] is not None
    assert len(fake_db.orders) == 1
    place_call = next(tc for tc in res2["tool_calls"] if tc["tool"] == "place_order")
    assert place_call["is_error"] is False


def test_agent_tool_calling_loop_search_and_add(monkeypatch):
    fake_db = InMemoryDB()
    uid = _setup_user(fake_db)
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.delenv("GROQ_MODEL", raising=False)

    fake_client = FakeAsyncClient([
        FakeGroqResponse({
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {"id": "t1", "type": "function", "function": {"name": "search_restaurants", "arguments": '{"query":"paneer"}'}},
            ],
        }),
        FakeGroqResponse({
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {"id": "t2", "type": "function", "function": {"name": "add_to_cart", "arguments": '{"dish_id":"D0001","quantity":1,"mode":"add"}'}},
            ],
        }),
        FakeGroqResponse({
            "role": "assistant",
            "content": "Added Paneer Butter Masala (₹260) to your cart. Total is ₹280.",
        }),
    ])
    monkeypatch.setattr(genie_agent.httpx, "AsyncClient", lambda timeout=45.0: fake_client)

    res = asyncio.run(genie_agent.run_genie_turn(uid, "add paneer butter masala", [], fake_db))
    assert [tc["tool"] for tc in res["tool_calls"]] == ["search_restaurants", "add_to_cart"]
    assert res["cart"]["total"] == 280
    assert res["model"] == "openai/gpt-oss-120b"
    assert fake_client.calls[0]["json"]["model"] == "openai/gpt-oss-120b"


def test_preference_memory_includes_past_orders_in_system_prompt(monkeypatch):
    fake_db = InMemoryDB()
    uid = _setup_user(fake_db)
    monkeypatch.setenv("GROQ_API_KEY", "test-key")

    fake_db.orders["order1"] = {
        "id": "order1",
        "user_id": uid,
        "restaurant_name": "Meghana's Foods",
        "status": "DELIVERED",
        "placed_at": "2026-12-20T10:00:00+00:00",
        "created_at": "2026-12-20T10:00:00+00:00",
        "items": [{"dish_id": "D1", "name": "Paneer Tikka", "quantity": 1, "price": 220}],
    }
    fake_db.orders["order2"] = {
        "id": "order2",
        "user_id": uid,
        "restaurant_name": "Tadka Cafe",
        "status": "CANCELLED",
        "placed_at": "2026-12-21T10:00:00+00:00",
        "created_at": "2026-12-21T10:00:00+00:00",
        "items": [{"dish_id": "D2", "name": "Kadai Paneer", "quantity": 1, "price": 260}],
    }

    fake_client = FakeAsyncClient([
        FakeGroqResponse({"role": "assistant", "content": "Your usual is from Meghana's Foods."})
    ])
    monkeypatch.setattr(genie_agent.httpx, "AsyncClient", lambda timeout=45.0: fake_client)

    res = asyncio.run(genie_agent.run_genie_turn(uid, "what's my usual?", [], fake_db))

    system_content = fake_client.calls[0]["json"]["messages"][0]["content"]
    assert "Preference memory" in system_content
    assert "Meghana's Foods" in system_content
    assert "Paneer Tikka" in system_content
    assert "Tadka Cafe" not in system_content
    assert res["reply"] == "Your usual is from Meghana's Foods."


def test_openai_tool_schema_makes_optional_params_nullable():
    tools = {t["function"]["name"]: t["function"]["parameters"] for t in genie_agent._mcp_tools_to_openai_tools()}

    search_props = tools["search_restaurants"]["properties"]
    assert "anyOf" in search_props["max_price"]
    assert {"type": "null"} in search_props["max_price"]["anyOf"]

    add_props = tools["add_to_cart"]["properties"]
    assert "anyOf" not in add_props["dish_id"]
    assert "anyOf" in add_props["mode"]
    assert {"type": "null"} in add_props["mode"]["anyOf"]


def test_agent_strips_null_optional_tool_args(monkeypatch):
    fake_db = InMemoryDB()
    uid = _setup_user(fake_db)
    monkeypatch.setenv("GROQ_API_KEY", "test-key")

    fake_client = FakeAsyncClient([
        FakeGroqResponse({
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {"id": "t1", "type": "function", "function": {
                    "name": "add_to_cart",
                    "arguments": json.dumps({"dish_id": "D0001", "quantity": 1, "mode": None, "replace_cart": None}),
                }},
            ],
        }),
        FakeGroqResponse({"role": "assistant", "content": "Added it to your cart."}),
    ])
    monkeypatch.setattr(genie_agent.httpx, "AsyncClient", lambda timeout=45.0: fake_client)

    res = asyncio.run(genie_agent.run_genie_turn(uid, "add paneer", [], fake_db))

    assert res["cart"]["total"] == 280
    assert res["tool_calls"][0]["params"] == {"dish_id": "D0001", "quantity": 1}
    assert res["tool_calls"][0]["is_error"] is False


def test_post_groq_retries_on_429():
    rate_limited = FakeGroqResponse({"role": "assistant", "content": ""}, status_code=429)
    rate_limited.headers["retry-after"] = "0"
    rate_limited.text = "Rate limit reached. Please try again in 0s."
    ok = FakeGroqResponse({"role": "assistant", "content": "ok"})
    client = FakeAsyncClient([rate_limited, ok])

    resp = asyncio.run(genie_agent._post_groq(client, "test-key", {"model": "test"}))

    assert resp.status_code == 200
    assert len(client.calls) == 2


def test_chat_stream_emits_tool_events_and_done(monkeypatch):
    fake_db = InMemoryDB()
    monkeypatch.setattr(main, "db", fake_db)
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    client = TestClient(main.app)

    token = client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 500},
    ).json()["token"]

    fake_client = FakeAsyncClient([
        FakeGroqResponse({
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {"id": "t1", "type": "function", "function": {"name": "preview_order", "arguments": "{}"}},
            ],
        }),
        FakeGroqResponse({"role": "assistant", "content": "Your cart is empty."}),
    ])
    monkeypatch.setattr(genie_agent.httpx, "AsyncClient", lambda timeout=45.0: fake_client)

    with client.stream(
        "POST",
        "/api/chat/stream",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        json={"message": "preview my order", "history": []},
    ) as r:
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("text/event-stream")
        body = r.read().decode()

    assert "event: tool_call_start" in body
    assert "preview_order" in body
    assert "event: tool_call_done" in body
    assert "event: done" in body
    assert "Your cart is empty" in body


def test_groq_api_key_pool_round_robin(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "k0")
    monkeypatch.setenv("GROQ_API_KEY_1", "k1")
    monkeypatch.setenv("GROQ_API_KEY_2", "k2")
    monkeypatch.delenv("GROQ_API_KEYS", raising=False)
    for i in range(3, 7):
        monkeypatch.delenv(f"GROQ_API_KEY_{i}", raising=False)

    keys = genie_agent._groq_api_keys()
    assert keys == ["k0", "k1", "k2"]

    genie_agent._GROQ_KEY_CURSOR = 0
    picked = [genie_agent._pick_groq_key(keys) for _ in range(4)]
    assert picked == ["k0", "k1", "k2", "k0"]
