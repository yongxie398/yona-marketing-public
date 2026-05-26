# Test Uninstall Functionality with Local Database Plan

## Overview
Create and execute a test for the uninstall functionality that uses the actual local PostgreSQL database without any mocking.

## Test Requirements

1. **Use Local Database**: Connect to the actual PostgreSQL database at `localhost:5432/intelligent_sales_marketing`
2. **No Mocking**: All operations should be real database operations
3. **Test Scenarios**:
   - Test uninstall with active subscription
   - Test uninstall with no subscription
   - Test reinstall after uninstall
   - Verify all fields are updated correctly

## Test Implementation Steps

### Step 1: Create Test Script
Create a test script that:
- Connects to the local database using the existing configuration
- Creates a test store with an active subscription
- Calls the `uninstall_store()` method
- Verifies the results in the database
- Cleans up test data after completion

### Step 2: Test Data Setup
1. Create a test store with:
   - Status: 'active'
   - Paused: FALSE
   - Domain: 'test-uninstall-store.myshopify.com'
   
2. Create a test subscription with:
   - Status: 'active'
   - Store ID: matching the test store
   - Plan ID: existing plan (e.g., starter plan)

### Step 3: Execute Uninstall Test
1. Call `StoreService.uninstall_store(store_id)`
2. Verify database state:
   - Store status = 'uninstalled'
   - Store paused = TRUE
   - Store uninstalled_at is not NULL
   - Subscription status remains (handled by webhook)

### Step 4: Test Reinstall
1. Call `StoreService.reactivate_and_update_store()` or similar
2. Verify store is reactivated correctly

### Step 5: Cleanup
- Delete test store
- Delete test subscription
- Verify cleanup

## Files to Create

1. **Test Script**: `backend/tests/test_uninstall_local_db.py`
   - Main test script with all test scenarios
   
2. **Test Utilities**: Reuse existing test utilities from `backend/tests/`

## Test Scenarios

### Scenario 1: Uninstall Active Store with Subscription
**Steps**:
1. Create test store (status='active', paused=FALSE)
2. Create test subscription (status='active')
3. Call uninstall_store()
4. Verify:
   - Store status = 'uninstalled'
   - Store paused = TRUE
   - Store uninstalled_at is set
   - Subscription status unchanged (webhook handles this)

### Scenario 2: Uninstall Store Without Subscription
**Steps**:
1. Create test store (status='active', paused=FALSE)
2. Call uninstall_store()
3. Verify:
   - Store status = 'uninstalled'
   - Store paused = TRUE
   - Store uninstalled_at is set

### Scenario 3: Reinstall After Uninstall
**Steps**:
1. Create and uninstall test store
2. Call reactivate_and_update_store()
3. Verify:
   - Store status = 'active'
   - Store paused = FALSE (or remains TRUE depending on implementation)
   - Store uninstalled_at is NULL or unchanged

## Success Criteria

1. All database operations complete without errors
2. Store fields are updated correctly:
   - `status` → 'uninstalled'
   - `paused` → TRUE
   - `uninstalled_at` → timestamp
3. Logs show successful uninstall messages
4. Cleanup removes all test data

## Risks and Mitigation

**Risk**: Test data may conflict with existing data
**Mitigation**: Use unique test identifiers (UUIDs, timestamps in domain names)

**Risk**: Database connection issues
**Mitigation**: Verify database is running before test, provide clear error messages

**Risk**: Leftover test data on failure
**Mitigation**: Use try/finally blocks to ensure cleanup, or create cleanup script
