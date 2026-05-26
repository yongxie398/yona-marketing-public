# Plan: Sync Essential Configuration Data from Local to Supabase

## Production Readiness Analysis

### 1. PLANS — Issues Found ⚠️

| Plan | Issue | Recommendation |
|------|-------|----------------|
| **Starter** | `description` says "First month free, then 8% of recovered revenue" but `price_monthly=0` — it's actually free forever, not just first month. The `first_month_free=True` flag is correct but the description is misleading. | **Fix description** to: "Free to start. 8% fee on recovered revenue above $200 free tier." |
| **Starter** | `features` says "Up to 20 AI emails/month" but `ai_messages_limit=500` — contradictory. | **Fix features** to match `ai_messages_limit=500`: "Up to 500 AI emails/month,$200 free recovered revenue,8% fee on recovered revenue above free tier" |
| **Starter** | `is_recommended=False` — Starter is typically the entry point. | **Set `is_recommended=True`** for Starter (or Growth, depending on business strategy) |
| **Growth** | `description` says "$39/month" but `price_monthly=19.00` — price mismatch! | **Fix description** to: "For established stores. $19/month + 5% of recovered revenue." |
| **Growth** | `is_recommended=False` — Growth is the premium tier. | **Set `is_recommended=True`** for Growth (recommended plan) |
| **Test Cache Starter** | Test plan with `is_active=True` — should NOT be in production | **Do NOT sync** to Supabase. If already in Supabase, deactivate. |
| **Test Cache Growth** | Test plan with `is_active=True` — should NOT be in production | **Do NOT sync** to Supabase. If already in Supabase, deactivate. |

### 2. CONTENT_TEMPLATES — Production Ready ✅

All 22 templates look production-ready:
- 5 campaign types: cart_abandonment, browse_abandonment, checkout_abandonment, post_purchase, re_engagement
- 2 refund templates: refund_confirmation, refund_rejection (professional voice only)
- 4 brand voices: friendly, minimal, playful, professional
- HTML email templates with responsive design, product cards, CTAs
- Subject lines use proper template variables ({first_name}, {store_name}, {product_name})

**No modifications needed.** All templates can be synced as-is.

### 3. AI_PROMPT_TEMPLATES — Production Ready ✅

All 20 templates look production-ready:
- Consistent system prompts per campaign type
- Proper template variables ({brand_voice}, {first_name}, {products_in_cart}, {product_name}, {store_name})
- Updated timestamps show ongoing refinement (last updated April 2026)

**No modifications needed.** All templates can be synced as-is.

### 4. SYSTEM_FLAGS — Empty, No Sync Needed

Both local and Supabase are empty. No action needed.

### 5. REFUND_POLICIES — Empty, Consider Adding Defaults

Both local and Supabase are empty. Consider adding default refund policies per plan:
- Starter: 14-day auto-refund, $100 max, prorated enabled
- Growth: 14-day auto-refund, $200 max, prorated enabled

**Recommendation:** Add default refund policies before or after sync.

## Implementation Steps

### Step 1: Create the data sync script

**File**: `backend/scripts/sync_config_data_to_supabase.py`

The script will:
1. Connect to both local and Supabase databases
2. Fix production issues in local plans first (description, features, is_recommended)
3. Sync plans (only starter + growth, skip test plans)
4. Sync content_templates (upsert all 22, delete 3 orphans with brand_voice=NULL)
5. Sync ai_prompt_templates (upsert all 20)
6. Optionally seed refund_policies with defaults
7. Verify by re-comparing

### Step 2: Fix plans data before sync

Apply these corrections to LOCAL database first, then sync to Supabase:

```sql
-- Fix Starter plan
UPDATE plans SET
  description = 'Free to start. 8% fee on recovered revenue above $200 free tier.',
  features = 'Up to 500 AI emails/month,$200 free recovered revenue,8% fee on recovered revenue above free tier',
  is_recommended = True
WHERE slug = 'starter';

-- Fix Growth plan
UPDATE plans SET
  description = 'For established stores. $19/month + 5% of recovered revenue.',
  is_recommended = True
WHERE slug = 'growth';
```

### Step 3: Sync plans to Supabase

Use `ON CONFLICT (slug) DO UPDATE` to upsert:
- Starter: full row from local (with fixes applied)
- Growth: full row from local (with fixes applied)
- Skip: test-cache-starter, test-cache-growth

### Step 4: Sync content_templates to Supabase

- INSERT 10 missing templates using local data (preserving UUIDs)
- UPDATE 8 existing templates with latest local versions
- DELETE 3 orphan rows (brand_voice IS NULL) from Supabase
- Use `ON CONFLICT (campaign_type, brand_voice) DO UPDATE` for upserts

### Step 5: Sync ai_prompt_templates to Supabase

- INSERT 6 missing templates using local data (preserving UUIDs)
- UPDATE 14 existing templates with latest local versions
- Use `ON CONFLICT (campaign_type, brand_voice) DO UPDATE` for upserts

### Step 6: Seed refund_policies (optional)

Insert default refund policies for both plans:

```sql
INSERT INTO refund_policies (id, plan_slug, auto_refund_days, auto_refund_max_amount, prorated_refund_enabled, is_active)
VALUES
  (gen_random_uuid(), 'starter', 14, 100.00, true, true),
  (gen_random_uuid(), 'growth', 14, 200.00, true, true)
ON CONFLICT DO NOTHING;
```

### Step 7: Verify

- Re-compare all config tables after sync
- Print final summary with row counts

## Key Design Decisions

1. **Fix local data first**: Correct the plans data in local before syncing to ensure Supabase gets clean data
2. **Use business keys for upsert**: `slug` for plans, `(campaign_type, brand_voice)` for templates
3. **Use `ON CONFLICT ... DO UPDATE`** pattern for idempotent upserts
4. **Local is source of truth**: All data flows Local → Supabase only
5. **Skip test plans**: Plans with slug starting with `test-` are excluded from sync
6. **Delete orphans**: Supabase rows with `brand_voice IS NULL` are deleted
7. **Preserve UUIDs**: Use local UUIDs for INSERTs so foreign key references are consistent
8. **Dry-run by default**: Must use `--execute` flag to apply changes

## Execution Order

1. Fix plans data in local (description, features, is_recommended)
2. Sync plans to Supabase
3. Sync content_templates to Supabase
4. Sync ai_prompt_templates to Supabase
5. Seed refund_policies (optional)
6. Verify all tables
