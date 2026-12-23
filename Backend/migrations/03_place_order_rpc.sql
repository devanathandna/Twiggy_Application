-- =============================================
-- Twiggy Genie Database Schema
-- Migration 03: Atomic order placement RPC
-- Run this in the Supabase SQL Editor
-- =============================================

CREATE OR REPLACE FUNCTION place_order_transaction(
  p_confirmation_id UUID,
  p_user_id UUID,
  p_order_data JSONB
) RETURNS JSONB AS $$
DECLARE
  v_order_id UUID;
  v_order JSONB;
BEGIN
  -- Claim confirmation atomically (belongs to user, unused, unexpired)
  UPDATE confirmations
  SET used_at = NOW()
  WHERE id = p_confirmation_id
    AND user_id = p_user_id
    AND used_at IS NULL
    AND expiry > NOW();

  IF NOT FOUND THEN
    RETURN jsonb_build_object(
      'success', false,
      'error', 'CONFIRMATION_ALREADY_USED',
      'message', 'Confirmation already used or expired'
    );
  END IF;

  -- Create order
  INSERT INTO orders (
    user_id, restaurant_id, restaurant_name, items,
    subtotal, delivery_fee, total, address,
    status, placed_at, status_updated_at, eta
  )
  VALUES (
    (p_order_data->>'user_id')::UUID,
    (p_order_data->>'restaurant_id'),
    p_order_data->>'restaurant_name',
    p_order_data->'items',
    (p_order_data->>'subtotal')::NUMERIC,
    (p_order_data->>'delivery_fee')::NUMERIC,
    (p_order_data->>'total')::NUMERIC,
    p_order_data->>'address',
    p_order_data->>'status',
    (p_order_data->>'placed_at')::TIMESTAMPTZ,
    (p_order_data->>'status_updated_at')::TIMESTAMPTZ,
    (p_order_data->>'eta')::TIMESTAMPTZ
  )
  RETURNING id, to_jsonb(orders.*) INTO v_order_id, v_order;

  -- Clear cart
  UPDATE carts
  SET items = '[]'::JSONB,
      restaurant_id = NULL,
      subtotal = 0,
      delivery_fee = 0,
      total = 0
  WHERE user_id = p_user_id;

  RETURN jsonb_build_object(
    'success', true,
    'order_id', v_order_id,
    'order', v_order
  );
END;
$$ LANGUAGE plpgsql;
