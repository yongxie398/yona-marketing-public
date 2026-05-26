# Plan: Integration Test for `_fetch_customer_from_shopify_api` (No Mock, Local DB)

## Goal

Write an integration test that verifies the `aiohttp` import fix in `_fetch_customer_from_shopify_api` works correctly, using the local database with no mocking.

## Context

The production bug was: `name 'aiohttp' is not defined` in `_fetch_customer_from_shopify_api` (event_processor.py:1285). We fixed it by adding `import aiohttp` as a local import. Now we need a test to prevent regression.

## Test Design

### Why This Is Tricky

`_fetch_customer_from_shopify_api` has two internal dependencies that create their **own** database sessions (not the test session):
1. `DatabaseService.get_store()` — uses `DatabaseService.get_engine()` → `app.db.engine`
2. `ShopifyTokenService.get_valid_access_token()` — uses `Session(engine)` from `app.db`

This means standard transaction-rollback isolation won't work — those services won't see uncommitted test data. We need to **commit** test data to the database and clean up afterward.

### Test Strategy

Following the `conftest_local_db.py` pattern (commit + cleanup):

1. **Insert a test store** with committed data that includes:
   - `domain` / `myshopify_domain` — fake Shopify domain
   - `access_token` — fake token
   - `shopify_refresh_token` — set so `ShopifyTokenService.get_valid_access_token` returns the token directly (no refresh/migration attempt)
   - `shopify_access_token_expires_at` — future date (so token isn't expired)
   - `shopify_refresh_token_expires_at` — future date

2. **Call `_fetch_customer_from_shopify_api`** — the method will:
   - Successfully `import aiohttp` (the fix we're testing)
   - Get the store from DB via `DatabaseService.get_store()` ✅
   - Get a valid token via `ShopifyTokenService.get_valid_access_token()` ✅ (returns directly since token isn't expired)
   - Make an aiohttp GET to Shopify Admin API — will fail (fake domain/token)
   - Return `None` (graceful error handling)

3. **Assert** the method returns `None` and does NOT raise `NameError`

4. **Clean up** test data after the test

### Test Cases

| # | Test | Purpose |
|---|------|---------|
| 1 | `test_fetch_customer_no_aiohttp_nameerror` | Main test: call with valid store, verify no NameError, returns None (Shopify API rejects fake creds) |
| 2 | `test_fetch_customer_returns_none_for_missing_store` | Edge case: non-existent store_id returns None gracefully |
| 3 | `test_fetch_customer_returns_none_for_store_without_token` | Edge case: store with no access_token returns None |
| 4 | `test_aiohttp_import_available` | Direct verification that `aiohttp` is importable in the method context |

## Implementation Steps

### Step 1: Create test file

Create `tests/integration/test_fetch_customer_no_mock.py`

### Step 2: Write the test file

The test will:
- Use `LOCAL_DATABASE_URL = "postgresql://postgres:postgres@localhost:5432/intelligent_sales_marketing"`
- Include a safety check against production databases
- Use `pytest.fixture(autouse=True)` for setup/teardown that commits test data
- Use `@pytest.mark.asyncio` for async test methods
- Follow the existing `conftest_no_mock.py` patterns for data insertion (raw SQL via `text()`)
- Use the same `external_customer_id` as the production error (`10230848192800`)

### Step 3: Verify the test runs correctly

```bash
pytest tests/integration/test_fetch_customer_no_mock.py -v
```

## File to Create

1. `tests/integration/test_fetch_customer_no_mock.py` — New test file

## Key Design Decisions

1. **Why not use `conftest_no_mock.py` fixtures?** Because those use transaction rollback, and `DatabaseService`/`ShopifyTokenService` create their own sessions that won't see uncommitted data. We need committed data.

2. **Why set `shopify_refresh_token` + future expiry?** So `ShopifyTokenService.get_valid_access_token` takes the fast path (line 27-28: return `store.access_token` directly) instead of trying to refresh/migrate the token, which would make real HTTP calls to Shopify OAuth.

3. **Why not mock the Shopify API response?** The user explicitly said "don't mock". The aiohttp call will fail with a connection error or 401/403, which `_fetch_customer_from_shopify_api` handles gracefully (returns None). The key assertion is that it doesn't crash with `NameError`.
