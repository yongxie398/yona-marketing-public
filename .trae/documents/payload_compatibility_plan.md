# Payload Structure Compatibility Plan

## Overview
This plan addresses the structural differences between Shopify webhook events and storefront (JavaScript pixel) events to ensure robust field extraction across all event sources.

## Problem Statement
Shopify events come from two primary sources with different payload structures:
1. **Webhook Events** - Server-side, rich data, consistent structure
2. **Storefront Events** - Client-side (JavaScript pixel), limited data, different field names

## Current Issues Identified

### Issue 1: Cart Value Extraction ✅ FIXED
- **Webhook:** `payload.line_items[].price * quantity`
- **Storefront:** `payload.total_price`
- **Solution:** Multi-path extraction implemented in `ai_decision_engine.py`

### Issue 2: Line Items Structure
- **Webhook:** `payload.line_items[]` with full product details
- **Storefront:** May have `payload.items[]` or different nesting

### Issue 3: Checkout URL
- **Webhook:** `payload.abandoned_checkout_url` or `payload.checkout_url`
- **Storefront:** May have different field names or require construction

### Issue 4: Cart Token
- **Webhook:** `payload.token`
- **Storefront:** May have `payload.cart_token` or nested in `payload.cart.token`

### Issue 5: Customer Data
- **Webhook:** `payload.customer` or `payload.email`
- **Storefront:** Limited customer data, may only have `payload.customer_id`

### Issue 6: Product Images
- **Webhook:** `line_items[].image` or `line_items[].featured_image`
- **Storefront:** May have `line_items[].image_url` or no image data

## Comprehensive Solution

### Phase 1: Create Payload Adapter Service

**File:** `backend/app/services/payload_adapter.py`

Create a centralized service that normalizes all payload structures:

```python
class PayloadAdapter:
    """
    Normalizes Shopify event payloads from different sources (webhook, storefront)
    into a consistent structure for processing.
    """
    
    @staticmethod
    def normalize_cart_payload(payload: dict) -> dict:
        """
        Normalize cart/checkout event payload.
        
        Returns standardized structure:
        {
            "line_items": [...],
            "total_price": float,
            "cart_token": str,
            "checkout_url": str,
            "currency": str,
            "item_count": int
        }
        """
        pass
    
    @staticmethod
    def normalize_customer_payload(payload: dict) -> dict:
        """
        Normalize customer data from payload.
        
        Returns standardized structure:
        {
            "id": str,
            "email": str,
            "first_name": str,
            "last_name": str,
            "accepts_marketing": bool
        }
        """
        pass
    
    @staticmethod
    def normalize_product_data(item: dict) -> dict:
        """
        Normalize product/line item data.
        
        Returns standardized structure:
        {
            "title": str,
            "price": float,
            "quantity": int,
            "image_url": str,
            "variant_title": str,
            "product_id": str,
            "variant_id": str
        }
        """
        pass
```

### Phase 2: Field Extraction Mapping

Create a mapping of all possible field paths for each data point:

| Data Point | Webhook Path(s) | Storefront Path(s) | Fallback |
|------------|-----------------|-------------------|----------|
| Cart Value | `line_items[].price` | `total_price` | `cart.total_price` |
| Line Items | `line_items[]` | `items[]` | `cart.items[]` |
| Cart Token | `token` | `cart_token` | `cart.token` |
| Checkout URL | `abandoned_checkout_url` | `checkout_url` | Construct from token |
| Customer Email | `customer.email` | `email` | `customer_email` |
| Customer First Name | `customer.first_name` | `first_name` | `customer_first_name` |
| Product Image | `line_items[].image` | `line_items[].image_url` | Fetch from API |
| Product Price | `line_items[].price` | `line_items[].final_price` | `line_items[].original_price` |

### Phase 3: Update Existing Services

#### 3.1 Update `ai_decision_engine.py`
- Use `PayloadAdapter.normalize_cart_payload()` before rule evaluation
- Ensure all cart/checkout rules use normalized data

#### 3.2 Update `variable_builders.py`
- Use `PayloadAdapter` for extracting checkout URL and cart token
- Ensure cart variables are built from normalized payload

#### 3.3 Update `image_processor.py`
- Use `PayloadAdapter.normalize_product_data()` for each line item
- Handle missing image URLs by fetching from Shopify API

#### 3.4 Update `url_processor.py`
- Add more fallback paths for checkout URL extraction
- Support storefront event URL formats

### Phase 4: Create Payload Inspector Tool

**File:** `backend/tests/payload_inspector.py`

Tool to analyze and compare payload structures:

```python
class PayloadInspector:
    """
    Inspects and reports on payload structure differences.
    """
    
    @staticmethod
    def analyze_payload(payload: dict, source: str) -> dict:
        """
        Analyze a payload and report:
        - Available fields
        - Missing expected fields
        - Structure differences from standard
        """
        pass
    
    @staticmethod
    def compare_payloads(webhook_payload: dict, storefront_payload: dict) -> dict:
        """
        Compare webhook and storefront payloads to identify differences.
        """
        pass
```

### Phase 5: Testing Strategy

#### 5.1 Unit Tests
Test each adapter method with sample payloads from both sources.

#### 5.2 Integration Tests
Test end-to-end flow with real webhook and storefront events.

#### 5.3 Payload Samples
Collect and document real payload samples from:
- Cart updated (webhook)
- Cart updated (storefront)
- Checkout started (webhook)
- Checkout started (storefront)
- Order created (webhook)

## Implementation Steps

### Step 1: Create Payload Adapter Service
- Create `payload_adapter.py` with normalization methods
- Implement field extraction with multiple fallback paths
- Add comprehensive logging for debugging

### Step 2: Collect Real Payload Samples
- Add debug logging to capture real payloads
- Run system with both webhook and storefront events
- Document structure differences

### Step 3: Update Services to Use Adapter
- Refactor `ai_decision_engine.py`
- Refactor `variable_builders.py`
- Refactor `image_processor.py`
- Refactor `url_processor.py`

### Step 4: Create Inspector Tool
- Build `payload_inspector.py` for analysis
- Add CLI commands for payload inspection
- Create comparison reports

### Step 5: Comprehensive Testing
- Write unit tests for all adapter methods
- Test with collected real payloads
- Verify backward compatibility

## Success Criteria

1. ✅ All cart values correctly extracted regardless of event source
2. ✅ All checkout URLs correctly resolved
3. ✅ All customer data properly normalized
4. ✅ All product images displayed correctly
5. ✅ No regressions in existing functionality
6. ✅ Clear logging for debugging payload issues

## Files to Modify

1. **Create:**
   - `backend/app/services/payload_adapter.py`
   - `backend/tests/payload_inspector.py`
   - `backend/tests/test_payload_adapter.py`

2. **Update:**
   - `backend/app/services/ai_decision_engine.py`
   - `backend/app/services/message_builders/variable_builders.py`
   - `backend/app/services/message_builders/image_processor.py`
   - `backend/app/services/message_builders/url_processor.py`

## Notes

- Maintain backward compatibility with existing webhook events
- Add feature flags if needed for gradual rollout
- Document all payload structure differences
- Monitor logs for unexpected payload formats
