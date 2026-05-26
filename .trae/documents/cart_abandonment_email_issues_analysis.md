# Cart Abandonment Email Issues Analysis

## Issues Observed

From the screenshot, two critical issues are visible in the cart abandonment email:

1. **Product Image Not Displaying** - Shows broken image icon with "Product" alt text
2. **Resume Checkout Button** - May not be clickable or linking correctly

## Issue 1: Product Image Not Showing

### Root Cause Analysis

The email shows:
- Broken image icon with alt text "Product"
- Product name showing as generic "Product" instead of actual product name
- Price showing correctly as $600.00

### Likely Causes:

1. **Missing Product Image URL in Payload**
   - The storefront event may not include `product_image` or `image` field
   - The `product_images_section` variable may not be properly populated

2. **Image URL Construction Issue**
   - The image URL may be relative instead of absolute
   - The URL may need Shopify CDN domain prepended

3. **Variable Name Mismatch**
   - Template expects `{product_image_url}` but variable is named differently
   - The `image_processor.py` may not be extracting image from storefront events

### Files to Check:

1. `image_processor.py` - `generate_product_images_section_html()` method
2. `variable_builders.py` - Cart abandonment variable building
3. Content template - Check `{product_images_section}` placeholder

## Issue 2: Resume Checkout Button

### Root Cause Analysis

The button shows "RESUME CHECKOUT" but may have issues:

1. **Checkout URL Not Constructed**
   - Storefront events may not include `cart_token` or `checkout_url`
   - The URL construction may fail without proper token

2. **URL Format Issue**
   - URL may be malformed or missing store domain
   - May need to construct from cart_token + store domain

### Files to Check:

1. `url_processor.py` - `extract_checkout_url_from_payload()`
2. `variable_builders.py` - Checkout URL variable building
3. Content template - Check `{checkout_url}` placeholder

## Proposed Solutions

### Solution 1: Fix Product Image

1. **Update storefront tracking** to include product image URL
2. **Update image_processor.py** to handle storefront event format
3. **Add fallback** to fetch product image from Shopify API if not in event

### Solution 2: Fix Checkout URL

1. **Update storefront tracking** to include cart_token
2. **Update URLProcessor** to construct checkout URL from token + domain
3. **Add validation** to ensure URL is properly formatted

## Implementation Plan

### Phase 1: Debug Current State
1. Add logging to see what variables are being populated
2. Check actual email HTML being generated
3. Verify storefront event payload includes image and token

### Phase 2: Fix Product Image
1. Update storefront tracking code to include product image
2. Update image_processor.py to extract image from storefront events
3. Add fallback image URL construction

### Phase 3: Fix Checkout URL
1. Update storefront tracking to include cart_token
2. Update URLProcessor to construct proper checkout URL
3. Add URL validation

### Phase 4: Test and Verify
1. Send test email and verify image displays
2. Click checkout button and verify it works
3. Test with different products and variants

## Success Criteria

1. ✅ Product image displays correctly in email
2. ✅ Product name shows actual product title (not generic "Product")
3. ✅ Resume Checkout button is clickable
4. ✅ Button links to correct checkout URL
5. ✅ Works for all product types and variants
