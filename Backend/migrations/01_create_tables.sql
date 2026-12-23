-- =============================================
-- Twiggy Genie Database Schema
-- Migration 01: Create all tables
-- Copy-paste this into Supabase SQL Editor
-- =============================================

-- Enable UUID extension
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- ============= Users Table =============
CREATE TABLE IF NOT EXISTS users (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE INDEX idx_users_email ON users(email);

-- ============= Profiles Table =============
CREATE TABLE IF NOT EXISTS profiles (
    user_id UUID PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    diet TEXT NOT NULL CHECK (diet IN ('veg', 'jain', 'eggetarian', 'nonveg')),
    city TEXT NOT NULL,
    allergens TEXT[] DEFAULT '{}',
    budget INTEGER,
    address TEXT,
    lat DECIMAL(10, 8),
    lng DECIMAL(11, 8),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- ============= Restaurants Table =============
CREATE TABLE IF NOT EXISTS restaurants (
    id TEXT PRIMARY KEY,  -- R001-R120
    name TEXT NOT NULL,
    city TEXT NOT NULL,
    cuisine TEXT NOT NULL,
    description TEXT,
    lat DECIMAL(10, 8) NOT NULL,
    lng DECIMAL(11, 8) NOT NULL,
    rating DECIMAL(2, 1) NOT NULL,
    open_hours TEXT NOT NULL,
    is_open BOOLEAN DEFAULT TRUE,
    price_band INTEGER CHECK (price_band BETWEEN 1 AND 4),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE INDEX idx_restaurants_city ON restaurants(city);
CREATE INDEX idx_restaurants_cuisine ON restaurants(cuisine);
CREATE INDEX idx_restaurants_rating ON restaurants(rating DESC);

-- ============= Dishes Table =============
CREATE TABLE IF NOT EXISTS dishes (
    id TEXT PRIMARY KEY,  -- D0001-D3000
    restaurant_id TEXT NOT NULL REFERENCES restaurants(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    veg_type TEXT NOT NULL CHECK (veg_type IN ('veg', 'egg', 'nonveg')),
    jain_friendly BOOLEAN DEFAULT FALSE,
    spice_level INTEGER CHECK (spice_level BETWEEN 1 AND 5),
    allergens TEXT[] DEFAULT '{}',
    price INTEGER NOT NULL,
    prep_minutes INTEGER NOT NULL,
    rating DECIMAL(2, 1) NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE INDEX idx_dishes_restaurant ON dishes(restaurant_id);
CREATE INDEX idx_dishes_veg_type ON dishes(veg_type);
CREATE INDEX idx_dishes_price ON dishes(price);

-- ============= Carts Table =============
CREATE TABLE IF NOT EXISTS carts (
    user_id UUID PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    restaurant_id TEXT REFERENCES restaurants(id) ON DELETE SET NULL,
    restaurant_name TEXT,
    items JSONB DEFAULT '[]',
    subtotal INTEGER DEFAULT 0,
    delivery_fee INTEGER DEFAULT 20,
    total INTEGER DEFAULT 0,
    warnings JSONB DEFAULT '[]',
    confirmation_id UUID,
    confirmation_expiry TIMESTAMP WITH TIME ZONE,
    status TEXT DEFAULT 'open' CHECK (status IN ('open', 'awaiting_confirmation', 'ordered')),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- ============= Confirmations Table =============
CREATE TABLE IF NOT EXISTS confirmations (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    cart_hash TEXT NOT NULL,
    total INTEGER NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    expiry TIMESTAMP WITH TIME ZONE NOT NULL,
    used_at TIMESTAMP WITH TIME ZONE
);

CREATE INDEX idx_confirmations_user ON confirmations(user_id);
CREATE INDEX idx_confirmations_expiry ON confirmations(expiry);

-- ============= Orders Table =============
CREATE TABLE IF NOT EXISTS orders (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    restaurant_id TEXT NOT NULL REFERENCES restaurants(id),
    restaurant_name TEXT NOT NULL,
    items JSONB NOT NULL,
    subtotal INTEGER NOT NULL,
    delivery_fee INTEGER NOT NULL,
    total INTEGER NOT NULL,
    address TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('PLACED', 'ACCEPTED', 'PREPARING', 'OUT_FOR_DELIVERY', 'DELIVERED', 'CANCELLED')),
    placed_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    status_updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    cancelled_at TIMESTAMP WITH TIME ZONE,
    eta TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE INDEX idx_orders_user ON orders(user_id);
CREATE INDEX idx_orders_status ON orders(status);
CREATE INDEX idx_orders_placed_at ON orders(placed_at DESC);

-- ============= API Tokens Table (for /api/eval/token) =============
CREATE TABLE IF NOT EXISTS api_tokens (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    token_hash TEXT UNIQUE NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    expires_at TIMESTAMP WITH TIME ZONE
);

CREATE INDEX idx_api_tokens_hash ON api_tokens(token_hash);
CREATE INDEX idx_api_tokens_user ON api_tokens(user_id);

-- ============= Enable Row Level Security (RLS) =============
ALTER TABLE users ENABLE ROW LEVEL SECURITY;
ALTER TABLE profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE carts ENABLE ROW LEVEL SECURITY;
ALTER TABLE orders ENABLE ROW LEVEL SECURITY;
ALTER TABLE confirmations ENABLE ROW LEVEL SECURITY;

-- For now, allow all operations (backend will handle auth)
-- In production, add proper RLS policies

-- ============= Success Message =============
DO $$
BEGIN
    RAISE NOTICE 'Migration 01 completed successfully!';
    RAISE NOTICE 'Next steps:';
    RAISE NOTICE '1. Run migration 02 to seed restaurants and dishes';
    RAISE NOTICE '2. Configure RLS policies if needed';
END $$;
