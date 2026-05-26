-- Migration: 022_cleanup_test_plans.sql
-- Date: 2026-04-28
-- Description: Remove test plan variants that were created during integration tests
-- Fixes: GAP-9 — 12 test plans with slugs like starter_test_*, growth_test_* clutter the plans table

-- Step 1: Check if any subscriptions reference test plans
-- If any exist, migrate them to the core plans first
DO $$
DECLARE
    test_sub_count INTEGER;
BEGIN
    SELECT COUNT(*) INTO test_sub_count
    FROM subscriptions s
    JOIN plans p ON p.id = s.plan_id
    WHERE p.slug LIKE '%\_test\_%' ESCAPE '\';
    
    IF test_sub_count > 0 THEN
        -- Migrate subscriptions on test starter plans to the real starter plan
        UPDATE subscriptions
        SET plan_id = (SELECT id FROM plans WHERE slug = 'starter' LIMIT 1)
        WHERE plan_id IN (
            SELECT id FROM plans WHERE slug LIKE 'starter\_test\_%' ESCAPE '\'
        );
        
        -- Migrate subscriptions on test growth plans to the real growth plan
        UPDATE subscriptions
        SET plan_id = (SELECT id FROM plans WHERE slug = 'growth' LIMIT 1)
        WHERE plan_id IN (
            SELECT id FROM plans WHERE slug LIKE 'growth\_test\_%' ESCAPE '\'
        );
        
        RAISE NOTICE 'Migrated % subscriptions from test plans to core plans', test_sub_count;
    END IF;
END $$;

-- Step 2: Delete test plans
DELETE FROM plans WHERE slug LIKE '%\_test\_%' ESCAPE '\';

-- Verification
-- SELECT slug, name FROM plans ORDER BY slug;
