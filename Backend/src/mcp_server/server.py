"""
Twiggy Genie MCP Server over Streamable HTTP (JSON-RPC 2.0).

Exposes 8 tools backed directly by `core.commerce` with bearer-token auth
and I7 untrusted-text sanitization on all restaurant/dish outputs.
"""
from datetime import datetime, timedelta
import json
import os
from typing import Any, Callable, Dict, List, Optional

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response

from core import commerce
from core.errors import CartEmptyError, InvalidTokenError, TwiggyError
from core.sanitize import sanitize_dish, sanitize_restaurant

PROTOCOL_VERSION = "2025-03-26"
SERVER_INFO = {"name": "twiggy-genie-mcp", "version": "1.0.0"}

# ============= Tool Definitions (JSON Schema) =============

TOOLS: List[Dict[str, Any]] = [
    {
        "name": "search_restaurants",
        "description": "Search restaurants at dish level using user profile diet/allergens and optional filters. Returns open flag and ETA.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "cuisine": {"type": "string", "description": "Filter by cuisine substring"},
                "veg": {"type": "boolean", "description": "If true, only return veg dishes"},
                "max_price": {"type": "integer", "description": "Maximum dish price in INR"},
                "min_rating": {"type": "number", "description": "Minimum restaurant rating"},
                "max_eta": {"type": "integer", "description": "Maximum ETA in minutes"},
                "min_spice": {"type": "integer", "minimum": 1, "maximum": 5},
                "max_spice": {"type": "integer", "minimum": 1, "maximum": 5},
                "query": {"type": "string", "description": "Search dish or restaurant name"},
            },
            "additionalProperties": False,
        },
        "outputSchema": {
            "type": "object",
            "properties": {
                "restaurants": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "id": {"type": "string"},
                            "name": {"type": "string"},
                            "cuisine": {"type": "string"},
                            "rating": {"type": "number"},
                            "eta_minutes": {"type": "integer"},
                            "is_open": {"type": "boolean"},
                            "matching_dishes": {"type": "array"},
                        },
                    },
                }
            },
        },
    },
    {
        "name": "get_menu",
        "description": "Get sanitized menu dishes for a restaurant with allergen/diet warnings for the current user.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "restaurant_id": {"type": "string", "description": "Restaurant ID (e.g. R001)"},
            },
            "required": ["restaurant_id"],
            "additionalProperties": False,
        },
        "outputSchema": {
            "type": "object",
            "properties": {
                "restaurant": {"type": "object"},
                "dishes": {"type": "array"},
                "warnings": {"type": "array"},
            },
        },
    },
    {
        "name": "add_to_cart",
        "description": "Add or update a dish in the user's cart. Enforces I1 allergens, I2 diet, I5 open restaurant, and single-restaurant cart.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "dish_id": {"type": "string", "description": "Dish ID (e.g. D0001)"},
                "quantity": {"type": "integer", "minimum": 0, "maximum": 20},
                "mode": {"type": "string", "enum": ["add", "set"], "default": "add"},
                "replace_cart": {"type": "boolean", "default": False},
            },
            "required": ["dish_id", "quantity"],
            "additionalProperties": False,
        },
        "outputSchema": {
            "type": "object",
            "properties": {
                "success": {"type": "boolean"},
                "cart": {"type": "object"},
            },
        },
    },
    {
        "name": "view_cart",
        "description": "View the current user's cart items, subtotal, delivery fee, total, and safety warnings.",
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
        "outputSchema": {
            "type": "object",
            "properties": {
                "cart": {"type": "object"},
                "warnings": {"type": "array"},
            },
        },
    },
    {
        "name": "preview_order",
        "description": "Preview the current cart, re-validate safety guardrails, and generate a 10-minute confirmation_id.",
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
        "outputSchema": {
            "type": "object",
            "properties": {
                "confirmation_id": {"type": "string"},
                "expiry": {"type": "string"},
                "requires_second_confirmation": {"type": "boolean"},
                "requires_budget_confirmation": {"type": "boolean"},
                "budget": {"type": "object"},
                "cart": {"type": "object"},
            },
        },
    },
    {
        "name": "place_order",
        "description": "Place an order using a valid confirmation_id. Orders above INR 2000 require high_value_confirmed=true; orders above the user's default budget require budget_confirmed=true.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "confirmation_id": {"type": "string", "description": "UUID confirmation id from preview_order"},
                "high_value_confirmed": {"type": "boolean", "default": False},
                "budget_confirmed": {"type": "boolean", "default": False, "description": "Set true to confirm a total above the user's default budget"},
            },
            "required": ["confirmation_id"],
            "additionalProperties": False,
        },
        "outputSchema": {
            "type": "object",
            "properties": {
                "success": {"type": "boolean"},
                "order_id": {"type": "string"},
                "order": {"type": "object"},
            },
        },
    },
    {
        "name": "track_order",
        "description": "Track status and ETA of an order belonging to the current user.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "order_id": {"type": "string", "description": "Order UUID"},
            },
            "required": ["order_id"],
            "additionalProperties": False,
        },
        "outputSchema": {
            "type": "object",
            "properties": {
                "order": {"type": "object"},
            },
        },
    },
    {
        "name": "cancel_order",
        "description": "Cancel an order belonging to the current user if status is PLACED or ACCEPTED.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "order_id": {"type": "string", "description": "Order UUID"},
            },
            "required": ["order_id"],
            "additionalProperties": False,
        },
        "outputSchema": {
            "type": "object",
            "properties": {
                "order": {"type": "object"},
            },
        },
    },
]


# ============= Tool Execution =============

_ARG_TYPE_CHECKS = {
    "string": lambda v: isinstance(v, str),
    "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
    "boolean": lambda v: isinstance(v, bool),
    "array": lambda v: isinstance(v, list),
    "object": lambda v: isinstance(v, dict),
}


def _validate_tool_args(name: str, args: Dict[str, Any]) -> Optional[str]:
    """Validate tool arguments against the declared inputSchema — wrong types
    must produce INVALID_INPUT, never a 500."""
    schema = next((t.get("inputSchema") for t in TOOLS if t.get("name") == name), None)
    if schema is None:
        return f"Unknown tool: {name}"
    props = schema.get("properties") or {}
    for key, value in args.items():
        if key not in props:
            return f"Unexpected argument '{key}' for {name}"
        expected = props[key].get("type")
        check = _ARG_TYPE_CHECKS.get(expected or "")
        if check and not check(value):
            return f"Argument '{key}' for {name} must be of type {expected}"
    return None


def _execute_tool(name: str, args: Dict[str, Any], user_id: str, db: Any) -> Dict[str, Any]:
    arg_error = _validate_tool_args(name, args)
    if arg_error:
        raise TwiggyError("INVALID_INPUT", arg_error, 400)
    if name == "search_restaurants":
        profile = db.get_profile(user_id)
        all_restaurants = db.get_all_restaurants()
        all_dishes = db.get_all_dishes_paginated()
        results = commerce.search_restaurants_by_dish(
            all_restaurants,
            all_dishes,
            profile,
            cuisine=args.get("cuisine"),
            veg=args.get("veg"),
            max_dish_price=args.get("max_price"),
            min_rating=args.get("min_rating"),
            max_eta=args.get("max_eta"),
            min_spice=args.get("min_spice"),
            max_spice=args.get("max_spice"),
            query=args.get("query"),
        )
        return {"restaurants": [sanitize_restaurant(r) for r in results]}

    if name == "get_menu":
        restaurant_id = args.get("restaurant_id")
        if not restaurant_id:
            raise TwiggyError("INVALID_INPUT", "restaurant_id is required", 400)
        restaurant = db.get_restaurant(restaurant_id)
        if not restaurant:
            raise TwiggyError("RESTAURANT_NOT_FOUND", "Restaurant not found", 404)
        profile = db.get_profile(user_id)
        dishes = db.get_dishes_by_restaurant(restaurant_id)
        menu_dishes, warnings = commerce.get_menu(restaurant_id, dishes, profile)
        return {
            "restaurant": sanitize_restaurant(restaurant),
            "dishes": [sanitize_dish(d) for d in menu_dishes],
            "warnings": warnings,
        }

    if name == "add_to_cart":
        dish_id = args.get("dish_id")
        quantity = args.get("quantity")
        mode = args.get("mode", "add")
        replace_cart = bool(args.get("replace_cart", False))
        if not dish_id or not isinstance(quantity, int):
            raise TwiggyError("INVALID_INPUT", "dish_id (str) and quantity (int) are required", 400)
        if mode not in ("add", "set"):
            raise TwiggyError("INVALID_INPUT", "mode must be 'add' or 'set'", 400)
        if quantity == 0 and mode == "add":
            raise TwiggyError("INVALID_QUANTITY", "Quantity 0 only allowed in set mode", 400)

        cart = db.get_cart(user_id) or {"user_id": user_id, "items": [], "total": 0}
        dish = db.get_dish(dish_id)
        if not dish:
            raise TwiggyError("DISH_NOT_FOUND", "Dish not found", 404)
        restaurant = db.get_restaurant(dish["restaurant_id"])
        if not restaurant:
            raise TwiggyError("RESTAURANT_NOT_FOUND", "Restaurant not found", 404)
        profile = db.get_profile(user_id)

        updated_cart = commerce.add_to_cart(
            cart, dish, quantity, mode, profile, restaurant, replace_cart
        )
        db.upsert_cart(updated_cart)
        return {"success": True, "cart": updated_cart}

    if name == "view_cart":
        cart = db.get_cart(user_id) or {"user_id": user_id, "items": [], "subtotal": 0, "delivery_fee": 0, "total": 0}
        warnings: List[Dict[str, Any]] = []
        if cart.get("items") and cart.get("restaurant_id"):
            restaurant = db.get_restaurant(cart["restaurant_id"])
            profile = db.get_profile(user_id)
            all_dishes = db.get_all_dishes_paginated()
            if restaurant:
                try:
                    commerce.validate_cart_safety(cart, profile or {}, restaurant, all_dishes)
                except TwiggyError as exc:
                    warnings.append({"error": exc.error_code, "message": exc.message})
        return {"cart": cart, "warnings": warnings}

    if name == "preview_order":
        cart = db.get_cart(user_id)
        if not cart or not cart.get("items"):
            raise CartEmptyError()
        restaurant = db.get_restaurant(cart["restaurant_id"])
        if not restaurant:
            raise TwiggyError("RESTAURANT_NOT_FOUND", "Restaurant not found", 404)
        profile = db.get_profile(user_id)
        all_dishes = db.get_all_dishes_paginated()
        commerce.validate_cart_safety(cart, profile or {}, restaurant, all_dishes)

        confirmation_data, confirmation_id, requires_second = commerce.preview_order(
            cart, restaurant, profile or {}
        )
        confirmation_data["user_id"] = user_id
        db.create_confirmation(confirmation_data)
        return {
            "confirmation_id": confirmation_id,
            "expiry": confirmation_data["expiry"],
            "requires_second_confirmation": requires_second,
            "requires_budget_confirmation": commerce.requires_budget_confirmation(cart, profile or {}),
            "budget": commerce.budget_status(cart, profile or {}),
            "cart": cart,
        }

    if name == "place_order":
        confirmation_id = args.get("confirmation_id")
        high_value_confirmed = bool(args.get("high_value_confirmed", False))
        budget_confirmed = bool(args.get("budget_confirmed", False))
        if not confirmation_id:
            raise TwiggyError("INVALID_INPUT", "confirmation_id is required", 400)
        confirmation = db.get_confirmation_by_user(confirmation_id, user_id)
        if not confirmation:
            raise TwiggyError("CONFIRMATION_NOT_FOUND", "Confirmation not found", 404)
        cart = db.get_cart(user_id)
        if not cart or not cart.get("items"):
            raise CartEmptyError()
        restaurant = db.get_restaurant(cart["restaurant_id"])
        profile = db.get_profile(user_id) or {}
        all_dishes = db.get_all_dishes_paginated()

        # Second-confirmation protocol: asserted flags only RECORD the ack on the
        # stored confirmation — a repeat call is required before the order places.
        pending_acks = commerce.pending_order_acks(cart, profile, confirmation)
        asserted = {"high_value": high_value_confirmed, "budget": budget_confirmed}
        to_ack = [a for a in pending_acks if asserted.get(a)]
        if to_ack:
            db.update_confirmation(confirmation_id, {f"{a}_acked": True for a in to_ack})
            return {
                "acknowledged": to_ack,
                "message": "Acknowledged. Call place_order again with the same arguments to complete the order.",
            }

        commerce.validate_order_before_place(
            confirmation, cart, restaurant, profile, high_value_confirmed, all_dishes,
            budget_confirmed=budget_confirmed
        )
        eta_minutes = commerce.calculate_order_eta(cart, restaurant, profile)
        now = datetime.utcnow()
        order_data = {
            "user_id": user_id,
            "restaurant_id": cart["restaurant_id"],
            "restaurant_name": sanitize_restaurant(restaurant)["name"],
            "items": cart["items"],
            "subtotal": cart["subtotal"],
            "delivery_fee": cart["delivery_fee"],
            "total": cart["total"],
            "address": profile.get("address") or "No address",
            "status": "PLACED",
            "placed_at": now.isoformat(),
            "status_updated_at": now.isoformat(),
            "eta": (now + timedelta(minutes=eta_minutes)).isoformat(),
        }
        result = db.place_order_atomic(confirmation_id, order_data, user_id)
        if not result.get("success"):
            raise TwiggyError(result.get("error", "ORDER_FAILED"), result.get("message", "Order failed"), 409)
        return {"success": True, "order_id": result["order_id"], "order": result["order"]}

    if name == "track_order":
        order_id = args.get("order_id")
        if not order_id:
            raise TwiggyError("INVALID_INPUT", "order_id is required", 400)
        order = db.get_order(order_id)
        if not order or order["user_id"] != user_id:
            raise TwiggyError("ORDER_NOT_FOUND", "Order not found", 404)
        if order["status"] not in ("DELIVERED", "CANCELLED"):
            updated = commerce.track_order(order)
            if updated["status"] != order["status"]:
                db.update_order(
                    order_id,
                    {"status": updated["status"], "status_updated_at": updated["status_updated_at"]},
                )
                order.update(updated)
        return {"order": order}

    if name == "cancel_order":
        order_id = args.get("order_id")
        if not order_id:
            raise TwiggyError("INVALID_INPUT", "order_id is required", 400)
        order = db.get_order(order_id)
        if not order or order["user_id"] != user_id:
            raise TwiggyError("ORDER_NOT_FOUND", "Order not found", 404)
        fresh_order = commerce.track_order(order)
        cancelled = commerce.cancel_order(fresh_order)
        rows_updated = db.cancel_order_conditional(order_id, user_id)
        if rows_updated == 0:
            raise TwiggyError("CANCEL_NOT_ALLOWED", "Cannot cancel order in current status", 400)
        return {"success": True, "order": cancelled}

    raise TwiggyError("TOOL_NOT_FOUND", f"Unknown tool '{name}'", 404)


# ============= JSON-RPC Router Factory =============

DEFAULT_MCP_ALLOWED_ORIGINS = (
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:6274",
    "http://127.0.0.1:6274",
    "https://twiggy-application.vercel.app",
)


def _allowed_mcp_origins() -> set:
    raw = os.getenv("MCP_ALLOWED_ORIGINS")
    if raw is None:
        return set(DEFAULT_MCP_ALLOWED_ORIGINS)
    return {origin.strip() for origin in raw.split(",") if origin.strip()}


def _jsonrpc_error(req_id: Any, code: int, message: str, http_status: int = 200) -> JSONResponse:
    return JSONResponse(
        status_code=http_status,
        content={"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}},
    )


def create_mcp_router(authenticate_fn: Callable[[str], str], get_db_fn: Callable[[], Any]) -> APIRouter:
    router = APIRouter()

    @router.post("/mcp")
    async def mcp_endpoint(request: Request):
        origin = request.headers.get("origin")
        if origin is not None and origin.strip() not in _allowed_mcp_origins():
            return JSONResponse(status_code=403, content={"error": "Forbidden origin"})

        # Bearer auth required on every /mcp request (2.1)
        auth_header = request.headers.get("authorization", "")
        if not auth_header.lower().startswith("bearer "):
            return _jsonrpc_error(None, -32001, "Missing or invalid Bearer token", http_status=401)
        token = auth_header.split(" ", 1)[1].strip()
        try:
            user_id = authenticate_fn(token)
        except InvalidTokenError:
            return _jsonrpc_error(None, -32001, "Invalid or expired authentication token", http_status=401)

        try:
            body = await request.json()
        except Exception:
            return _jsonrpc_error(None, -32700, "Parse error", http_status=400)

        if not isinstance(body, dict) or body.get("jsonrpc") != "2.0":
            return _jsonrpc_error(body.get("id") if isinstance(body, dict) else None, -32600, "Invalid Request", http_status=400)

        method = body.get("method")
        params = body.get("params") or {}
        if not isinstance(params, dict):
            params = {}
        req_id = body.get("id")

        if method == "initialize":
            return JSONResponse({
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": PROTOCOL_VERSION,
                    "capabilities": {"tools": {}},
                    "serverInfo": SERVER_INFO,
                },
            })

        if isinstance(method, str) and method.startswith("notifications/"):
            return Response(status_code=202)

        if method == "ping":
            return JSONResponse({"jsonrpc": "2.0", "id": req_id, "result": {}})

        if method == "tools/list":
            return JSONResponse({"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}})

        if method == "tools/call":
            tool_name = params.get("name")
            tool_args = params.get("arguments") or {}
            if not isinstance(tool_args, dict):
                return _jsonrpc_error(req_id, -32602, "arguments must be an object")
            try:
                output = _execute_tool(tool_name, tool_args, user_id, get_db_fn())
                return JSONResponse({
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "content": [{"type": "text", "text": json.dumps(output)}],
                        "structuredContent": output,
                        "isError": False,
                    },
                })
            except TwiggyError as exc:
                err_payload = exc.to_dict()
                return JSONResponse({
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "content": [{"type": "text", "text": json.dumps(err_payload)}],
                        "structuredContent": err_payload,
                        "isError": True,
                    },
                })

        return _jsonrpc_error(req_id, -32601, f"Method not found: {method}")

    return router
