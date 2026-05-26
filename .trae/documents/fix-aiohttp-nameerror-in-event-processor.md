# Plan: Fix `aiohttp` NameError in event\_processor.py

## Root Cause Analysis

**Production Error:**

```
2026-05-08 12:30:46,333 - app.services.event_processor - ERROR - Error fetching customer 10230848192800 from Shopify: name 'aiohttp' is not defined
```

**Bug Location:** [event\_processor.py:1285-1286](file:///e:/workspaces/ai_revenue_agent/yona-marketing/backend/app/services/event_processor.py#L1285-L1286)

The method `_fetch_customer_from_shopify_api` uses `aiohttp.ClientSession()` and `aiohttp.ClientTimeout()` on lines 1285-1286, but **`aiohttp`** **is never imported** — neither at the module level nor as a local import inside the method.

The method already uses local imports for other dependencies:

* Line 1262: `from app.services.database_service import DatabaseService`

* Line 1263: `from uuid import UUID`

* Line 1276: `from app.services.shopify_token_service import ShopifyTokenService`

But `import aiohttp` is missing.

**When this triggers:** Whenever a webhook event arrives with a customer payload missing essential fields (CASE 2 in `_upsert_customer`), the code falls back to fetching customer data from the Shopify REST API. This triggers the `NameError`.

**Impact:** Customer data cannot be fetched from Shopify via the REST fallback path. This means:

* Customer records may be created with incomplete data

* Downstream personalization (first\_name, email, etc.) may fail

* The error is silently caught and logged, but the customer upsert proceeds with whatever partial data was available

## Secondary Issue: Outdated API Version

The REST API call on line 1279 uses Shopify API version `2023-01`, which is very old. The GraphQL service in the same codebase uses `2026-01`. While this isn't causing the immediate error, it could lead to deprecation issues.

## Fix Steps

### Step 1: Add `import aiohttp` as a local import in `_fetch_customer_from_shopify_api`

Add `import aiohttp` on line 1262 (after the existing `try:` and alongside the other local imports), consistent with the existing code style in this method.

**Change:**

```python
# Before (line 1261-1263)
        try:
            from app.services.database_service import DatabaseService
            from uuid import UUID

# After
        try:
            import aiohttp
            from app.services.database_service import DatabaseService
            from uuid import UUID
```

### Step 2: Update the Shopify REST API version from `2023-01` to `2026-01`

**Change line 1279:**

```python
# Before
url = f"https://{shop_domain}/admin/api/2023-01/customers/{external_customer_id}.json"

# After
url = f"https://{shop_domain}/admin/api/2026-01/customers/{external_customer_id}.json"
```

### Step 3: Verify no other files have the same missing import issue

Confirm that `context_assembler.py` (which has a similar error message at line 269) does not have the same missing `aiohttp` import problem. (Already verified — it does not use `aiohttp` directly; its error is unrelated.)

## Files to Modify

1. [event\_processor.py](file:///e:/workspaces/ai_revenue_agent/yona-marketing/backend/app/services/event_processor.py) — Add `import aiohttp` + update API version

