-- Fix spice_level constraint to allow 0
-- Some dishes have spice_level = 0 (no spice)
-- Run this in Supabase SQL Editor if you already ran 01_create_tables.sql

ALTER TABLE dishes DROP CONSTRAINT IF EXISTS dishes_spice_level_check;
ALTER TABLE dishes ADD CONSTRAINT dishes_spice_level_check CHECK (spice_level BETWEEN 0 AND 5);

-- Verify
SELECT 'Constraint fixed! spice_level now allows 0-5' AS status;
