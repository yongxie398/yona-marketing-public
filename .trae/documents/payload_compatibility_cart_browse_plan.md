# Payload Compatibility Plan - Cart & Browse Abandonment

## Overview
This plan focuses specifically on the fields used in **Cart Abandonment** and **Browse Abandonment** campaigns to ensure compatibility between webhook and storefront event sources.

## Fields Used in Cart/Checkout Abandonment

### 1. Cart Value (for $10 minimum threshold) ✅ FIXED
| Source | Field Path | Status |
|--------|-----------|--------|
| Webhook | `payload.line_items[].price * quantity` | ✅ Working |
| Storefront | `payload.total_price` | ✅ Fixed |
| Fallback | `payload.cart.total_price` | ✅ Added |
| Fallback | `payload.current_total_price` | ✅ Added |

**Location:** `ai_decision_engine.py` line 466-483

### 2. Line Items (for product images, names, prices)
| Source | Field Path | Issue |
|--------|-----------|-------|
| Webhook | `payload.line_items[]` | ✅ Standard |
| Storefront | `payload.items[]` or `payload.cart.items[]` | ⚠️ May differ |

**Impact:** Product images won't display if line_items not found
**Location:** `image_processor.py` build_cart_variables()

### 3. Cart Token (for checkout URL construction)
| Source | Field Path | Issue |
|--------|-----------|-------|
| Webhook | `payload.token` | ✅ Standard |
| Storefront | `payload.cart_token` or `payload.cart.token` | ⚠️ May differ |

**Impact:** Checkout URL may not be constructed correctly
**Location:** `variable_builders.py` line 36, 82

### 4. Checkout URL
| Source | Field Path | Issue |
|--------|-----------|-------|
| Webhook | `payload.abandoned_checkout_url` | ✅ Standard |
| Webhook | `payload.checkout_url` | ✅ Fallback |
| Storefront | May not have direct URL | ⚠️ Need construction |

**Impact:** Customer can't return to checkout
**Location:** `url_processor.py` extract_checkout_url_from_payload()

### 5. Customer Data (for personalization)
| Field | Webhook Path | Storefront Path | Issue |
|-------|-------------|-----------------|-------|
| first_name | `payload.customer.first_name` | May not exist | ⚠️ Missing personalization |
| email | `payload.customer.email` | May not exist | ⚠️ Can't send email |
| customer_id | `payload.customer.id` | `payload.customer_id` | ⚠️ Different location |

**Impact:** Emails can't be personalized or sent
**Location:** `ai_decision_engine.py` line 77-88

## Fields Used in Browse Abandonment

### 1. Product Data
| Field | Webhook Path | Storefront Path | Issue |
|-------|-------------|-----------------|-------|
| product.title | `payload.product.title` | `payload.product_name` | ⚠️ Different field name |
| product.price | `payload.product.price` | `payload.product_price` | ⚠️ Different field name |
| product.handle | `payload.product.handle` | May not exist | ⚠️ Can't build URL |
| product.image | `payload.product.image` | `payload.product_image_url` | ⚠️ Different field name |

**Impact:** Browse abandonment emails won't have product info
**Location:** `variable_builders.py` BrowseAbandonmentVariableBuilder

## Comprehensive Solution

### Phase 1: Create PayloadNormalizer for Cart/Checkout

**File:** `backend/app/services/payload_normalizer.py`

```python
class PayloadNormalizer:
    """Normalizes cart/checkout/browse abandonment payload fields."""
    
    @staticmethod
    def get_line_items(payload: dict) -> list:
        """Extract line_items from various payload structures."""
        # Try webhook format
        if "line_items" in payload:
            return payload["line_items"]
        # Try storefront format
        if "items" in payload:
            return payload["items"]
        # Try nested cart format
        if "cart" in payload and isinstance(payload["cart"], dict):
            return payload["cart"].get("line_items", []) or payload["cart"].get("items", [])
        return []
    
    @staticmethod
    def get_cart_token(payload: dict) -> str:
        """Extract cart token from various payload structures."""
        # Try webhook format
        if "token" in payload:
            return payload["token"]
        # Try storefront format
        if "cart_token" in payload:
            return payload["cart_token"]
        # Try nested cart format
        if "cart" in payload and isinstance(payload["cart"], dict):
            return payload["cart"].get("token", "")
        return ""
    
    @staticmethod
    def get_checkout_url(payload: dict, store_domain: str = "", cart_token: str = "") -> str:
        """Extract or construct checkout URL."""
        # Try direct URL fields
        for field in ["abandoned_checkout_url", "checkout_url", "recovery_url"]:
            if field in payload and payload[field]:
                return payload[field]
        
        # Try nested checkout object
        checkout = payload.get("checkout", {})
        if checkout:
            for field in ["abandoned_checkout_url", "recovery_url", "checkout_url"]:
                if field in checkout and checkout[field]:
                    return checkout[field]
        
        # Construct from domain and token
        if store_domain and cart_token:
            return f"https://{store_domain}/checkouts/cn/{cart_token}"
        
        return ""
    
    @staticmethod
    def get_customer_data(payload: dict) -> dict:
        """Extract customer data from various payload structures."""
        customer = {}
        
        # Try nested customer object
        if "customer" in payload and isinstance(payload["customer"], dict):
            customer.update(payload["customer"])
        
        # Try flat fields (storefront format)
        for field in ["customer_id", "email", "first_name", "last_name"]:
            if field in payload and payload[field]:
                customer[field] = payload[field]
        
        # Handle customer_id vs id
        if "customer_id" in customer and "id" not in customer:
            customer["id"] = customer["customer_id"]
        
        return customer
    
    @staticmethod
    def get_product_data(payload: dict) -> dict:
        """Extract product data for browse abandonment."""
        product = {}
        
        # Try nested product object (webhook)
        if "product" in payload and isinstance(payload["product"], dict):
            product = payload["product"]
        
        # Try flat fields (storefront)
        field_mappings = {
            "product_name": "title",
            "product_price": "price",
            "product_handle": "handle",
            "product_id": "id",
            "product_image_url": "image",
            "product_image": "image",
            "featured_image": "image"
        }
        
        for source_field, target_field in field_mappings.items():
            if source_field in payload and payload[source_field]:
                if target_field not in product or not product[target_field]:
                    product[target_field] = payload[source_field]
        
        return product
```

### Phase 2: Update Services

#### 2.1 Update `ai_decision_engine.py`
Use `PayloadNormalizer.get_customer_data()` to enhance customer info from payload.

#### 2.2 Update `variable_builders.py`
- CartAbandonmentVariableBuilder: Use normalizer for token and checkout URL
- CheckoutAbandonmentVariableBuilder: Use normalizer for token and checkout URL
- BrowseAbandonmentVariableBuilder: Use normalizer for product data

#### 2.3 Update `image_processor.py`
Use `PayloadNormalizer.get_line_items()` in `build_cart_variables()`.

#### 2.4 Update `url_processor.py`
Use `PayloadNormalizer.get_checkout_url()` in `extract_checkout_url_from_payload()`.

### Phase 3: Add Debug Logging

Add comprehensive logging to capture real payload structures:

```python
logger.info(f"[PAYLOAD DEBUG] Source: {event_source}")
logger.info(f"[PAYLOAD DEBUG] Keys: {list(payload.keys())}")
logger.info(f"[PAYLOAD DEBUG] Line items found: {len(line_items)}")
logger.info(f"[PAYLOAD DEBUG] Cart token: {cart_token}")
logger.info(f"[PAYLOAD DEBUG] Checkout URL: {checkout_url}")
logger.info(f"[PAYLOAD DEBUG] Customer: {customer}")
```

### Phase 4: Testing

Create tests for each normalizer method with sample payloads from both sources.

## Implementation Priority

1. **HIGH:** Line items extraction (affects product display)
2. **HIGH:** Cart token extraction (affects checkout URL)
3. **HIGH:** Customer data extraction (affects email sending)
4. **MEDIUM:** Product data for browse abandonment
5. **LOW:** Additional fallback paths

## Files to Modify

1. **Create:** `backend/app/services/payload_normalizer.py`
2. **Update:** `backend/app/services/ai_decision_engine.py`
3. **Update:** `backend/app/services/message_builders/variable_builders.py`
4. **Update:** `backend/app/services/message_builders/image_processor.py`
5. **Update:** `backend/app/services/message_builders/url_processor.py`
6. **Create:** `backend/tests/test_payload_normalizer.py`

## Success Criteria

1. ✅ Cart abandonment works with storefront events
2. ✅ Checkout abandonment works with storefront events
3. ✅ Browse abandonment works with storefront events
4. ✅ Product images display correctly
5. ✅ Checkout URLs are valid
6. ✅ Customer personalization works
7. ✅ No regressions with webhook events
