# Twiggy Genie - Database Migrations

This folder contains SQL migrations to set up your Supabase database.

## Setup Instructions

### Step 1: Create Supabase Project
1. Go to https://supabase.com
2. Create a new project (free tier)
3. Wait for database to provision (~2 minutes)

### Step 2: Run Migrations in Order

#### Migration 01: Create Tables
1. Open Supabase Dashboard → SQL Editor
2. Copy contents of `01_create_tables.sql`
3. Paste into SQL Editor
4. Click "Run"
5. ✅ You should see: "Migration 01 completed successfully!"

#### Migration 02: Seed Data
1. Copy contents of `02_seed_data.sql`
2. Paste into SQL Editor
3. Click "Run"
4. ✅ You should see:
   - restaurant_count: 120
   - dish_count: 3000
   - "Migration 02 completed successfully!"

### Step 3: Get Credentials
After migrations complete, go to:
- Project Settings → API
- Copy these values:
  - **Project URL** (e.g., https://xyz.supabase.co)
  - **anon public** key (for frontend)
  - **service_role** key (for backend - keep secret!)

### Step 4: Configure Backend
Create `Backend/.env`:
```
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_ANON_KEY=your-anon-key-here
SUPABASE_SERVICE_KEY=your-service-role-key-here
JWT_SECRET=your-random-secret-here
```

### Step 5: Verify
Run these queries in SQL Editor to verify:
```sql
-- Check restaurants
SELECT COUNT(*) FROM restaurants;
-- Should return 120

-- Check dishes
SELECT COUNT(*) FROM dishes;
-- Should return 3000

-- Check cities
SELECT DISTINCT city FROM restaurants ORDER BY city;
-- Should return: Bengaluru, Chennai, Delhi, Hyderabad, Mumbai, Pune

-- Sample restaurant
SELECT * FROM restaurants WHERE id = 'R001';
```

## Files

- `01_create_tables.sql` - Creates all 8 tables (users, profiles, restaurants, dishes, carts, confirmations, orders, api_tokens)
- `02_seed_data.sql` - Loads 120 restaurants + 3,000 dishes from dataset
- `generate_seed.py` - Python script to regenerate seed SQL from JSON files (already run)
- `README.md` - This file

## Troubleshooting

**Error: "relation already exists"**
- Tables already created. Skip migration 01 or drop tables first.

**Error: "duplicate key value"**
- Data already seeded. Clear tables:
  ```sql
  TRUNCATE restaurants CASCADE;
  TRUNCATE dishes CASCADE;
  ```
  Then re-run migration 02.

**Migration 02 is too large**
- If SQL Editor times out, split into chunks:
  - Run restaurants INSERT first
  - Then run dishes INSERT separately

## Next Steps

After migrations complete:
1. ✅ Configure `.env` with Supabase credentials
2. ✅ Run backend: `uvicorn main:app --reload`
3. ✅ Test health endpoint: `http://localhost:8000/health`
4. ✅ Update frontend to use same Supabase project

---

Generated for Twiggy Genie - Phase 1
