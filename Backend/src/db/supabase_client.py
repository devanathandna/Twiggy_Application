"""
Supabase Database Client - FIXED VERSION
All pagination, atomic operations, and RPC transaction support
"""
import os
from supabase import create_client, Client
from typing import Optional, List, Dict, Any
from datetime import datetime

supabase_url = os.getenv("SUPABASE_URL")
supabase_key = os.getenv("SUPABASE_SERVICE_KEY")

if not supabase_url or not supabase_key:
    raise ValueError("SUPABASE_URL and SUPABASE_SERVICE_KEY must be set")

supabase: Client = create_client(supabase_url, supabase_key)

class SupabaseDB:
    
    # ============= User Operations =============
    
    def create_user(self, email: str, password_hash: str) -> Dict[str, Any]:
        result = supabase.table("users").insert({
            "email": email,
            "password_hash": password_hash
        }).execute()
        return result.data[0]
    
    def get_user_by_email(self, email: str) -> Optional[Dict[str, Any]]:
        result = supabase.table("users").select("*").eq("email", email).maybe_single().execute()
        return result.data if result else None
    
    def get_user_by_id(self, user_id: str) -> Optional[Dict[str, Any]]:
        result = supabase.table("users").select("*").eq("id", user_id).maybe_single().execute()
        return result.data if result else None
    
    # ============= Token Operations =============
    
    def create_api_token(self, user_id: str, token_hash: str, expiry: str) -> Dict[str, Any]:
        result = supabase.table("api_tokens").insert({
            "user_id": user_id,
            "token_hash": token_hash,
            "expires_at": expiry
        }).execute()
        return result.data[0]
    
    def get_user_by_token(self, token_hash: str) -> Optional[str]:
        result = supabase.table("api_tokens").select("user_id, expires_at").eq("token_hash", token_hash).maybe_single().execute()
        if not result or not result.data:
            return None
        
        expires_at = result.data.get('expires_at')
        if expires_at:
            expiry = datetime.fromisoformat(expires_at.replace('Z', '+00:00'))
            if expiry < datetime.now(expiry.tzinfo):
                return None
        
        return result.data['user_id']
    
    # ============= Profile Operations =============
    
    def upsert_profile(self, profile_data: Dict[str, Any]) -> Dict[str, Any]:
        result = supabase.table("profiles").upsert(profile_data).execute()
        return result.data[0]
    
    def get_profile(self, user_id: str) -> Optional[Dict[str, Any]]:
        result = supabase.table("profiles").select("*").eq("user_id", user_id).maybe_single().execute()
        return result.data if result else None
    
    # ============= Restaurant & Dish Operations (FIXED: Pagination) =============
    
    def get_all_restaurants(self) -> List[Dict[str, Any]]:
        result = supabase.table("restaurants").select("*").execute()
        return result.data
    
    def get_restaurant(self, restaurant_id: str) -> Optional[Dict[str, Any]]:
        result = supabase.table("restaurants").select("*").eq("id", restaurant_id).maybe_single().execute()
        return result.data if result else None
    
    def count_all_dishes(self) -> int:
        """Count total dishes for startup check"""
        result = supabase.table("dishes").select("*", count='exact').limit(1).execute()
        return result.count or 0
    
    def get_all_dishes_paginated(self) -> List[Dict[str, Any]]:
        """Get all dishes with pagination (Supabase default limit is 1000)"""
        all_dishes = []
        page_size = 1000
        offset = 0
        
        while True:
            result = supabase.table("dishes").select("*").range(offset, offset + page_size - 1).execute()
            if not result.data:
                break
            all_dishes.extend(result.data)
            if len(result.data) < page_size:
                break
            offset += page_size
        
        return all_dishes
    
    def get_dishes_by_restaurant(self, restaurant_id: str) -> List[Dict[str, Any]]:
        """Get all dishes for a restaurant (better than pagination for single restaurant)"""
        result = supabase.table("dishes").select("*").eq("restaurant_id", restaurant_id).execute()
        return result.data
    
    def get_dish(self, dish_id: str) -> Optional[Dict[str, Any]]:
        result = supabase.table("dishes").select("*").eq("id", dish_id).maybe_single().execute()
        return result.data if result else None
    
    # ============= Cart Operations =============
    
    def get_cart(self, user_id: str) -> Optional[Dict[str, Any]]:
        result = supabase.table("carts").select("*").eq("user_id", user_id).maybe_single().execute()
        return result.data if result else None
    
    def upsert_cart(self, cart_data: Dict[str, Any]) -> Dict[str, Any]:
        result = supabase.table("carts").upsert(cart_data).execute()
        return result.data[0]
    
    # ============= Confirmation Operations =============
    
    def create_confirmation(self, confirmation_data: Dict[str, Any]) -> Dict[str, Any]:
        result = supabase.table("confirmations").insert(confirmation_data).execute()
        return result.data[0]
    
    def get_confirmation_by_user(self, confirmation_id: str, user_id: str) -> Optional[Dict[str, Any]]:
        result = supabase.table("confirmations").select("*").eq("id", confirmation_id).eq("user_id", user_id).maybe_single().execute()
        return result.data if result else None

    def update_confirmation(self, confirmation_id: str, updates: Dict[str, Any]) -> Dict[str, Any]:
        result = supabase.table("confirmations").update(updates).eq("id", confirmation_id).execute()
        return result.data[0] if result.data else {}
    
    # ============= Order Operations (FIXED: Atomic Transaction) =============
    
    def place_order_atomic(self, confirmation_id: str, order_data: Dict[str, Any], user_id: str) -> Dict[str, Any]:
        """
        Atomic transaction: claim confirmation + create order + clear cart
        Uses Postgres RPC function for true atomicity
        
        Returns: {'success': bool, 'order_id': str, 'order': dict} or {'success': False, 'error': str, 'message': str}
        """
        try:
            # Call Postgres RPC function (must be created in migrations)
            result = supabase.rpc('place_order_transaction', {
                'p_confirmation_id': confirmation_id,
                'p_user_id': user_id,
                'p_order_data': order_data
            }).execute()
            
            if not result.data:
                return {'success': False, 'error': 'TRANSACTION_FAILED', 'message': 'Order placement failed'}
            
            return result.data
        
        except Exception as e:
            # postgrest-py raises APIError when RPC JSON contains a "message" key
            # (e.g. {'success': False, 'error': 'CONFIRMATION_ALREADY_USED', 'message': '...'})
            err_args = e.args[0] if getattr(e, "args", None) else None
            if isinstance(err_args, dict) and err_args.get("success") is False and err_args.get("error"):
                return err_args
            # Only fall back if the RPC function itself does not exist (PGRST202)
            if isinstance(err_args, dict) and err_args.get("code") == "PGRST202":
                return self._place_order_fallback(confirmation_id, order_data, user_id)
            raise
    
    def _place_order_fallback(self, confirmation_id: str, order_data: Dict[str, Any], user_id: str) -> Dict[str, Any]:
        """Fallback non-atomic implementation (use until RPC is created)"""
        now = datetime.utcnow().isoformat()
        
        # Atomic claim with expiry check
        result = supabase.table("confirmations").update({
            "used_at": now
        }).eq("id", confirmation_id).eq("user_id", user_id).is_("used_at", "null").gt("expiry", now).execute()
        
        if len(result.data) == 0:
            return {'success': False, 'error': 'CONFIRMATION_ALREADY_USED', 'message': 'Confirmation already used or expired'}
        
        # Create order
        order = supabase.table("orders").insert(order_data).execute().data[0]
        
        # Clear cart
        supabase.table("carts").update({
            'items': [],
            'restaurant_id': None,
            'subtotal': 0,
            'delivery_fee': 0,
            'total': 0
        }).eq("user_id", user_id).execute()
        
        return {'success': True, 'order_id': order['id'], 'order': order}
    
    def create_order(self, order_data: Dict[str, Any]) -> Dict[str, Any]:
        result = supabase.table("orders").insert(order_data).execute()
        return result.data[0]
    
    def get_order(self, order_id: str) -> Optional[Dict[str, Any]]:
        result = supabase.table("orders").select("*").eq("id", order_id).maybe_single().execute()
        return result.data if result else None
    
    def get_user_orders(self, user_id: str) -> List[Dict[str, Any]]:
        result = supabase.table("orders").select("*").eq("user_id", user_id).order("placed_at", desc=True).execute()
        return result.data
    
    def update_order(self, order_id: str, updates: Dict[str, Any]) -> Dict[str, Any]:
        result = supabase.table("orders").update(updates).eq("id", order_id).execute()
        return result.data[0]
    
    def cancel_order_conditional(self, order_id: str, user_id: str) -> int:
        """
        FIXED: Conditionally cancel order (checks user_id + status)
        Returns number of rows updated
        """
        now = datetime.utcnow().isoformat()
        result = supabase.table("orders").update({
            "status": "CANCELLED",
            "status_updated_at": now
        }).eq("id", order_id).eq("user_id", user_id).in_("status", ["PLACED", "ACCEPTED"]).execute()
        
        return len(result.data)

    # ============= Group Order Operations =============

    def create_group_order(self, data: Dict[str, Any]) -> Dict[str, Any]:
        result = supabase.table("group_orders").insert(data).execute()
        return result.data[0]

    def get_group_order_by_token(self, share_token: str) -> Optional[Dict[str, Any]]:
        result = supabase.table("group_orders").select("*").eq("share_token", share_token).maybe_single().execute()
        return result.data if result else None

    def get_group_orders_by_host(self, user_id: str) -> List[Dict[str, Any]]:
        result = supabase.table("group_orders").select("*").eq("host_user_id", user_id).order("created_at", desc=True).execute()
        return result.data

    def update_group_order(self, group_id: str, updates: Dict[str, Any]) -> Dict[str, Any]:
        result = supabase.table("group_orders").update(updates).eq("id", group_id).execute()
        return result.data[0] if result.data else {}

db = SupabaseDB()

# RLS NOTES:
# 1. Enable RLS on all tables in Supabase dashboard
# 2. Create policies:
#    - profiles: users read/write own profile (user_id = auth.uid())
#    - carts: users read/write own cart (user_id = auth.uid())
#    - orders: users read own orders (user_id = auth.uid())
#    - confirmations: users read own confirmations (user_id = auth.uid())
#    - restaurants/dishes: readable by all authenticated users
# 3. Use SUPABASE_SERVICE_KEY for admin operations (bypasses RLS)

# TODO: Create Postgres RPC function for atomic order placement:
# CREATE OR REPLACE FUNCTION place_order_transaction(
#   p_confirmation_id UUID,
#   p_user_id UUID,
#   p_order_data JSONB
# ) RETURNS JSONB AS $$
# DECLARE
#   v_order_id UUID;
# BEGIN
#   -- Claim confirmation (atomic)
#   UPDATE confirmations
#   SET used_at = NOW()
#   WHERE id = p_confirmation_id
#     AND user_id = p_user_id
#     AND used_at IS NULL
#     AND expiry > NOW();
#   
#   IF NOT FOUND THEN
#     RETURN jsonb_build_object('success', false, 'error', 'CONFIRMATION_ALREADY_USED', 'message', 'Confirmation already used or expired');
#   END IF;
#   
#   -- Create order
#   INSERT INTO orders (user_id, restaurant_id, restaurant_name, items, subtotal, delivery_fee, total, address, status, placed_at, status_updated_at, eta)
#   VALUES (
#     (p_order_data->>'user_id')::UUID,
#     (p_order_data->>'restaurant_id')::UUID,
#     p_order_data->>'restaurant_name',
#     p_order_data->'items',
#     (p_order_data->>'subtotal')::NUMERIC,
#     (p_order_data->>'delivery_fee')::NUMERIC,
#     (p_order_data->>'total')::NUMERIC,
#     p_order_data->>'address',
#     p_order_data->>'status',
#     (p_order_data->>'placed_at')::TIMESTAMPTZ,
#     (p_order_data->>'status_updated_at')::TIMESTAMPTZ,
#     (p_order_data->>'eta')::TIMESTAMPTZ
#   ) RETURNING id INTO v_order_id;
#   
#   -- Clear cart
#   UPDATE carts
#   SET items = '[]'::JSONB, restaurant_id = NULL, subtotal = 0, delivery_fee = 0, total = 0
#   WHERE user_id = p_user_id;
#   
#   -- Return success
#   RETURN jsonb_build_object('success', true, 'order_id', v_order_id);
# END;
# $$ LANGUAGE plpgsql;
