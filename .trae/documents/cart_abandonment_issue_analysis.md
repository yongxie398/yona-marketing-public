# Cart Abandonment Issue Analysis

## Problem Statement

The cart abandonment campaign is failing because the cart value is being calculated as $0.0, which is below the $10 minimum threshold.

## Root Cause Analysis

### Event Flow

1. **Storefront Event (add_to_cart)** - Sent from JavaScript pixel
   - Payload contains: `product_id`, `variant_id`, `quantity`, `currency`
   - **Missing: `price` or `total_price`**

2. **Mapped Event (cart_updated)** - Backend mapping
   - Line items contain: `product_id`, `variant_id`, `quantity`
   - **Missing: `price` for each line item**

### Log Evidence

```
[DEBUG] Rule 2 - Cart value extracted: $0.0
[DEBUG] Rule 2 FAILED: Cart value $0.0 below minimum threshold of $10
```

### Payload Analysis

**Storefront Event Payload:**
```json
{
  "product_id": "51350272311584",
  "variant_id": "51350272311584",
  "quantity": 1,
  "currency": "USD"
}
```

**Mapped Event:**
```json
{
  "verb": "add_to_cart",
  "customer": {"id": "...", "email": "..."},
  "line_items": [{
    "product_id": "51350272311584",
    "variant_id": "51350272311584",
    "quantity": 1
  }],
  "timestamp": "..."
}
```

**Missing Fields:**
- `line_items[].price` - Not present in storefront event
- `total_price` - Not present in storefront event
- `cart.total_price` - Not present in storefront event

## Why This Happens

Storefront events (from JavaScript pixel) are limited by design:
- They only capture what the pixel can access on the page
- Product prices may not be readily available in the DOM
- The pixel sends minimal data to avoid performance impact

## Solutions

### Solution 1: Fetch Price from Shopify API (Recommended)

When cart value is $0 but we have line items with product/variant IDs, fetch the prices from Shopify API.

**Implementation:**
1. In `PayloadNormalizer.get_cart_value()`, if value is 0 but line_items exist with product_id/variant_id
2. Call Shopify GraphQL API to get product prices
3. Calculate cart value from fetched prices

**Pros:**
- Accurate pricing
- Works with current storefront events

**Cons:**
- Additional API call
- Slight latency

### Solution 2: Include Price in Storefront Event

Modify the JavaScript pixel to include price in the add_to_cart event.

**Implementation:**
1. Update storefront tracking code
2. Extract price from product data on the page
3. Include in event payload

**Pros:**
- No additional API calls
- Immediate fix

**Cons:**
- Requires pixel update
- May not have access to price in all themes

### Solution 3: Use Product Price from Database

Store product prices in local database and look up when processing events.

**Implementation:**
1. Sync product catalog to local DB
2. Look up prices by product_id/variant_id
3. Calculate cart value

**Pros:**
- Fast lookup
- No external API calls

**Cons:**
- Requires product sync
- Prices may be stale

### Solution 4: Skip Cart Value Check for Storefront Events

For storefront events, skip the cart value threshold check and rely on other criteria.

**Implementation:**
1. Detect event source (storefront vs webhook)
2. Skip cart value check for storefront events
3. Use other rules (time-based, etc.)

**Pros:**
- Simple fix
- No additional data needed

**Cons:**
- May send emails for low-value carts
- Less control over campaign

## Recommended Solution: #2 + #1 Hybrid

**Primary:** Include price in storefront event (Solution #2)
- Modify JavaScript pixel to include price in add_to_cart event
- Extract price from product data on the page
- Include `price` and `total_price` in event payload

**Fallback:** Fetch prices from Shopify API (Solution #1)
- When cart value is 0 but line_items exist with product_id/variant_id
- Call Shopify GraphQL API to get product prices
- Calculate cart value from fetched prices

## Implementation Plan

### Phase 1: Update Storefront JavaScript Pixel (Primary)

**File:** Storefront tracking code (JavaScript)

**Changes:**
1. Extract price from product data when add_to_cart event fires
2. Include `price` in line_items payload
3. Include `total_price` at root level of payload

**Example Updated Payload:**
```json
{
  "product_id": "51350272311584",
  "variant_id": "51350272311584",
  "quantity": 1,
  "price": "29.99",
  "total_price": "29.99",
  "currency": "USD"
}
```

### Phase 2: Update PayloadNormalizer.get_cart_value() (Fallback)

**File:** `backend/app/services/payload_normalizer.py`

**Changes:**
1. First try to get price from storefront event (line_items[].price or total_price)
2. If cart value is still 0 and line_items exist with product_id/variant_id:
   - Call Shopify GraphQL API to get product prices
   - Calculate cart value from fetched prices
3. Cache prices to reduce API calls

### Phase 3: Update Event Mapping

**File:** Event mapping logic (where storefront events are mapped to internal format)

**Changes:**
1. Pass through `price` field from storefront event to mapped event
2. Ensure line_items in mapped event include price information

### Phase 4: Update AI Decision Engine

**File:** `backend/app/services/ai_decision_engine.py`

**Changes:**
1. Add logging to track when prices are fetched from API vs event
2. Add fallback: if cart value is 0 after all attempts, log warning but don't block (configurable)

## Files to Modify

1. **Storefront JavaScript Pixel** (Primary)
   - Add price extraction to add_to_cart event
   - Include price and total_price in payload

2. `backend/app/services/payload_normalizer.py` (Fallback)
   - Update `get_cart_value()` to try event price first, then API
   - Add price caching

3. `backend/app/services/shopify_graphql_service.py` (Fallback)
   - Add method to fetch product prices by variant ID

4. Event mapping logic
   - Pass through price fields from storefront to internal format

## Success Criteria

1. ✅ Storefront events include price information
2. ✅ Cart value calculated from event price (no API call needed in most cases)
3. ✅ API fallback works when event price is missing
4. ✅ Cart abandonment campaigns trigger for storefront events
5. ✅ No regression for webhook events
6. ✅ Minimal latency (API only used when necessary)
