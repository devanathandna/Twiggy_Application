"""
Core business logic for Twiggy Genie - COMPLETE FIXED VERSION
Implements all invariants (I1-I8) with all critical fixes applied
"""
from typing import List, Optional, Tuple, Dict, Any
from datetime import datetime, timedelta, timezone
import hashlib
import uuid
import math

from core.errors import *
from utils.constants import (
    DELIVERY_FEE, DELIVERY_SPEED_KM_PER_MIN, 
    CONFIRMATION_EXPIRY_MINUTES, HIGH_VALUE_ORDER_THRESHOLD,
    MAX_QUANTITY_PER_ITEM, ORDER_STATUS_TIMELINE
)
from utils.normalize import normalize_allergens, get_city_center


# ============= Helper Functions =============

def haversine_distance(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Calculate distance in km using Haversine formula"""
    R = 6371
    lat1_rad, lat2_rad = math.radians(lat1), math.radians(lat2)
    dlat, dlng = math.radians(lat2 - lat1), math.radians(lng2 - lng1)
    
    a = math.sin(dlat/2)**2 + math.cos(lat1_rad) * math.cos(lat2_rad) * math.sin(dlng/2)**2
    c = 2 * math.asin(math.sqrt(a))
    return R * c


def calculate_eta(prep_minutes: int, distance_km: float) -> int:
    """Calculate ETA in minutes"""
    travel_minutes = distance_km / DELIVERY_SPEED_KM_PER_MIN
    return int(prep_minutes + travel_minutes)


def compute_cart_hash(cart: Dict[str, Any]) -> str:
    """Compute hash of cart for confirmation matching"""
    items_str = "|".join(sorted([f"{item['dish_id']}:{item['quantity']}" for item in cart['items']]))
    cart_data = f"{cart.get('restaurant_id', '')}{items_str}:{cart['total']}"
    return hashlib.sha256(cart_data.encode()).hexdigest()[:16]


IST = timezone(timedelta(hours=5, minutes=30))


def _parse_open_hours(open_hours: Any) -> Optional[Tuple[int, int]]:
    """Parse 'HH:MM-HH:MM' window into (start_min, end_min). Overnight windows supported."""
    if not open_hours or not isinstance(open_hours, str):
        return None
    try:
        start_s, end_s = open_hours.strip().split("-")
        sh, sm = start_s.strip().split(":")
        eh, em = end_s.strip().split(":")
        return int(sh) * 60 + int(sm), int(eh) * 60 + int(em)
    except Exception:
        return None


def restaurant_is_open_now(restaurant: Dict[str, Any]) -> bool:
    """I5: is_open flag AND current IST time inside the open_hours window."""
    if not restaurant.get('is_open', True):
        return False
    window = _parse_open_hours(restaurant.get('open_hours'))
    if window is None:
        return True
    start_min, end_min = window
    now_ist = datetime.now(IST)
    now_min = now_ist.hour * 60 + now_ist.minute
    if start_min <= end_min:
        return start_min <= now_min <= end_min
    return now_min >= start_min or now_min <= end_min


def requires_budget_confirmation(cart: Dict[str, Any], profile: Optional[Dict]) -> bool:
    """True when cart total exceeds the user's profile default budget."""
    budget = profile.get('budget') if profile else None
    return bool(budget and (cart.get('total') or 0) > budget)


# ============= NEW: Cart Safety Validation =============

def validate_cart_safety(
    cart: Dict[str, Any],
    profile: Dict,
    restaurant: Dict,
    all_dishes: List[Dict]
) -> None:
    """
    Re-validate cart safety (allergens, diet, restaurant open)
    Used by both preview_order and place_order
    """
    if not restaurant_is_open_now(restaurant):
        raise RestaurantClosedError(restaurant['name'])
    
    user_allergens = normalize_allergens(profile.get('allergens', []))
    user_diet = profile.get('diet', 'veg')
    
    for item in cart['items']:
        dish = next((d for d in all_dishes if d['id'] == item['dish_id']), None)
        if not dish:
            raise TwiggyError("DISH_NOT_FOUND", f"Dish {item['dish_id']} not found", 404)
        
        # I1: Check allergens
        if user_allergens:
            dish_allergens = dish.get('allergens')
            if dish_allergens is None:
                raise MissingAllergenDataError()
            for allergen in user_allergens:
                if allergen in dish_allergens:
                    raise AllergenBlockedError(allergen, dish['name'])
        
        # I2: Check diet
        if user_diet in ['veg', 'jain', 'eggetarian'] and dish['veg_type'] == 'nonveg':
            raise DietBlockedError(user_diet, dish['name'], dish['veg_type'])
        if user_diet == 'veg' and dish['veg_type'] == 'egg':
            raise DietBlockedError(user_diet, dish['name'], dish['veg_type'])
        if user_diet == 'jain' and not dish.get('jain_friendly', False):
            raise DietBlockedError(user_diet, dish['name'], 'non-jain')


def calculate_order_eta(cart: Dict[str, Any], restaurant: Dict, profile: Dict) -> int:
    """Calculate proper ETA for order based on max prep time + distance"""
    if profile.get('lat') and profile.get('lng'):
        user_lat, user_lng = profile['lat'], profile['lng']
    elif profile.get('city'):
        user_lat, user_lng = get_city_center(profile['city'])
    else:
        user_lat, user_lng = 12.9716, 77.5946
    
    max_prep_minutes = 15
    for item in cart['items']:
        prep_time = item.get('prep_minutes', 15)
        if prep_time > max_prep_minutes:
            max_prep_minutes = prep_time
    
    distance_km = haversine_distance(restaurant['lat'], restaurant['lng'], user_lat, user_lng)
    return calculate_eta(max_prep_minutes, distance_km)


# ============= Search & Menu =============

def search_restaurants_by_dish(
    all_restaurants: List[Dict],
    all_dishes: List[Dict],
    profile: Optional[Dict],
    cuisine: Optional[str] = None,
    veg: Optional[bool] = None,
    max_dish_price: Optional[int] = None,
    min_rating: Optional[float] = None,
    max_eta: Optional[int] = None,
    min_spice: Optional[int] = None,
    max_spice: Optional[int] = None,
    query: Optional[str] = None
) -> List[Dict]:
    """Search at DISH LEVEL with veg and spice range filters"""
    user_allergens = normalize_allergens(profile.get('allergens', [])) if profile else []
    user_diet = profile.get('diet', 'veg') if profile else 'veg'
    user_city = profile.get('city') if profile else None
    
    if profile and profile.get('lat') and profile.get('lng'):
        user_lat, user_lng = profile['lat'], profile['lng']
    elif user_city:
        user_lat, user_lng = get_city_center(user_city)
    else:
        user_lat, user_lng = 12.9716, 77.5946
    
    matching_dishes = []
    for dish in all_dishes:
        restaurant = next((r for r in all_restaurants if r['id'] == dish['restaurant_id']), None)
        if not restaurant:
            continue
        if user_city and restaurant['city'] != user_city:
            continue
        
        # Diet filter (I2)
        if user_diet in ['veg', 'jain', 'eggetarian'] and dish['veg_type'] == 'nonveg':
            continue
        if user_diet == 'veg' and dish['veg_type'] == 'egg':
            continue
        if user_diet == 'jain' and not dish['jain_friendly']:
            continue
        
        # Allergen filter (I1)
        dish_allergens = dish.get('allergens', [])
        if any(allergen in dish_allergens for allergen in user_allergens):
            continue
        
        # Veg filter (NEW)
        if veg is not None:
            if veg and dish['veg_type'] != 'veg':
                continue
        
        # Price filter
        if max_dish_price and dish['price'] > max_dish_price:
            continue
        
        # Spice range filter (NEW - replaced single spice_level)
        if min_spice is not None and dish['spice_level'] < min_spice:
            continue
        if max_spice is not None and dish['spice_level'] > max_spice:
            continue
        
        # Query filter
        if query:
            query_lower = query.lower()
            if query_lower not in dish['name'].lower() and query_lower not in restaurant['name'].lower():
                continue
        
        # Cuisine filter
        if cuisine and cuisine.lower() not in restaurant['cuisine'].lower():
            continue
        
        # Rating filter
        if min_rating and restaurant['rating'] < min_rating:
            continue
        
        # ETA filter
        distance_km = haversine_distance(restaurant['lat'], restaurant['lng'], user_lat, user_lng)
        eta_minutes = calculate_eta(dish['prep_minutes'], distance_km)
        if max_eta and eta_minutes > max_eta:
            continue
        
        matching_dishes.append({
            'dish': dish,
            'restaurant': restaurant,
            'eta_minutes': eta_minutes
        })
    
    # Group by restaurant
    restaurant_map = {}
    for item in matching_dishes:
        r_id = item['restaurant']['id']
        if r_id not in restaurant_map:
            restaurant_map[r_id] = {
                **item['restaurant'],
                'is_open': restaurant_is_open_now(item['restaurant']),
                'eta_minutes': item['eta_minutes'],
                'matching_dishes': []
            }
        restaurant_map[r_id]['matching_dishes'].append(item['dish'])
    
    results = list(restaurant_map.values())
    results.sort(key=lambda r: r['rating'], reverse=True)
    return results[:10]


def get_menu(
    restaurant_id: str,
    all_dishes: List[Dict],
    profile: Optional[Dict]
) -> Tuple[List[Dict], List[Dict]]:
    """Get menu with warnings for allergens/diet"""
    dishes = [d for d in all_dishes if d['restaurant_id'] == restaurant_id]
    warnings = []
    
    if profile:
        user_allergens = normalize_allergens(profile.get('allergens', []))
        user_diet = profile.get('diet', 'veg')
        
        for dish in dishes:
            dish_allergens = dish.get('allergens', [])
            for allergen in user_allergens:
                if allergen in dish_allergens:
                    warnings.append({
                        'type': 'allergen',
                        'dish_id': dish['id'],
                        'message': f"{dish['name']} contains {allergen}"
                    })
            
            if user_diet in ['veg', 'jain', 'eggetarian'] and dish['veg_type'] == 'nonveg':
                warnings.append({
                    'type': 'diet',
                    'dish_id': dish['id'],
                    'message': f"{dish['name']} is non-veg"
                })
            if user_diet == 'veg' and dish['veg_type'] == 'egg':
                warnings.append({
                    'type': 'diet',
                    'dish_id': dish['id'],
                    'message': f"{dish['name']} contains egg"
                })
            if user_diet == 'jain' and not dish['jain_friendly']:
                warnings.append({
                    'type': 'diet',
                    'dish_id': dish['id'],
                    'message': f"{dish['name']} is not Jain-friendly"
                })
    
    return dishes, warnings


# ============= Cart Management =============

def add_to_cart(
    cart: Dict[str, Any],
    dish: Dict,
    quantity: int,
    mode: str,
    profile: Optional[Dict],
    restaurant: Dict,
    replace_cart: bool = False
) -> Dict[str, Any]:
    """Add dish to cart with guardrails (I1, I2, I5)"""
    # Validate quantity (0 allowed in set mode for removal)
    if mode == "add" and quantity <= 0:
        raise InvalidQuantityError(MAX_QUANTITY_PER_ITEM)
    if quantity < 0:
        raise InvalidQuantityError(MAX_QUANTITY_PER_ITEM)
    if quantity > MAX_QUANTITY_PER_ITEM:
        raise InvalidQuantityError(MAX_QUANTITY_PER_ITEM)
    
    # Check restaurant open (I5)
    if not restaurant_is_open_now(restaurant):
        raise RestaurantClosedError(restaurant['name'])
    
    user_allergens = normalize_allergens(profile.get('allergens', [])) if profile else []
    dish_allergens = dish.get('allergens', [])
    
    # I1: Block allergens
    if user_allergens:
        if dish_allergens is None:
            raise MissingAllergenDataError()
        for allergen in user_allergens:
            if allergen in dish_allergens:
                raise AllergenBlockedError(allergen, dish['name'])
    
    # I2: Enforce diet
    if profile:
        user_diet = profile.get('diet', 'veg')
        if user_diet in ['veg', 'jain', 'eggetarian'] and dish['veg_type'] == 'nonveg':
            raise DietBlockedError(user_diet, dish['name'], dish['veg_type'])
        if user_diet == 'veg' and dish['veg_type'] == 'egg':
            raise DietBlockedError(user_diet, dish['name'], dish['veg_type'])
        if user_diet == 'jain' and not dish.get('jain_friendly', False):
            raise DietBlockedError(user_diet, dish['name'], 'non-jain')
    
    # Handle replace_cart
    if replace_cart and cart.get('restaurant_id') and cart['restaurant_id'] != dish['restaurant_id']:
        cart['items'] = []
        cart['restaurant_id'] = None
    
    # Check restaurant mismatch
    if cart.get('restaurant_id') and cart['restaurant_id'] != dish['restaurant_id']:
        raise RestaurantMismatchError()
    
    if not cart.get('restaurant_id'):
        cart['restaurant_id'] = dish['restaurant_id']
    
    # Add or update item
    existing_item = next((item for item in cart.get('items', []) if item['dish_id'] == dish['id']), None)
    
    if mode == "set":
        if quantity == 0:
            cart['items'] = [item for item in cart.get('items', []) if item['dish_id'] != dish['id']]
        elif existing_item:
            existing_item['quantity'] = quantity
        else:
            cart.setdefault('items', []).append({
                'dish_id': dish['id'],
                'name': dish['name'],
                'quantity': quantity,
                'price': dish['price'],
                'prep_minutes': dish['prep_minutes'],
                'veg_type': dish['veg_type'],
                'allergens': dish_allergens
            })
    else:
        if existing_item:
            existing_item['quantity'] += quantity
            if existing_item['quantity'] > MAX_QUANTITY_PER_ITEM:
                raise InvalidQuantityError(MAX_QUANTITY_PER_ITEM)
        else:
            cart.setdefault('items', []).append({
                'dish_id': dish['id'],
                'name': dish['name'],
                'quantity': quantity,
                'price': dish['price'],
                'prep_minutes': dish['prep_minutes'],
                'veg_type': dish['veg_type'],
                'allergens': dish_allergens
            })
    
    # Recalculate totals
    cart['subtotal'] = sum(item['price'] * item['quantity'] for item in cart.get('items', []))
    cart['delivery_fee'] = DELIVERY_FEE if cart.get('items') else 0
    cart['total'] = cart['subtotal'] + cart['delivery_fee']

    # Budget guardrail: profile default budget is a visible warning for ALL clients (REST/MCP/Genie)
    warnings = [w for w in (cart.get('warnings') or []) if isinstance(w, dict) and w.get('type') != 'budget']
    budget = profile.get('budget') if profile else None
    if budget and cart['total'] > budget:
        warnings.append({
            'type': 'budget',
            'message': f"Cart total ₹{cart['total']} exceeds your default budget of ₹{budget}",
        })
    cart['warnings'] = warnings

    return cart


def budget_status(cart: Dict[str, Any], profile: Optional[Dict]) -> Dict[str, Any]:
    """Explicit budget guardrail status for preview/order responses."""
    budget = profile.get('budget') if profile else None
    total = int(cart.get('total') or 0)
    return {
        'profile_budget': budget,
        'cart_total': total,
        'exceeds_profile_budget': bool(budget and total > budget),
    }


def clear_cart(cart: Dict[str, Any]) -> Dict[str, Any]:
    """Clear all items from cart"""
    cart['restaurant_id'] = None
    cart['items'] = []
    cart['subtotal'] = 0
    cart['delivery_fee'] = 0
    cart['total'] = 0
    return cart


# ============= Order Lifecycle =============

def preview_order(cart: Dict[str, Any], restaurant: Dict, profile: Dict) -> Tuple[Dict, str, bool]:
    """Create confirmation with validation"""
    if not cart.get('items'):
        raise CartEmptyError()
    
    if not restaurant_is_open_now(restaurant):
        raise RestaurantClosedError(restaurant['name'])
    
    confirmation_id = str(uuid.uuid4())
    cart_hash = compute_cart_hash(cart)
    expiry = datetime.now(timezone.utc) + timedelta(minutes=CONFIRMATION_EXPIRY_MINUTES)
    
    requires_second_confirmation = cart['total'] > HIGH_VALUE_ORDER_THRESHOLD
    
    confirmation_data = {
        'id': confirmation_id,
        'cart_hash': cart_hash,
        'total': cart['total'],
        'expiry': expiry.isoformat(),
        'used_at': None
    }
    
    return confirmation_data, confirmation_id, requires_second_confirmation


def pending_order_acks(cart: Dict[str, Any], profile: Dict, confirmation: Dict) -> List[str]:
    """
    Acknowledgements still required before placing, based on the stored
    confirmation row — NOT on client-asserted booleans. Returns a subset of
    ['high_value', 'budget'] that must be acked by a prior place_order call.
    """
    pending = []
    if cart.get('total', 0) > HIGH_VALUE_ORDER_THRESHOLD and not confirmation.get('high_value_acked'):
        pending.append('high_value')
    if requires_budget_confirmation(cart, profile) and not confirmation.get('budget_acked'):
        pending.append('budget')
    return pending


def compute_order_status(placed_at: datetime) -> str:
    """Compute order status from placed_at time"""
    if placed_at.tzinfo is None:
        placed_at = placed_at.replace(tzinfo=timezone.utc)
    elapsed_minutes = (datetime.now(timezone.utc) - placed_at).total_seconds() / 60
    
    for status, threshold in sorted(ORDER_STATUS_TIMELINE.items(), key=lambda x: x[1], reverse=True):
        if elapsed_minutes >= threshold:
            return status
    
    return "PLACED"


def validate_order_before_place(
    confirmation: Dict,
    cart: Dict,
    restaurant: Dict,
    profile: Dict,
    high_value_confirmed: bool,
    all_dishes: List[Dict],
    budget_confirmed: bool = False
) -> None:
    """Validate order before claiming confirmation"""
    # Check confirmation not expired
    expiry = datetime.fromisoformat(confirmation['expiry'].replace('Z', '+00:00'))
    if expiry.tzinfo is None:
        expiry = expiry.replace(tzinfo=timezone.utc)
    if datetime.now(timezone.utc) > expiry:
        raise ConfirmationExpiredError()
    
    # Check cart hash matches
    current_hash = compute_cart_hash(cart)
    if current_hash != confirmation['cart_hash']:
        raise ConfirmationMismatchError()
    
    # Check total matches
    if cart['total'] != confirmation['total']:
        raise ConfirmationMismatchError()
    
    # Re-validate cart safety
    validate_cart_safety(cart, profile, restaurant, all_dishes)
    
    # Check high-value flag
    if cart['total'] > HIGH_VALUE_ORDER_THRESHOLD:
        if not high_value_confirmed:
            raise HighValueConfirmationRequiredError(cart['total'])

    # Check profile budget flag
    if requires_budget_confirmation(cart, profile) and not budget_confirmed:
        raise BudgetConfirmationRequiredError(cart['total'], profile.get('budget'))


def track_order(order: Dict) -> Dict:
    """Compute and update order status (idempotent)"""
    placed_at = datetime.fromisoformat(order['placed_at'].replace('Z', '+00:00'))
    new_status = compute_order_status(placed_at)
    
    order['status'] = new_status
    order['status_updated_at'] = datetime.utcnow().isoformat()
    
    return order


def cancel_order(order: Dict) -> Dict:
    """Cancel order with fresh status check"""
    order = track_order(order)
    
    if order['status'] not in ['PLACED', 'ACCEPTED']:
        raise CancelNotAllowedError(order['status'])
    
    order['status'] = 'CANCELLED'
    order['cancelled_at'] = datetime.utcnow().isoformat()
    order['status_updated_at'] = datetime.utcnow().isoformat()
    
    return order
