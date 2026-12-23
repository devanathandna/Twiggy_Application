"""
Seed Supabase database with restaurants and dishes
Run this after creating tables: python seed_supabase.py
"""
import json
import os
from supabase import create_client, Client
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_SERVICE_KEY = os.getenv("SUPABASE_SERVICE_KEY")

if not SUPABASE_URL or not SUPABASE_SERVICE_KEY:
    print("❌ Error: SUPABASE_URL and SUPABASE_SERVICE_KEY must be set in .env")
    exit(1)

# Create Supabase client
supabase: Client = create_client(SUPABASE_URL, SUPABASE_SERVICE_KEY)

# Load dataset
base_path = r"d:\Twiggy_Application\Dataset\twiggy_genie_v1"
restaurants_file = os.path.join(base_path, "restaurants.json")
dishes_file = os.path.join(base_path, "dishes.json")

print("Loading dataset...")
with open(restaurants_file, 'r', encoding='utf-8') as f:
    restaurants = json.load(f)

with open(dishes_file, 'r', encoding='utf-8') as f:
    dishes = json.load(f)

print(f"✓ Loaded {len(restaurants)} restaurants and {len(dishes)} dishes")

# Insert restaurants in batches
print("\nInserting restaurants...")
batch_size = 50
for i in range(0, len(restaurants), batch_size):
    batch = restaurants[i:i+batch_size]
    try:
        supabase.table("restaurants").insert(batch).execute()
        print(f"  ✓ Inserted {i+len(batch)}/{len(restaurants)} restaurants")
    except Exception as e:
        print(f"  ❌ Error inserting restaurants batch {i//batch_size + 1}: {e}")

# Insert dishes in batches
print("\nInserting dishes...")
for i in range(0, len(dishes), batch_size):
    batch = dishes[i:i+batch_size]
    try:
        supabase.table("dishes").insert(batch).execute()
        print(f"  ✓ Inserted {i+len(batch)}/{len(dishes)} dishes")
    except Exception as e:
        print(f"  ❌ Error inserting dishes batch {i//batch_size + 1}: {e}")

# Verify counts
print("\n=== Verification ===")
restaurant_count = supabase.table("restaurants").select("id", count="exact").execute()
dish_count = supabase.table("dishes").select("id", count="exact").execute()

print(f"✓ Restaurants in database: {restaurant_count.count}")
print(f"✓ Dishes in database: {dish_count.count}")

if restaurant_count.count == 120 and dish_count.count == 3000:
    print("\n🎉 Database seeded successfully!")
else:
    print(f"\n⚠️  Warning: Expected 120 restaurants and 3000 dishes")
    print(f"   Got {restaurant_count.count} restaurants and {dish_count.count} dishes")
