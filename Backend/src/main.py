"""
Twiggy Genie FastAPI Backend
Main application with all API endpoints
"""
from fastapi import FastAPI, Depends, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from typing import List, Optional
from datetime import datetime, timedelta
from collections import defaultdict
import os
import uuid
import secrets
from dotenv import load_dotenv

# Load environment
load_dotenv()

# Import core modules
from core.errors import TwiggyError, InvalidTokenError, CartEmptyError
from core.auth import hash_password, verify_password, generate_token, hash_token, get_token_expiry
from core import commerce
from core.sanitize import sanitize_dish, sanitize_restaurant
from db.supabase_client import db
from utils.normalize import normalize_city, normalize_allergens, normalize_diet, get_city_center
from mcp_server.server import create_mcp_router
from agent.genie_agent import run_genie_turn

# Initialize FastAPI
app = FastAPI(
    title="Twiggy Genie API",
    version="1.0.0",
    description="AI-powered food ordering backend"
)

# CORS - Fixed: allow_credentials=False, will update origins once frontend URL known
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],  # TODO: Update to Lovable URL
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Security - auto_error=False to handle missing tokens ourselves
security = HTTPBearer(auto_error=False)

# ============= Startup Check =============

@app.on_event("startup")
async def startup_check():
    """Verify database has all 3000 dishes loaded"""
    dish_count = db.count_all_dishes()
    if dish_count < 3000:
        print(f"WARNING: Only {dish_count}/3000 dishes loaded. Run seed_supabase.py again.")

# ============= Error Handlers =============

@app.exception_handler(TwiggyError)
async def handle_twiggy_error(request: Request, exc: TwiggyError):
    return JSONResponse(
        status_code=exc.http_status,
        content=exc.to_dict()
    )

# ============= Authentication =============

def authenticate(token: str) -> str:
    """Verify token and return user_id (works for REST and MCP)"""
    if not token:
        raise InvalidTokenError()
    token_hash_value = hash_token(token)
    user_id = db.get_user_by_token(token_hash_value)
    if not user_id:
        raise InvalidTokenError()
    return user_id

def get_current_user(credentials: Optional[HTTPAuthorizationCredentials] = Depends(security)) -> str:
    """FastAPI dependency for protected routes"""
    if not credentials:
        raise InvalidTokenError()
    return authenticate(credentials.credentials)

# ============= Request/Response Models =============

class SignupRequest(BaseModel):
    email: str
    password: str = Field(min_length=6)

class LoginRequest(BaseModel):
    email: str
    password: str

class ProfileRequest(BaseModel):
    diet: str
    city: str
    allergens: List[str] = []
    budget: Optional[int] = None
    address: Optional[str] = None  # Optional for eval users
    lat: Optional[float] = None
    lng: Optional[float] = None

class AddToCartRequest(BaseModel):
    dish_id: str
    quantity: int = Field(ge=0, le=20)  # 0 allowed for "set" mode removal
    mode: str = Field(default="add", pattern="^(add|set)$")
    replace_cart: bool = False

class PlaceOrderRequest(BaseModel):
    confirmation_id: str
    high_value_confirmed: bool = False

class EvalTokenRequest(BaseModel):
    diet: str
    allergens: List[str] = []
    city: str
    budget: int

class ChatMessageItem(BaseModel):
    role: str
    content: str

class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    history: List[ChatMessageItem] = []
    pending_confirmation_id: Optional[str] = None
    high_value_pending: bool = False

# ============= Health Check =============

@app.get("/")
def root():
    return {"message": "Twiggy Genie API", "status": "running"}

@app.get("/health")
def health():
    return {"status": "ok", "version": "1.0.0"}

# ============= Auth Endpoints =============

@app.post("/api/auth/signup")
def signup(request: SignupRequest):
    """Create new user account"""
    existing = db.get_user_by_email(request.email)
    if existing:
        raise TwiggyError("EMAIL_EXISTS", "Email already registered", 400)
    
    password_hash = hash_password(request.password)
    user = db.create_user(request.email, password_hash)
    
    token = generate_token()
    token_hash_value = hash_token(token)
    expiry = get_token_expiry()
    db.create_api_token(user['id'], token_hash_value, expiry.isoformat())
    
    return {
        "success": True,
        "user": {"id": user['id'], "email": user['email']},
        "token": token
    }

@app.post("/api/auth/login")
def login(request: LoginRequest):
    """Log in existing user"""
    user = db.get_user_by_email(request.email)
    if not user or not verify_password(request.password, user['password_hash']):
        raise TwiggyError("INVALID_CREDENTIALS", "Incorrect email or password", 401)
    
    token = generate_token()
    token_hash_value = hash_token(token)
    expiry = get_token_expiry()
    db.create_api_token(user['id'], token_hash_value, expiry.isoformat())
    
    return {
        "success": True,
        "user": {"id": user['id'], "email": user['email']},
        "token": token
    }

@app.put("/api/auth/profile")
def update_profile(request: ProfileRequest, user_id: str = Depends(get_current_user)):
    """Create/update user profile"""
    normalized_city = normalize_city(request.city)
    normalized_allergens = normalize_allergens(request.allergens)
    normalized_diet = normalize_diet(request.diet)
    
    if not request.lat or not request.lng:
        lat, lng = get_city_center(normalized_city)
    else:
        lat, lng = request.lat, request.lng
    
    profile_data = {
        'user_id': user_id,
        'diet': normalized_diet,
        'city': normalized_city,
        'allergens': normalized_allergens,
        'budget': request.budget,
        'address': request.address,
        'lat': lat,
        'lng': lng
    }
    
    profile = db.upsert_profile(profile_data)
    return {"success": True, "profile": profile}

@app.get("/api/auth/profile")
def get_profile(user_id: str = Depends(get_current_user)):
    """Get user profile"""
    profile = db.get_profile(user_id)
    if not profile:
        raise TwiggyError("PROFILE_NOT_FOUND", "Profile not found", 404)
    return {"profile": profile}

# ============= Search & Menu =============

@app.get("/api/restaurants/search")
def search_restaurants(
    user_id: str = Depends(get_current_user),
    cuisine: Optional[str] = None,
    veg: Optional[bool] = None,
    max_dish_price: Optional[int] = None,
    min_rating: Optional[float] = None,
    max_eta: Optional[int] = None,
    min_spice: Optional[int] = None,
    max_spice: Optional[int] = None,
    query: Optional[str] = None
):
    """Search restaurants by dish-level filters"""
    profile = db.get_profile(user_id)
    all_restaurants = db.get_all_restaurants()
    all_dishes = db.get_all_dishes_paginated()
    
    results = commerce.search_restaurants_by_dish(
        all_restaurants, all_dishes, profile,
        cuisine, veg, max_dish_price, min_rating, max_eta, min_spice, max_spice, query
    )
    
    return {"restaurants": [sanitize_restaurant(r) for r in results]}

@app.get("/api/restaurants/{restaurant_id}/menu")
def get_menu(restaurant_id: str, user_id: str = Depends(get_current_user)):
    """Get menu for a restaurant"""
    restaurant = db.get_restaurant(restaurant_id)
    if not restaurant:
        raise TwiggyError("RESTAURANT_NOT_FOUND", "Restaurant not found", 404)
    
    profile = db.get_profile(user_id)
    dishes = db.get_dishes_by_restaurant(restaurant_id)
    
    dishes, warnings = commerce.get_menu(restaurant_id, dishes, profile)
    
    return {
        "restaurant": sanitize_restaurant(restaurant),
        "dishes": [sanitize_dish(d) for d in dishes],
        "warnings": warnings
    }

# ============= Cart Endpoints =============

@app.post("/api/cart/add")
def add_to_cart(request: AddToCartRequest, user_id: str = Depends(get_current_user)):
    """Add dish to cart"""
    # Validate quantity=0 only for set mode
    if request.quantity == 0 and request.mode == "add":
        raise TwiggyError("INVALID_QUANTITY", "Quantity 0 only allowed in set mode", 400)
    
    cart = db.get_cart(user_id) or {'user_id': user_id, 'items': [], 'total': 0}
    dish = db.get_dish(request.dish_id)
    if not dish:
        raise TwiggyError("DISH_NOT_FOUND", "Dish not found", 404)
    
    restaurant = db.get_restaurant(dish['restaurant_id'])
    profile = db.get_profile(user_id)
    
    updated_cart = commerce.add_to_cart(
        cart, dish, request.quantity, request.mode, 
        profile, restaurant, request.replace_cart
    )
    
    db.upsert_cart(updated_cart)
    return {"success": True, "cart": updated_cart}

@app.get("/api/cart")
def get_cart(user_id: str = Depends(get_current_user)):
    """Get current cart"""
    cart = db.get_cart(user_id)
    if not cart:
        cart = {'user_id': user_id, 'items': [], 'total': 0}
    return {"cart": cart}

@app.post("/api/cart/clear")
def clear_cart_endpoint(user_id: str = Depends(get_current_user)):
    """Clear cart"""
    cart = db.get_cart(user_id) or {'user_id': user_id}
    cleared = commerce.clear_cart(cart)
    db.upsert_cart(cleared)
    return {"success": True, "cart": cleared}

# ============= Order Endpoints =============

@app.post("/api/orders/preview")
def preview_order(user_id: str = Depends(get_current_user)):
    """Preview order and get confirmation ID"""
    cart = db.get_cart(user_id)
    if not cart or not cart.get('items'):
        raise CartEmptyError()
    
    restaurant = db.get_restaurant(cart['restaurant_id'])
    if not restaurant:
        raise TwiggyError("RESTAURANT_NOT_FOUND", "Restaurant not found", 404)
    
    profile = db.get_profile(user_id)
    all_dishes = db.get_all_dishes_paginated()
    
    # Re-validate allergens, diet, open status (same as place_order)
    commerce.validate_cart_safety(cart, profile, restaurant, all_dishes)
    
    confirmation_data, confirmation_id, requires_second = commerce.preview_order(cart, restaurant, profile)
    confirmation_data['user_id'] = user_id
    
    db.create_confirmation(confirmation_data)
    
    return {
        "confirmation_id": confirmation_id,
        "expiry": confirmation_data['expiry'],
        "requires_second_confirmation": requires_second,
        "cart": cart
    }

@app.post("/api/orders/place")
def place_order(request: PlaceOrderRequest, user_id: str = Depends(get_current_user)):
    """Place order with atomic confirmation claim"""
    confirmation = db.get_confirmation_by_user(request.confirmation_id, user_id)
    if not confirmation:
        raise TwiggyError("CONFIRMATION_NOT_FOUND", "Confirmation not found", 404)
    
    cart = db.get_cart(user_id)
    if not cart or not cart.get('items'):
        raise CartEmptyError()
    
    restaurant = db.get_restaurant(cart['restaurant_id'])
    profile = db.get_profile(user_id)
    all_dishes = db.get_all_dishes_paginated()
    
    # Validate before claiming
    commerce.validate_order_before_place(
        confirmation, cart, restaurant, profile,
        request.high_value_confirmed, all_dishes
    )
    
    # Calculate proper ETA
    eta_minutes = commerce.calculate_order_eta(cart, restaurant, profile)
    
    # Atomic transaction via RPC
    order_data = {
        'user_id': user_id,
        'restaurant_id': cart['restaurant_id'],
        'restaurant_name': restaurant['name'],
        'items': cart['items'],
        'subtotal': cart['subtotal'],
        'delivery_fee': cart['delivery_fee'],
        'total': cart['total'],
        'address': profile.get('address') or 'No address',
        'status': 'PLACED',
        'placed_at': datetime.utcnow().isoformat(),
        'status_updated_at': datetime.utcnow().isoformat(),
        'eta': (datetime.utcnow() + timedelta(minutes=eta_minutes)).isoformat()
    }
    
    # Use RPC for atomic transaction
    result = db.place_order_atomic(request.confirmation_id, order_data, user_id)
    
    if not result['success']:
        raise TwiggyError(result['error'], result['message'], 409)
    
    return {
        "success": True,
        "order_id": result['order_id'],
        "order": result['order']
    }

@app.get("/api/orders")
def get_orders(user_id: str = Depends(get_current_user)):
    """Get all orders for user"""
    orders = db.get_user_orders(user_id)
    
    for order in orders:
        if order['status'] not in ['DELIVERED', 'CANCELLED']:
            updated = commerce.track_order(order)
            if updated['status'] != order['status']:
                db.update_order(order['id'], {
                    'status': updated['status'],
                    'status_updated_at': updated['status_updated_at']
                })
                order.update(updated)
    
    return {"orders": orders}

@app.get("/api/orders/{order_id}")
def get_order(order_id: str, user_id: str = Depends(get_current_user)):
    """Get order details - return 404 for both not found and not yours"""
    order = db.get_order(order_id)
    if not order or order['user_id'] != user_id:
        raise TwiggyError("ORDER_NOT_FOUND", "Order not found", 404)
    
    if order['status'] not in ['DELIVERED', 'CANCELLED']:
        updated = commerce.track_order(order)
        if updated['status'] != order['status']:
            db.update_order(order_id, {
                'status': updated['status'],
                'status_updated_at': updated['status_updated_at']
            })
            order.update(updated)
    
    return {"order": order}

@app.post("/api/orders/{order_id}/cancel")
def cancel_order_endpoint(order_id: str, user_id: str = Depends(get_current_user)):
    """Cancel order with fresh status check"""
    order = db.get_order(order_id)
    if not order or order['user_id'] != user_id:
        raise TwiggyError("ORDER_NOT_FOUND", "Order not found", 404)
    
    # Compute fresh status first
    fresh_order = commerce.track_order(order)
    
    # Attempt cancel with computed status
    cancelled = commerce.cancel_order(fresh_order)
    
    # Conditional update (checks user_id + status)
    rows_updated = db.cancel_order_conditional(order_id, user_id)
    if rows_updated == 0:
        raise TwiggyError(
            "CANCEL_NOT_ALLOWED",
            f"Cannot cancel order in current status",
            400
        )
    
    return {"success": True, "order": cancelled}

# ============= Eval Token Endpoint =============

eval_token_requests = defaultdict(list)

def rate_limit_eval_token(ip: str) -> bool:
    """Rate limit: 60 per minute (raised for hidden test suite)"""
    now = datetime.utcnow()
    cutoff = now - timedelta(minutes=1)
    
    eval_token_requests[ip] = [t for t in eval_token_requests[ip] if t > cutoff]
    
    if len(eval_token_requests[ip]) >= 60:
        return False
    
    eval_token_requests[ip].append(now)
    return True

@app.post("/api/eval/token")
def create_eval_token(request: EvalTokenRequest, req: Request):
    """Create test user for hackathon judges - PUBLIC endpoint"""
    client_ip = req.client.host
    if not rate_limit_eval_token(client_ip):
        raise TwiggyError("RATE_LIMIT_EXCEEDED", "Too many requests. Try again later.", 429)
    
    normalized_city = normalize_city(request.city)
    normalized_allergens = normalize_allergens(request.allergens)
    normalized_diet = normalize_diet(request.diet)
    
    lat, lng = get_city_center(normalized_city)
    
    # Create eval user with unusable password (faster than bcrypt)
    user_id = str(uuid.uuid4())
    email = f"eval_{user_id}@test.local"
    
    user = db.create_user(email, "!")  # Unusable password
    
    # Use the actual user_id from database
    actual_user_id = user['id']
    
    profile_data = {
        'user_id': actual_user_id,
        'diet': normalized_diet,
        'city': normalized_city,
        'allergens': normalized_allergens,
        'budget': request.budget,
        'address': None,
        'lat': lat,
        'lng': lng
    }
    db.upsert_profile(profile_data)
    
    token = generate_token()
    token_hash_value = hash_token(token)
    expiry = get_token_expiry()
    db.create_api_token(actual_user_id, token_hash_value, expiry.isoformat())
    
    return {"token": token}

# ============= Genie AI Chat Endpoint =============

@app.post("/api/chat")
async def chat_with_genie(request: ChatRequest, user_id: str = Depends(get_current_user)):
    """AI chat endpoint powered by Groq openai/gpt-oss-120b and the 8 MCP tools."""
    return await run_genie_turn(
        user_id=user_id,
        user_message=request.message,
        history=[m.model_dump() for m in request.history],
        db=db,
        pending_confirmation_id=request.pending_confirmation_id,
        high_value_pending=request.high_value_pending,
    )

# ============= MCP Server Mount =============

app.include_router(create_mcp_router(authenticate, lambda: db))

# ============= Run Server =============

if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port)
