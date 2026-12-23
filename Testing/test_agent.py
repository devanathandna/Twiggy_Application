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
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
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
