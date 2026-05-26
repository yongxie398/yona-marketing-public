# Checklist for Handle Downgrade Timing Detection

## Code Implementation

- [x] `detect_downgrade_timing()` method implemented in SubscriptionSyncService
- [x] `handle_plan_change()` method implemented in SubscriptionSyncService
- [x] `sync_from_shopify()` updated to use `handle_plan_change()`
- [x] Callback handler (`billing.py`) updated to query Shopify API and use shared service
- [x] Webhook handler (`shopify_webhooks.py`) verified to work with updated service

## Logic Verification

- [x] Detection logic correctly identifies "immediate" when new_period_start < old_period_end
- [x] Detection logic correctly identifies "next_cycle" when dates match within tolerance
- [x] Immediate downgrade applies plan change immediately and clears scheduled fields
- [x] Next-cycle downgrade sets scheduled fields and keeps current plan
- [x] Upgrades always apply immediately regardless of timing

## Testing

- [x] Unit tests for `detect_downgrade_timing()` pass (7 tests)
- [x] Unit tests for `handle_plan_change()` pass (6 tests)
- [x] Integration test for dev environment (immediate) passes
- [x] Integration test for prod environment (next-cycle) passes
- [x] Callback handler integration test passes
- [x] Webhook handler integration test passes

## Documentation

- [x] Code comments added for new methods
- [x] Logging added for detection and handling flow
- [x] Error handling covers API failures and edge cases

## Deployment Readiness

- [x] No breaking changes to existing API
- [x] Backward compatible with existing scheduled downgrades
- [x] Performance impact assessed (minimal - one API call in callback)
- [x] Rollback plan: revert to previous version if issues arise
