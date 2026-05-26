# Restore Subscription Inconsistency Plan

## 1. Current State Analysis

### Database State (Store: c0bd2655-f86e-4441-bf59-a7080e72f3e5)

| Field | Current Value | Expected Value | Status |
|-------|---------------|----------------|--------|
| `status` | `active` | `active` | ✅ Correct |
| `shopify_status` | `cancelled` | `active` | ❌ **WRONG** |
| `cancelled_at` | `null` | `null` | ✅ Correct |
| `plan_id` | Growth (cfdb0e30...) | Starter (4961ace7...) | ❌ **WRONG** |
| `scheduled_plan_id` | Starter (4961ace7...) | `null` | ❌ **WRONG** |
| `scheduled_change_date` | 2026-05-21 | `null` | ❌ **WRONG** |
| `pending_downgrade` | `false` | `false` | ✅ Correct |
| `pending_downgrade_plan_id` | Starter (4961ace7...) | `null` | ❌ **WRONG** |
| `current_period_start` | 2026-04-21 | 2026-04-21 | ✅ Correct |
| `current_period_end` | 2026-05-21 | 2026-05-21 | ✅ Correct |

### Shopify API State (from previous query)

```json
{
  "id": "gid://shopify/AppSubscription/35975627040",
  "name": "Yona Marketing - Starter",
  "status": "ACTIVE",
  "createdAt": "2026-04-21T03:05:01Z",
  "currentPeriodEnd": "2026-05-21T03:06:20Z"
}
```

### Root Cause

This is a **completed immediate downgrade** scenario:
1. User downgraded from Growth to Starter on 2026-04-21
2. Shopify immediately created new subscription with Starter plan
3. Our system incorrectly:
   - Set `shopify_status` to `cancelled` (should be `active`)
   - Kept `plan_id` as Growth (should be Starter)
   - Set `scheduled_plan_id` to Starter (should be `null` since it's immediate)
   - Set `scheduled_change_date` to period end (should be `null`)

---

## 2. Restoration Strategy

### Option A: Manual SQL Fix (Recommended for this case)

Directly update the database to match Shopify's actual state:

```sql
-- Update subscription to match Shopify state
UPDATE subscriptions 
SET 
    plan_id = '4961ace7-8048-49ee-96ef-5255e721e69c',  -- Starter
    shopify_status = 'active',
    scheduled_plan_id = NULL,
    scheduled_change_date = NULL,
    pending_downgrade_plan_id = NULL,
    updated_at = NOW()
WHERE id = 'fd8efe0a-3564-4112-9f01-da7331c91aee';
```

### Option B: Use Sync Service

Trigger a sync from Shopify to automatically correct the state:

```python
# This would be done via API or script
await SubscriptionSyncService.sync_from_shopify(
    subscription=subscription,
    shopify_data=shopify_api_response,
    source="manual_restore"
)
```

### Recommended: Option A (Manual SQL)

Reasons:
1. Simple and direct
2. No risk of side effects from sync logic
3. Can be done immediately
4. Easy to verify

---

## 3. Restoration Script

### Script: restore_subscription.py

```python
#!/usr/bin/env python3
"""
Restore subscription inconsistency for store c0bd2655-f86e-4441-bf59-a7080e72f3e5

This script fixes the following inconsistencies:
1. shopify_status: 'cancelled' -> 'active'
2. plan_id: Growth -> Starter
3. scheduled_plan_id: Starter -> NULL
4. scheduled_change_date: 2026-05-21 -> NULL
5. pending_downgrade_plan_id: Starter -> NULL
"""

import asyncio
import sys
sys.path.insert(0, 'e:\\workspaces\\ai_revenue_agent\\yona-marketing\\backend')

from app.db import SessionLocal
from sqlalchemy import text
from datetime import datetime, timezone

# Configuration
STORE_ID = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5'
SUBSCRIPTION_ID = 'fd8efe0a-3564-4112-9f01-da7331c91aee'
CORRECT_PLAN_ID = '4961ace7-8048-49ee-96ef-5255e721e69c'  # Starter

async def restore_subscription():
    print('='*80)
    print('SUBSCRIPTION RESTORATION SCRIPT')
    print('='*80)
    print(f"Store ID: {STORE_ID}")
    print(f"Subscription ID: {SUBSCRIPTION_ID}")
    print()
    
    with SessionLocal() as session:
        # Step 1: Get current state
        print('Step 1: Getting current subscription state...')
        result = session.execute(text("""
            SELECT 
                s.id,
                s.plan_id,
                p1.name as plan_name,
                s.shopify_status,
                s.status,
                s.scheduled_plan_id,
                p2.name as scheduled_plan_name,
                s.scheduled_change_date,
                s.pending_downgrade_plan_id,
                s.cancelled_at,
                s.updated_at
            FROM subscriptions s
            LEFT JOIN plans p1 ON s.plan_id = p1.id
            LEFT JOIN plans p2 ON s.scheduled_plan_id = p2.id
            WHERE s.id = :subscription_id
        """), {"subscription_id": SUBSCRIPTION_ID})
        
        row = result.fetchone()
        if not row:
            print("❌ Subscription not found!")
            return
        
        print("Current State:")
        print(f"  Plan: {row.plan_name} ({row.plan_id})")
        print(f"  Local Status: {row.status}")
        print(f"  Shopify Status: {row.shopify_status}")
        print(f"  Scheduled Plan: {row.scheduled_plan_name} ({row.scheduled_plan_id})")
        print(f"  Scheduled Change Date: {row.scheduled_change_date}")
        print(f"  Pending Downgrade Plan ID: {row.pending_downgrade_plan_id}")
        print()
        
        # Step 2: Show what will be changed
        print('Step 2: Planned changes...')
        changes = []
        
        if row.shopify_status != 'active':
            changes.append(f"  shopify_status: '{row.shopify_status}' -> 'active'")
        if str(row.plan_id) != CORRECT_PLAN_ID:
            changes.append(f"  plan_id: '{row.plan_id}' -> '{CORRECT_PLAN_ID}' (Starter)")
        if row.scheduled_plan_id is not None:
            changes.append(f"  scheduled_plan_id: '{row.scheduled_plan_id}' -> NULL")
        if row.scheduled_change_date is not None:
            changes.append(f"  scheduled_change_date: '{row.scheduled_change_date}' -> NULL")
        if row.pending_downgrade_plan_id is not None:
            changes.append(f"  pending_downgrade_plan_id: '{row.pending_downgrade_plan_id}' -> NULL")
        
        if not changes:
            print("✅ No changes needed - subscription is already consistent!")
            return
        
        print("Changes to be made:")
        for change in changes:
            print(change)
        print()
        
        # Step 3: Confirm
        print('Step 3: Confirmation required')
        confirm = input("Type 'RESTORE' to apply these changes: ")
        
        if confirm != 'RESTORE':
            print("❌ Restoration cancelled by user")
            return
        
        # Step 4: Apply changes
        print()
        print('Step 4: Applying changes...')
        
        session.execute(text("""
            UPDATE subscriptions 
            SET 
                plan_id = :correct_plan_id,
                shopify_status = 'active',
                scheduled_plan_id = NULL,
                scheduled_change_date = NULL,
                pending_downgrade_plan_id = NULL,
                updated_at = :now
            WHERE id = :subscription_id
        """), {
            "correct_plan_id": CORRECT_PLAN_ID,
            "subscription_id": SUBSCRIPTION_ID,
            "now": datetime.now(timezone.utc)
        })
        
        session.commit()
        
        # Step 5: Verify
        print('Step 5: Verifying changes...')
        result = session.execute(text("""
            SELECT 
                s.id,
                p.name as plan_name,
                s.shopify_status,
                s.status,
                s.scheduled_plan_id,
                s.scheduled_change_date,
                s.pending_downgrade_plan_id
            FROM subscriptions s
            LEFT JOIN plans p ON s.plan_id = p.id
            WHERE s.id = :subscription_id
        """), {"subscription_id": SUBSCRIPTION_ID})
        
        row = result.fetchone()
        print()
        print('Updated State:')
        print(f"  Plan: {row.plan_name}")
        print(f"  Local Status: {row.status}")
        print(f"  Shopify Status: {row.shopify_status}")
        print(f"  Scheduled Plan: {row.scheduled_plan_id}")
        print(f"  Scheduled Change Date: {row.scheduled_change_date}")
        print(f"  Pending Downgrade Plan ID: {row.pending_downgrade_plan_id}")
        print()
        
        # Validation
        is_valid = (
            row.shopify_status == 'active' and
            row.plan_name == 'Starter' and
            row.scheduled_plan_id is None and
            row.scheduled_change_date is None and
            row.pending_downgrade_plan_id is None
        )
        
        if is_valid:
            print('✅ Restoration completed successfully!')
            print('   Subscription is now consistent with Shopify.')
        else:
            print('⚠️  Restoration may have issues. Please verify manually.')
    
    print()
    print('='*80)

if __name__ == '__main__':
    asyncio.run(restore_subscription())
```

---

## 4. Alternative: Direct SQL Commands

If you prefer to run SQL directly instead of the script:

```sql
-- Before: Check current state
SELECT 
    id,
    plan_id,
    status,
    shopify_status,
    scheduled_plan_id,
    scheduled_change_date,
    pending_downgrade_plan_id
FROM subscriptions 
WHERE id = 'fd8efe0a-3564-4112-9f01-da7331c91aee';

-- Restore: Fix the inconsistencies
UPDATE subscriptions 
SET 
    plan_id = '4961ace7-8048-49ee-96ef-5255e721e69c',  -- Starter
    shopify_status = 'active',
    scheduled_plan_id = NULL,
    scheduled_change_date = NULL,
    pending_downgrade_plan_id = NULL,
    updated_at = NOW()
WHERE id = 'fd8efe0a-3564-4112-9f01-da7331c91aee';

-- After: Verify the fix
SELECT 
    s.id,
    p.name as plan_name,
    s.status,
    s.shopify_status,
    s.scheduled_plan_id,
    s.scheduled_change_date,
    s.pending_downgrade_plan_id
FROM subscriptions s
LEFT JOIN plans p ON s.plan_id = p.id
WHERE s.id = 'fd8efe0a-3564-4112-9f01-da7331c91aee';
```

---

## 5. Post-Restoration Verification

After running the restoration:

1. **Verify in Database**:
   ```sql
   SELECT * FROM subscriptions WHERE id = 'fd8efe0a-3564-4112-9f01-da7331c91aee';
   ```

2. **Verify with Shopify API**:
   ```bash
   python scripts/query_shopify_subscription_status.py
   ```

3. **Check Store Status**:
   ```sql
   SELECT paused FROM stores WHERE id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5';
   ```

---

## 6. Rollback Plan

If restoration causes issues:

```sql
-- Rollback to previous state (if needed)
UPDATE subscriptions 
SET 
    plan_id = 'cfdb0e30-fa0d-4f7c-be53-64fa6c4cdc6b',  -- Growth
    shopify_status = 'cancelled',
    scheduled_plan_id = '4961ace7-8048-49ee-96ef-5255e721e69c',
    scheduled_change_date = '2026-05-21 10:00:00+00',
    pending_downgrade_plan_id = '4961ace7-8048-49ee-96ef-5255e721e69c',
    updated_at = NOW()
WHERE id = 'fd8efe0a-3564-4112-9f01-da7331c91aee';
```
