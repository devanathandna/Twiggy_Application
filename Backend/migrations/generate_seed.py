"""
Generate SQL seed migration from dataset JSON files
Run this to create 02_seed_data.sql
"""
import json
import os

# Read dataset files (absolute paths)
base_path = r"d:\Twiggy_Application"
restaurants_file = os.path.join(base_path, "Dataset", "twiggy_genie_v1", "restaurants.json")
dishes_file = os.path.join(base_path, "Dataset", "twiggy_genie_v1", "dishes.json")

with open(restaurants_file, 'r', encoding='utf-8') as f:
    restaurants = json.load(f)

with open(dishes_file, 'r', encoding='utf-8') as f:
    dishes = json.load(f)

# Generate SQL
sql_lines = []
sql_lines.append("-- =============================================")
sql_lines.append("-- Twiggy Genie Database Seed")
sql_lines.append("-- Migration 02: Load 120 restaurants + 3,000 dishes")
sql_lines.append("-- Generated from dataset JSON files")
sql_lines.append("-- =============================================\n")

# Insert restaurants
sql_lines.append("-- ============= Insert Restaurants =============")
sql_lines.append("INSERT INTO restaurants (id, name, city, cuisine, description, lat, lng, rating, open_hours, is_open, price_band) VALUES")

restaurant_values = []
for r in restaurants:
    desc = r['description'].replace("'", "''")  # Escape single quotes
    values = f"('{r['id']}', '{r['name']}', '{r['city']}', '{r['cuisine']}', '{desc}', {r['lat']}, {r['lng']}, {r['rating']}, '{r['open_hours']}', {str(r['is_open']).lower()}, {r['price_band']})"
    restaurant_values.append(values)

sql_lines.append(",\n".join(restaurant_values) + ";")
sql_lines.append(f"\n-- {len(restaurants)} restaurants inserted\n")

# Insert dishes
sql_lines.append("-- ============= Insert Dishes =============")
sql_lines.append("INSERT INTO dishes (id, restaurant_id, name, veg_type, jain_friendly, spice_level, allergens, price, prep_minutes, rating) VALUES")

dish_values = []
for d in dishes:
    allergens_array = "ARRAY[" + ", ".join([f"'{a}'" for a in d['allergens']]) + "]" if d['allergens'] else "ARRAY[]::TEXT[]"
    name = d['name'].replace("'", "''")  # Escape single quotes
    values = f"('{d['id']}', '{d['restaurant_id']}', '{name}', '{d['veg_type']}', {str(d['jain_friendly']).lower()}, {d['spice_level']}, {allergens_array}, {d['price']}, {d['prep_minutes']}, {d['rating']})"
    dish_values.append(values)

sql_lines.append(",\n".join(dish_values) + ";")
sql_lines.append(f"\n-- {len(dishes)} dishes inserted\n")

# Success message
sql_lines.append("-- ============= Verification =============")
sql_lines.append("SELECT COUNT(*) AS restaurant_count FROM restaurants;")
sql_lines.append("SELECT COUNT(*) AS dish_count FROM dishes;\n")

sql_lines.append("DO $$")
sql_lines.append("BEGIN")
sql_lines.append("    RAISE NOTICE 'Migration 02 completed successfully!';")
sql_lines.append(f"    RAISE NOTICE 'Loaded {len(restaurants)} restaurants and {len(dishes)} dishes';")
sql_lines.append("END $$;")

# Write SQL file
output_file = "02_seed_data.sql"
with open(output_file, 'w', encoding='utf-8') as f:
    f.write("\n".join(sql_lines))

print(f"✓ Generated: {output_file}")
print(f"  - {len(restaurants)} restaurants")
print(f"  - {len(dishes)} dishes")
print("\nNext: Copy-paste this file into Supabase SQL Editor")
