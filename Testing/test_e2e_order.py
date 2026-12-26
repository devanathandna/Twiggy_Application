"""
Phase 1 gate test: end-to-end meal order lifecycle & I6 user isolation
against the FastAPI app using an in-memory mock DB (fast, deterministic,
no writes to production Supabase).
"""
import sys
import types
import uuid
from datetime import datetime, timedelta
from fastapi.testclient import TestClient

# Stub db.supabase_client before importing main so tests run fully offline
if "db.supabase_client" not in sys.modules:
    stub = types.ModuleType("db.supabase_client")
    stub.db = None
    sys.modules["db.supabase_client"] = stub

import main  # noqa: E402


class InMemoryDB:
    def __init__(self):
        self.users = {}
        self.tokens = {}
        self.profiles = {}
        self.carts = {}
        self.confirmations = {}
        self.orders = {}
        self.restaurants = {
            "R001": {
                "id": "R001",
                "name": "Spice Garden",
                "city": "Bengaluru",
                "cuisine": "North Indian",
                "description": "Best paneer in town",
                "lat": 12.9716,
                "lng": 77.5946,
                "rating": 4.6,
                "open_hours": "00:00-23:59",
                "is_open": True,
                "price_band": 2,
            }
        }
        self.dishes = {
            "D0001": {
                "id": "D0001",
                "restaurant_id": "R001",
                "name": "Paneer Butter Masala",
                "veg_type": "veg",
                "jain_friendly": False,
                "spice_level": 3,
                "allergens": ["dairy"],
                "price": 260,
                "prep_minutes": 15,
                "rating": 4.5,
            }
        }

    def create_user(self, email, password_hash):
        uid = str(uuid.uuid4())
        user = {"id": uid, "email": email, "password_hash": password_hash}
        self.users[uid] = user
        return user

    def get_user_by_email(self, email):
        return next((u for u in self.users.values() if u["email"] == email), None)

    def create_api_token(self, user_id, token_hash, expiry):
        self.tokens[token_hash] = {"user_id": user_id, "expires_at": expiry}
        return self.tokens[token_hash]

    def get_user_by_token(self, token_hash):
        rec = self.tokens.get(token_hash)
        return rec["user_id"] if rec else None

    def upsert_profile(self, profile_data):
        self.profiles[profile_data["user_id"]] = dict(profile_data)
        return self.profiles[profile_data["user_id"]]

    def get_profile(self, user_id):
        return self.profiles.get(user_id)

    def count_all_dishes(self):
        return len(self.dishes)

    def get_all_restaurants(self):
        return list(self.restaurants.values())

    def get_restaurant(self, restaurant_id):
        return dict(self.restaurants[restaurant_id]) if restaurant_id in self.restaurants else None

    def get_all_dishes_paginated(self):
        return list(self.dishes.values())

    def get_dishes_by_restaurant(self, restaurant_id):
        return [d for d in self.dishes.values() if d["restaurant_id"] == restaurant_id]

    def get_dish(self, dish_id):
        return dict(self.dishes[dish_id]) if dish_id in self.dishes else None

    def get_cart(self, user_id):
        cart = self.carts.get(user_id)
        return dict(cart) if cart else None

    def upsert_cart(self, cart_data):
        self.carts[cart_data["user_id"]] = dict(cart_data)
        return dict(cart_data)

    def create_confirmation(self, confirmation_data):
        self.confirmations[confirmation_data["id"]] = dict(confirmation_data)
        return dict(confirmation_data)

    def get_confirmation_by_user(self, confirmation_id, user_id):
        conf = self.confirmations.get(confirmation_id)
        if conf and conf.get("user_id") == user_id:
            return dict(conf)
        return None

    def place_order_atomic(self, confirmation_id, order_data, user_id):
        conf = self.confirmations.get(confirmation_id)
        if not conf or conf["user_id"] != user_id or conf["used_at"] is not None:
            return {
                "success": False,
                "error": "CONFIRMATION_ALREADY_USED",
                "message": "Confirmation already used or expired",
            }
        conf["used_at"] = datetime.utcnow().isoformat()
        oid = str(uuid.uuid4())
        order = {"id": oid, **order_data}
        self.orders[oid] = order
        self.carts[user_id] = {
            "user_id": user_id,
            "items": [],
            "restaurant_id": None,
            "subtotal": 0,
            "delivery_fee": 0,
            "total": 0,
        }
        return {"success": True, "order_id": oid, "order": order}

    def get_order(self, order_id):
        order = self.orders.get(order_id)
        return dict(order) if order else None

    def get_user_orders(self, user_id):
        return [dict(o) for o in self.orders.values() if o["user_id"] == user_id]

    def update_order(self, order_id, updates):
        self.orders[order_id].update(updates)
        return dict(self.orders[order_id])

    def cancel_order_conditional(self, order_id, user_id):
        order = self.orders.get(order_id)
        if not order or order["user_id"] != user_id or order["status"] not in ["PLACED", "ACCEPTED"]:
            return 0
        order["status"] = "CANCELLED"
        order["status_updated_at"] = datetime.utcnow().isoformat()
        return 1


def _auth_header(token: str):
    return {"Authorization": f"Bearer {token}"}


def test_e2e_full_order_and_user_isolation(monkeypatch):
    fake_db = InMemoryDB()
    monkeypatch.setattr(main, "db", fake_db)
    client = TestClient(main.app)

    # 1. Sign up user A & set profile
    r = client.post("/api/auth/signup", json={"email": "alice@example.com", "password": "password123"})
    assert r.status_code == 200
    token_a = r.json()["token"]

    r = client.put(
        "/api/auth/profile",
        headers=_auth_header(token_a),
        json={"diet": "veg", "city": "Bangalore", "allergens": [], "budget": 500, "address": "MG Road"},
    )
    assert r.status_code == 200
    assert r.json()["profile"]["city"] == "Bengaluru"

    # 2. Search & get menu
    r = client.get("/api/restaurants/search?query=paneer", headers=_auth_header(token_a))
    assert r.status_code == 200
    assert len(r.json()["restaurants"]) == 1

    r = client.get("/api/restaurants/R001/menu", headers=_auth_header(token_a))
    assert r.status_code == 200
    assert r.json()["dishes"][0]["id"] == "D0001"

    # 3. Add to cart
    r = client.post(
        "/api/cart/add",
        headers=_auth_header(token_a),
        json={"dish_id": "D0001", "quantity": 1, "mode": "add"},
    )
    assert r.status_code == 200
    assert r.json()["cart"]["total"] == 280  # 260 + 20 delivery fee

    # 4. Preview order
    r = client.post("/api/orders/preview", headers=_auth_header(token_a))
    assert r.status_code == 200
    conf_id = r.json()["confirmation_id"]

    # 5. Place order
    r = client.post("/api/orders/place", headers=_auth_header(token_a), json={"confirmation_id": conf_id})
    assert r.status_code == 200
    order_id = r.json()["order_id"]

    # I3: Reusing the same confirmation id must fail (cart is now empty or confirmation used)
    r_reuse = client.post("/api/orders/place", headers=_auth_header(token_a), json={"confirmation_id": conf_id})
    assert r_reuse.status_code in (400, 409)

    # 6. User B cannot view or cancel User A's order (I6)
    r = client.post("/api/auth/signup", json={"email": "bob@example.com", "password": "password123"})
    assert r.status_code == 200
    token_b = r.json()["token"]

    r = client.get(f"/api/orders/{order_id}", headers=_auth_header(token_b))
    assert r.status_code == 404

    r = client.post(f"/api/orders/{order_id}/cancel", headers=_auth_header(token_b))
    assert r.status_code == 404

    # 7. User A tracks and cancels own order
    r = client.get(f"/api/orders/{order_id}", headers=_auth_header(token_a))
    assert r.status_code == 200
    assert r.json()["order"]["status"] == "PLACED"

    r = client.post(f"/api/orders/{order_id}/cancel", headers=_auth_header(token_a))
    assert r.status_code == 200
    assert r.json()["order"]["status"] == "CANCELLED"


def test_order_events_stream_emits_delivered_and_closes(monkeypatch):
    fake_db = InMemoryDB()
    monkeypatch.setattr(main, "db", fake_db)
    client = TestClient(main.app)

    token = client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 500},
    ).json()["token"]

    client.post("/api/cart/add", headers=_auth_header(token), json={"dish_id": "D0001", "quantity": 1, "mode": "add"})
    conf_id = client.post("/api/orders/preview", headers=_auth_header(token)).json()["confirmation_id"]
    order_id = client.post("/api/orders/place", headers=_auth_header(token), json={"confirmation_id": conf_id}).json()["order_id"]

    fake_db.orders[order_id]["status"] = "PLACED"
    fake_db.orders[order_id]["placed_at"] = (datetime.utcnow() - timedelta(minutes=45)).isoformat()

    with client.stream("GET", f"/api/orders/{order_id}/events", headers=_auth_header(token)) as r:
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("text/event-stream")
        body = r.read().decode()

    assert "event: order_update" in body
    assert "DELIVERED" in body
    assert "event: done" in body
