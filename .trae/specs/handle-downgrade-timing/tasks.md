# Tasks for Handle Downgrade Timing Detection

## Task 1: Add detect_downgrade_timing() to SubscriptionSyncService
Implement timing detection method in shared service.

- [x] Add `detect_downgrade_timing()` static method to `subscription_sync_service.py`
- [x] Method compares old_period_end with new_period_start
- [x] Returns "immediate" if new start is before old end
- [x] Returns "next_cycle" if new start equals old end (within 1 hour tolerance)
- [x] Returns "unknown" if dates are missing
- [x] Add comprehensive logging for detection result

## Task 2: Add handle_plan_change() to SubscriptionSyncService  
Implement unified plan change handler in shared service.

- [x] Add `handle_plan_change()` async static method to `subscription_sync_service.py`
- [x] Method accepts subscription, new_plan_id, new_shopify_data, is_downgrade, session
- [x] For downgrades: call detect_downgrade_timing() to determine timing
- [x] For "immediate" timing: update plan_id immediately, clear scheduled fields
- [x] For "next_cycle" timing: set scheduled_plan_id and scheduled_change_date
- [x] For upgrades: always apply immediately
- [x] Add logging for plan change type and timing
- [x] Return True if changes made, False otherwise

## Task 3: Update sync_from_shopify() to use handle_plan_change()
Integrate new plan change handler into existing sync flow.

- [x] Locate plan change detection section in sync_from_shopify() (around line 156-181)
- [x] Replace direct plan_id update with call to handle_plan_change()
- [x] Pass correct parameters including is_downgrade flag
- [x] Ensure webhook handler continues to work correctly
- [x] Add logging to track sync flow

## Task 4: Update callback handler for downgrade timing
Modify billing callback to use shared service.

- [x] Locate downgrade handling in `billing.py` shopify_billing_callback() (lines 1248-1267)
- [x] Add Shopify API call to fetch new subscription details
- [x] Replace direct scheduled fields update with call to handle_plan_change()
- [x] Pass subscription, pending_downgrade_plan_id, new_shopify_data, is_downgrade=True
- [x] Ensure session is passed correctly
- [x] Add error handling for API call failures
- [x] Add logging for callback processing

## Task 5: Verify webhook handler integration
Ensure webhook handler works with updated sync service.

- [x] Review shopify_webhooks.py handle_subscription_update()
- [x] Verify it calls sync_from_shopify() correctly
- [x] Test that plan changes via webhook are handled properly
- [x] Add logging if needed

## Task 6: Write unit tests for detection logic
Create comprehensive tests for timing detection.

- [x] Create test file `tests/unit/test_downgrade_detection.py`
- [x] Test detect_downgrade_timing() with immediate scenario (new start < old end)
- [x] Test detect_downgrade_timing() with next_cycle scenario (new start == old end)
- [x] Test detect_downgrade_timing() with unknown scenario (missing dates)
- [x] Test handle_plan_change() with immediate downgrade
- [x] Test handle_plan_change() with next_cycle downgrade
- [x] Test handle_plan_change() with upgrade
- [x] Ensure all tests pass

## Task 7: Integration testing
Test end-to-end flow in both scenarios.

- [x] Test dev environment flow: immediate downgrade
- [x] Test prod environment flow: next-cycle downgrade
- [x] Verify callback handler works correctly
- [x] Verify webhook handler works correctly
- [x] Check database state is correct after each scenario

# Task Dependencies
- Task 2 depends on Task 1
- Task 3 depends on Task 2
- Task 4 depends on Task 2
- Task 5 depends on Task 3
- Task 6 can run in parallel with Task 4-5
- Task 7 depends on Task 4, 5, 6
