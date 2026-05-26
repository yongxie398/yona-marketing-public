# Test Plan: Subscription Period Date Fix Verification

## Overview
This test plan verifies that the fix for subscription period dates (`current_period_start` and `current_period_end`) works correctly when switching plans. The test uses the local development database directly without mocking.

## Test Strategy

### Database Connection
- Uses local PostgreSQL database: `postgresql://postgres:postgres@localhost:5432/intelligent_sales_marketing`
- Connects via `app.db.engine` which reads from `settings.DATABASE_URL`
- No mocking - all operations hit the real database

### Test Data Requirements
Need a valid test store and subscription in the local database:
- Store ID: Use an existing store from local DB
- Subscription ID: Use an existing subscription linked to that store
- Plan IDs: Need both "starter" and "growth" plans in the database

## Test Cases

### Test 1: Plan Switch - Period Dates Update (Core Fix)
**Objective**: Verify that `current_period_start` and `current_period_end` are updated when switching plans, even when status stays "active"

**Steps**:
1. Find an existing active subscription in local DB
2. Record initial period dates: `current_period_start` and `current_period_end`
3. Simulate plan switch webhook with:
   - Status: "active" (unchanged)
   - New period dates from Shopify
4. Call `SubscriptionSyncService.sync_from_shopify()`
5. Verify period dates are updated to new values

**Expected Result**:
- Period dates should be updated even though status didn't change
- `current_period_start` should match new value from Shopify
- `current_period_end` should match new value from Shopify

### Test 2: Status Change + Period Update
**Objective**: Verify period dates are updated when status also changes

**Steps**:
1. Set subscription to "paused" state
2. Simulate resume webhook with:
   - Status: "active" (changed from paused)
   - New period dates
3. Call sync service
4. Verify both status and period dates updated

**Expected Result**:
- Status changes to "active"
- Period dates are updated
- Pause columns are cleared

### Test 3: Idempotency - Same Period Dates
**Objective**: Verify that calling sync with same period dates doesn't cause unnecessary updates

**Steps**:
1. Set subscription with specific period dates
2. Call sync service with same period dates
3. Verify `changes_made` returns False

**Expected Result**:
- No database update occurs when dates haven't changed
- `changes_made` should be False

### Test 4: Webhook vs Callback - Both Update Periods
**Objective**: Verify both webhook and callback paths update period dates

**Steps**:
1. Test webhook path with period dates
2. Reset subscription
3. Test callback path with period dates
4. Verify both paths update dates correctly

**Expected Result**:
- Both webhook and callback update period dates
- No difference in behavior between sources

### Test 5: Partial Period Date Update
**Objective**: Verify handling when only one period date is provided

**Steps**:
1. Set subscription with both period dates
2. Call sync with only `current_period_end` (no `current_period_start`)
3. Verify only end date is updated

**Expected Result**:
- Only provided date is updated
- Missing date keeps original value

### Test 6: Invalid Period Date Format
**Objective**: Verify graceful handling of invalid date formats

**Steps**:
1. Call sync with malformed date string
2. Verify error is logged but no exception thrown
3. Verify subscription state is not corrupted

**Expected Result**:
- Error logged but operation continues
- Other fields still updated
- No database corruption

## Implementation Steps

1. **Create test file**: `test_subscription_period_fix.py`
2. **Query existing test data**: Find valid store/subscription IDs from local DB
3. **Implement test cases**: Write async test functions for each case
4. **Add setup/teardown**: Reset subscription state after each test
5. **Run tests**: Execute and verify all pass
6. **Document results**: Record test outcomes

## Test File Structure

```python
# test_subscription_period_fix.py
"""
Test subscription period date fix using local development database.
No mocking - tests hit real database.
"""

import asyncio
from datetime import datetime, timezone, timedelta
from app.db import engine
from app.models.billing import Subscription, Plan
from app.services.subscription_sync_service import SubscriptionSyncService
from sqlalchemy.orm import Session

# Test will query DB to find valid test data
# Or use environment variables for store/subscription IDs

async def test_plan_switch_period_update():
    """Test 1: Core fix - period dates update on plan switch"""
    pass

async def test_status_change_with_period_update():
    """Test 2: Status change + period update"""
    pass

# ... more tests

if __name__ == "__main__":
    asyncio.run(run_all_tests())
```

## Success Criteria

- All 6 test cases pass
- Period dates are correctly updated in database
- No regression in existing functionality
- Logs show correct behavior

## Risks and Mitigation

| Risk | Mitigation |
|------|------------|
| Test data not found | Query DB dynamically, skip if no suitable data |
| Database state corruption | Reset subscription after each test |
| Concurrent modifications | Use unique test store or run sequentially |
| Timezone issues | Use timezone-aware datetimes consistently |

## Post-Test Actions

1. Reset all test subscriptions to original state
2. Verify no test data left in invalid states
3. Document any issues found
4. If tests pass, the fix is verified
