# Handle Downgrade Timing Detection Spec

## Why
Shopify has different downgrade behaviors between development and production environments:
- **Dev**: Downgrades take effect immediately (current cycle)
- **Prod**: Downgrades take effect at end of billing cycle (next cycle)

Our current implementation assumes all downgrades are next-cycle, causing incorrect plan states in dev environment.

## What Changes
- Add `detect_downgrade_timing()` method to SubscriptionSyncService
- Add `handle_plan_change()` method to SubscriptionSyncService  
- Update callback handler to query Shopify API and use shared service
- Update webhook handler to use shared service for plan changes
- **BREAKING**: None - existing scheduled fields behavior preserved for prod

## Impact
- Affected specs: Billing, Subscription Management
- Affected code:
  - `app/services/subscription_sync_service.py`
  - `app/api/v1/endpoints/billing.py` (callback handler)
  - `app/api/v1/endpoints/shopify_webhooks.py` (webhook handler)

## ADDED Requirements

### Requirement: Downgrade Timing Detection
The system SHALL detect whether a downgrade is immediate or next-cycle by comparing billing period dates.

#### Scenario: Dev Environment Immediate Downgrade
- **GIVEN** old subscription period ends on 5.15
- **WHEN** new subscription period starts on 4.20 (before old end)
- **THEN** detect_downgrade_timing() returns "immediate"
- **AND** plan change is applied immediately

#### Scenario: Prod Environment Next-Cycle Downgrade
- **GIVEN** old subscription period ends on 5.15
- **WHEN** new subscription period starts on 5.15 (same as old end)
- **THEN** detect_downgrade_timing() returns "next_cycle"
- **AND** plan change is scheduled for period end

### Requirement: Shared Plan Change Handler
The system SHALL provide a unified `handle_plan_change()` method that both callback and webhook handlers use.

#### Scenario: Callback Handler Uses Shared Service
- **GIVEN** merchant approves downgrade in Shopify
- **WHEN** callback is received
- **THEN** handler queries Shopify API for new subscription details
- **AND** calls SubscriptionSyncService.handle_plan_change()
- **AND** subscription is updated based on detected timing

#### Scenario: Webhook Handler Uses Shared Service
- **GIVEN** Shopify sends subscription update webhook
- **WHEN** webhook handler processes the event
- **THEN** handler calls SubscriptionSyncService.sync_from_shopify()
- **AND** sync_from_shopify() internally calls handle_plan_change() for plan changes

### Requirement: Immediate Downgrade Application
The system SHALL immediately apply plan changes when downgrade timing is "immediate".

#### Scenario: Immediate Downgrade in Dev
- **GIVEN** detect_downgrade_timing() returns "immediate"
- **WHEN** handle_plan_change() is called
- **THEN** subscription.plan_id is updated to new plan
- **AND** subscription.scheduled_plan_id is set to None
- **AND** subscription.scheduled_change_date is set to None
- **AND** subscription.pending_downgrade is set to False

### Requirement: Next-Cycle Downgrade Scheduling
The system SHALL schedule plan changes for next cycle when downgrade timing is "next_cycle".

#### Scenario: Next-Cycle Downgrade in Prod
- **GIVEN** detect_downgrade_timing() returns "next_cycle"
- **WHEN** handle_plan_change() is called
- **THEN** subscription.plan_id remains unchanged
- **AND** subscription.scheduled_plan_id is set to new plan
- **AND** subscription.scheduled_change_date is set to current_period_end
- **AND** subscription.pending_downgrade is set to False

## MODIFIED Requirements

### Requirement: Existing Downgrade Callback Handler
**Current**: Callback handler always schedules downgrade for next cycle

**Modified**: Callback handler detects timing and applies immediate or scheduled change

#### Scenario: Downgrade Callback with Timing Detection
- **GIVEN** action="downgrade" in callback
- **WHEN** shopify_billing_callback() is invoked
- **THEN** it fetches new subscription details from Shopify API
- **AND** calls SubscriptionSyncService.handle_plan_change()
- **AND** subscription state reflects detected timing

## REMOVED Requirements
None.
