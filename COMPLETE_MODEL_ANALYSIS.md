# Complete Model Coverage Analysis

## Overview
Analysis of existing models vs actual PRD database schema to identify gaps and inconsistencies.

## Current Model Files Analysis

### ✅ **Existing Files That Match Schema**

| File | Tables Covered | Status | Notes |
|------|---------------|---------|-------|
| `multitenancy.py` | `tenants`, `stores` | ✅ Perfect | Correctly aligned |
| `customer.py` | `customers` | ✅ Perfect | Correctly aligned |
| `catalog.py` | `products`, `orders` | ✅ Partial | Missing some fields |
| `variant.py` | `variants` | ✅ Perfect | Correctly aligned |
| `checkout.py` | `checkouts` | ✅ Perfect | Correctly aligned |
| `event.py` | `events` | ✅ Perfect | Correctly aligned |
| `ai_engine.py` | `ai_contexts`, `ai_decisions`, `fatigue_state` | ✅ Perfect | Correctly aligned |
| `communication.py` | `messages`, `content_templates` | ⚠️ Mixed | Some overlap with legacy models |
| `analytics.py` | `revenue_attributions` | ✅ Perfect | Correctly aligned |
| `ai_generation.py` | `ai_generations` | ✅ Updated | Recently corrected |
| `email_delivery.py` | `email_delivery_logs` | ✅ Updated | Recently corrected |
| `store_metrics.py` | `store_metrics_daily` | ✅ Updated | Recently corrected |
| `billing_event.py` | `billing_events` | ✅ Updated | Recently corrected |

### ⚠️ **Legacy/Conflicting Files**

| File | Issues | Action Required |
|------|---------|-----------------|
| `campaign.py` | ❌ **Major Conflict** | Contains legacy campaign/sequence models that don't exist in PRD schema |
| `lead.py` | ❌ **Major Conflict** | Contains `Contact` and `Lead` models for non-existent tables |
| `ai.py` | ❌ **Conflict** | Contains `PromptTemplate`, `Embedding` models for non-existent tables |
| `message.py` | ❌ **Conflict** | Uses `lead_id` instead of `customer_id`, references non-existent tables |
| `user.py` | ❌ **Conflict** | Contains `User` model for non-existent `users` table |

## Schema vs Reality Gap Analysis

### Actual PRD Schema Tables (18 total):
1. `tenants` ✅ - Covered in `multitenancy.py`
2. `stores` ✅ - Covered in `multitenancy.py`
3. `customers` ✅ - Covered in `customer.py`
4. `products` ✅ - Covered in `catalog.py`
5. `variants` ✅ - Covered in `variant.py`
6. `orders` ✅ - Covered in `catalog.py`
7. `checkouts` ✅ - Covered in `checkout.py`
8. `events` ✅ - Covered in `event.py`
9. `ai_contexts` ✅ - Covered in `ai_engine.py`
10. `ai_decisions` ✅ - Covered in `ai_engine.py`
11. `fatigue_state` ✅ - Covered in `ai_engine.py`
12. `content_templates` ✅ - Covered in `communication.py`
13. `ai_generations` ✅ - Covered in `ai_generation.py`
14. `messages` ⚠️ - **Conflict** in `communication.py` vs `message.py`
15. `email_delivery_logs` ✅ - Covered in `email_delivery.py`
16. `revenue_attributions` ✅ - Covered in `analytics.py`
17. `store_metrics_daily` ✅ - Covered in `store_metrics.py`
18. `billing_events` ✅ - Covered in `billing_event.py`

### Non-Existent Tables Referenced in Models:
- `campaigns` ❌ - Referenced in `campaign.py`
- `campaign_steps` ❌ - Referenced in `campaign.py`
- `sequence_enrollments` ❌ - Referenced in `campaign.py`
- `templates` ❌ - Referenced in `campaign.py`
- `contacts` ❌ - Referenced in `lead.py`
- `leads` ❌ - Referenced in `lead.py`
- `prompt_templates` ❌ - Referenced in `ai.py`
- `embeddings` ❌ - Referenced in `ai.py`
- `users` ❌ - Referenced in `user.py`

## Required Actions

### 🔥 **Urgent Cleanup Needed**

1. **Delete Conflicting Model Files:**
   - `campaign.py` - All models reference non-existent tables
   - `lead.py` - All models reference non-existent tables
   - `ai.py` - All models reference non-existent tables
   - `message.py` - Conflicts with `communication.py`
   - `user.py` - References non-existent `users` table

2. **Update `__init__.py`:**
   - Remove imports for deleted files
   - Clean up export list

3. **Verify Communication Module:**
   - Ensure `communication.py` has complete `Message` model
   - Remove duplicate definitions

### ✅ **Files to Keep (Aligned with Schema)**
- `multitenancy.py`
- `customer.py`
- `catalog.py`
- `variant.py`
- `checkout.py`
- `event.py`
- `ai_engine.py`
- `communication.py`
- `analytics.py`
- `ai_generation.py`
- `email_delivery.py`
- `store_metrics.py`
- `billing_event.py`
- `billing.py` (plan/quota management)

## Impact Assessment

### Critical Issues:
1. **Data Integrity Risk**: Legacy models will cause runtime errors
2. **Maintenance Burden**: Conflicting model definitions create confusion
3. **API Inconsistency**: Multiple models for same concepts
4. **Migration Complexity**: Need to redirect all references to correct models

### Immediate Benefits of Cleanup:
- Eliminate runtime errors from non-existent table references
- Reduce codebase complexity
- Improve developer experience
- Ensure strict schema alignment
- Enable proper type checking

## Recommended Cleanup Plan

### Phase 1: Remove Conflicting Files (High Priority)
1. Delete `campaign.py`, `lead.py`, `ai.py`, `message.py`, `user.py`
2. Update `__init__.py` imports
3. Verify no breaking references

### Phase 2: Consolidate Communication Models (Medium Priority)
1. Ensure `communication.py` has complete `Message` implementation
2. Remove any duplicate model definitions
3. Update database service to use consolidated models

### Phase 3: Final Verification (Low Priority)
1. Run comprehensive tests
2. Verify all API endpoints work
3. Update documentation

This cleanup will ensure 100% alignment between models and actual database schema.