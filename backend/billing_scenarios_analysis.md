# Billing Scenarios Analysis - Shopify Confirmation Flow

## Summary of All Billing Scenarios

| Scenario | API Endpoint | Service Method | DB Updated Before Callback? | Risk of Inconsistent State |
|----------|--------------|----------------|----------------------------|---------------------------|
| **Subscribe** | POST /subscribe | BillingService.create_subscription | ✅ YES - status="pending" | Low - pending is safe |
| **Upgrade** | POST /upgrade | BillingService.update_subscription_plan | ❌ NO - uses confirmation | Low - proper flow |
| **Downgrade** | POST /downgrade | BillingService.update_subscription_plan | ❌ NO - uses confirmation | Low - proper flow |
| **Resume** | POST /resume | CancellationService.resume_subscription | ❌ **YES - status="active"** | **HIGH - BUG!** |
| **Switch to Starter** | - | CancellationService.switch_to_starter_plan | ✅ **YES - plan updated** | **MEDIUM - partial bug** |
| **Cancel Pending** | - | BillingService.cancel_pending_change | ❌ NO - uses confirmation | Low - proper flow |

---

## Detailed Analysis

### 1. SUBSCRIBE (New Subscription) ✅ CORRECT

**Flow:**
```
1. create_subscription() creates subscription with status="pending"
2. Creates Shopify AppSubscription
3. Returns confirmation_url
4. User approves in Shopify
5. Callback: activate_app_subscription() updates status to "active"
```

**Database State:**
- Initial: status="pending" ✓ (safe intermediate state)
- After callback: status="active" ✓

**Risk:** LOW - Uses proper "pending" state

---

### 2. UPGRADE (Growth Plan) ✅ CORRECT

**Flow:**
```
1. update_subscription_plan() does NOT update DB immediately
2. Creates Shopify AppSubscription with return_url (action=upgrade)
3. Returns confirmation_url
4. User approves in Shopify
5. Callback: Only schedules the change (sets scheduled_plan_id)
```

**Database State:**
- Initial: No change ✓
- After callback: scheduled_plan_id set, pending flags updated ✓

**Risk:** LOW - No premature DB updates

---

### 3. DOWNGRADE (Starter Plan) ✅ CORRECT

**Flow:**
```
1. update_subscription_plan() does NOT update DB immediately
2. Creates Shopify AppSubscription with return_url (action=downgrade)
3. Returns confirmation_url
4. User approves in Shopify
5. Callback: Sets scheduled fields for end-of-period change
```

**Database State:**
- Initial: No change ✓
- After callback: scheduled_plan_id set, pending_downgrade=true ✓

**Risk:** LOW - No premature DB updates

---

### 4. RESUME (From Pause) ❌ BUG

**Flow:**
```
1. resume_subscription() IMMEDIATELY updates DB:
   - status="active" ← WRONG! Should wait for callback
   - pause_start=None
   - pause_end=None
   - store.paused=False ← AI Agent resumed too early!
   
2. Then tries to create Shopify AppSubscription
3. If Shopify fails: DB is "active" but NO Shopify billing! ❌
```

**Database State:**
- Initial: status="paused" ✓
- After resume_subscription(): status="active" ← WRONG!
- shopify_subscription_id: null ← INCONSISTENT!

**Risk:** HIGH - Database updated BEFORE Shopify approval

**Fix Required:**
- Remove premature DB updates from resume_subscription()
- Add resume logic to callback (action="resume")
- Update DB in callback AFTER merchant approval

---

### 5. SWITCH TO STARTER ⚠️ PARTIAL BUG

**Flow:**
```
1. switch_to_starter_plan() IMMEDIATELY updates DB:
   - plan_id = starter_plan.id ← Updated before Shopify approval!
   
2. Then tries to update Shopify AppSubscription
3. If Shopify fails: DB has Starter plan but Shopify has old plan! ❌
```

**Database State:**
- Initial: plan_id = growth/starter
- After switch_to_starter_plan(): plan_id = starter ← Updated too early!
- shopify_subscription_id: old value

**Risk:** MEDIUM - Plan changed before Shopify approval

**Fix Required:**
- Defer plan_id update until callback
- Or rollback on Shopify failure

---

### 6. CANCEL PENDING CHANGE ✅ CORRECT

**Flow:**
```
1. cancel_pending_change() does NOT update DB immediately
2. Creates Shopify AppSubscription with return_url (action=cancel_pending)
3. Returns confirmation_url
4. User approves in Shopify
5. Callback: Clears scheduled fields
```

**Database State:**
- Initial: No change ✓
- After callback: scheduled fields cleared ✓

**Risk:** LOW - No premature DB updates

---

## Conclusion

### Scenarios with Issues:

1. **RESUME** - ❌ CRITICAL BUG
   - Database updated to "active" before Shopify approval
   - AI Agent resumed before billing confirmed
   - No callback handler for resume action

2. **SWITCH TO STARTER** - ⚠️ PARTIAL BUG
   - Plan updated before Shopify approval
   - Inconsistent if Shopify update fails

### Scenarios Working Correctly:

- SUBSCRIBE ✅
- UPGRADE ✅
- DOWNGRADE ✅
- CANCEL PENDING ✅

---

## Recommended Fixes

### Priority 1: Fix RESUME
1. Remove premature DB updates from `resume_subscription()`
2. Add resume handler to `shopify_billing_callback()`
3. Update DB in callback after merchant approval

### Priority 2: Fix SWITCH TO STARTER
1. Defer plan_id update until callback
2. Or add rollback logic on Shopify failure

### Priority 3: Add Consistency Checks
1. Add validation to ensure subscription status matches Shopify billing state
2. Add background job to detect and fix inconsistencies
