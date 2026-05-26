# Cart Abandonment Campaign V2 Test Plan

## Overview
This test plan covers the validation of the cart abandonment campaign improvements, ensuring the "Gilded Pen" unified style is properly implemented across all 4 brand voices.

## Test Environment
- **Database:** PostgreSQL (local or Supabase)
- **Backend:** Python FastAPI
- **Test Store ID:** (To be configured)
- **Test Customer:** (To be configured)

## Test Categories

### 1. Database Migration Tests

#### Test 1.1: AI Prompt Templates Migration
**Objective:** Verify AI prompt templates are correctly updated for all 4 brand voices

**Steps:**
1. Run the AI prompt migration: `python migrations/update_cart_abandonment_ai_prompts_v2.py`
2. Query the database:
   ```sql
   SELECT brand_voice, system_prompt, user_template 
   FROM ai_prompt_templates 
   WHERE campaign_type = 'cart_abandonment'
   ORDER BY brand_voice;
   ```

**Expected Results:**
- 4 templates exist (professional, friendly, minimal, playful)
- System prompt contains: "Do NOT include greetings or closings"
- System prompt contains: "No markdown. No subject lines"
- User templates reference `{products_in_cart}` variable
- Each voice has distinct goal-oriented messaging

**Pass Criteria:**
- ✅ All 4 brand voices have updated templates
- ✅ System prompt enforces strict formatting rules
- ✅ User templates are goal-oriented

---

#### Test 1.2: Content Templates Migration
**Objective:** Verify content templates have the new HTML structure

**Steps:**
1. Run the content template migration: `python migrations/update_cart_abandonment_content_templates_v2.py`
2. Query the database:
   ```sql
   SELECT brand_voice, subject_tpl, 
          body_tpl LIKE '%Hi {first_name}%' as has_personalized_greeting,
          body_tpl LIKE '%dashed%' as has_dashed_border,
          body_tpl LIKE '%border-radius: 50px%' as has_pill_button,
          body_tpl LIKE '%{product_images_section}%' as has_product_section
   FROM content_templates 
   WHERE campaign_type = 'cart_abandonment'
   ORDER BY brand_voice;
   ```

**Expected Results:**
- 4 templates exist (professional, friendly, minimal, playful)
- Subject lines contain `{first_name}` personalization
- Body contains "Hi {first_name}," greeting
- Body contains light-grey dashed-border card style
- Body contains pill-shaped CTA button (border-radius: 50px)
- Body contains `{product_images_section}` placeholder
- Body contains `{cart_value}` placeholder

**Pass Criteria:**
- ✅ All 4 brand voices have updated templates
- ✅ Personalized greeting present
- ✅ Visual card design matches post-purchase style
- ✅ Pill-shaped CTA button present

---

### 2. Variable Builder Tests

#### Test 2.1: Product Images Section Generation
**Objective:** Verify `product_images_section` HTML is generated correctly

**Steps:**
1. Create test context with sample line items:
   ```python
   line_items = [
       {
           "title": "Yoga Mat",
           "price": "29.99",
           "image": "https://example.com/yoga-mat.jpg",
           "variant_title": "Purple / Large"
       },
       {
           "title": "Water Bottle",
           "price": "15.00",
           "image": "https://example.com/bottle.jpg"
       }
   ]
   ```
2. Call `ProductImageProcessor.generate_product_images_section_html(line_items)`

**Expected Results:**
- Output contains table-based HTML structure
- Each item has 64x64px thumbnail with white background and 8px border-radius
- Product names are displayed with 14px font weight 600
- Variant info (if available) shown with 12px gray text
- Prices aligned right with nowrap
- 15px margin-bottom between items

**Pass Criteria:**
- ✅ Table-based layout for Outlook compatibility
- ✅ White thumbnail boxes inside light-grey card
- ✅ Proper spacing and alignment
- ✅ Variant info displayed when available

---

#### Test 2.2: Products in Cart List Generation
**Objective:** Verify `products_in_cart` variable is generated correctly

**Steps:**
1. Test with 1 item: `[{"title": "Yoga Mat"}]`
2. Test with 2 items: `[{"title": "Yoga Mat"}, {"title": "Water Bottle"}]`
3. Test with 3+ items: `[{"title": "A"}, {"title": "B"}, {"title": "C"}]`
4. Call `ProductImageProcessor.generate_products_in_cart_list(line_items)`

**Expected Results:**
- 1 item: "Yoga Mat"
- 2 items: "Yoga Mat and Water Bottle"
- 3+ items: "A, B, and C" (Oxford comma)

**Pass Criteria:**
- ✅ Correct grammar for single item
- ✅ "and" separator for two items
- ✅ Oxford comma for 3+ items

---

#### Test 2.3: Cart Variables Builder
**Objective:** Verify `build_cart_variables` includes all V2 variables

**Steps:**
1. Create test context with cart data
2. Call `ProductImageProcessor.build_cart_variables(context, store, service)`

**Expected Results:**
- Returns dictionary with:
  - `product_images_section` (new V2)
  - `products_in_cart` (new V2)
  - `cart_value` (existing)
  - `product_images` (existing)
  - `cart_items` (existing)
  - `cart_count` (existing)

**Pass Criteria:**
- ✅ All V2 variables present
- ✅ Backward compatibility maintained

---

### 3. Email Generation Tests

#### Test 3.1: Professional Voice Email
**Objective:** Verify professional voice email generation

**Steps:**
1. Trigger cart abandonment campaign with brand_voice="professional"
2. Generate email content

**Expected Results:**
- Subject: "Complete Your Order - {first_name}"
- Greeting: "Hi {first_name},"
- AI body: Sophisticated tone, acknowledges products, offers quality assistance
- Cart card: Light-grey dashed-border with product images
- CTA: Black pill-shaped "Resume Checkout" button

**Pass Criteria:**
- ✅ Subject line personalized
- ✅ Professional tone maintained
- ✅ Visual design matches spec

---

#### Test 3.2: Friendly Voice Email
**Objective:** Verify friendly voice email generation

**Steps:**
1. Trigger cart abandonment campaign with brand_voice="friendly"
2. Generate email content

**Expected Results:**
- Subject: "You left something behind, {first_name}!"
- Greeting: "Hi {first_name},"
- AI body: Warm, conversational, mentions saved items
- Cart card: Light-grey dashed-border with product images
- CTA: Black pill-shaped "Resume Checkout" button

**Pass Criteria:**
- ✅ Subject line personalized and friendly
- ✅ Warm tone maintained
- ✅ Visual design matches spec

---

#### Test 3.3: Minimal Voice Email
**Objective:** Verify minimal voice email generation

**Steps:**
1. Trigger cart abandonment campaign with brand_voice="minimal"
2. Generate email content

**Expected Results:**
- Subject: "Your cart is waiting"
- Greeting: "Hi {first_name},"
- AI body: Direct, clear, no fluff
- Cart card: Light-grey dashed-border with product images
- CTA: Black pill-shaped "Resume Checkout" button

**Pass Criteria:**
- ✅ Subject line minimal
- ✅ Direct tone maintained
- ✅ Visual design matches spec

---

#### Test 3.4: Playful Voice Email
**Objective:** Verify playful voice email generation

**Steps:**
1. Trigger cart abandonment campaign with brand_voice="playful"
2. Generate email content

**Expected Results:**
- Subject: "{first_name}, your cart misses you!"
- Greeting: "Hi {first_name},"
- AI body: Light hook, excitement about receiving products
- Cart card: Light-grey dashed-border with product images
- CTA: Black pill-shaped "Resume Checkout" button

**Pass Criteria:**
- ✅ Subject line playful and personalized
- ✅ Fun tone maintained
- ✅ Visual design matches spec

---

### 4. Visual Design Tests

#### Test 4.1: Email Client Compatibility
**Objective:** Verify table-based layout renders correctly

**Test Clients:**
- Gmail (Web)
- Outlook (Desktop)
- Apple Mail (iOS/macOS)
- Mobile Gmail (iOS/Android)

**Expected Results:**
- Product images align with titles and prices
- No broken layouts on narrow screens
- CTA button clearly visible and clickable
- Text readable without zooming

**Pass Criteria:**
- ✅ Consistent rendering across clients
- ✅ Mobile-responsive design
- ✅ No alignment issues

---

#### Test 4.2: Visual Hierarchy
**Objective:** Verify "Gilded Pen" style consistency

**Checklist:**
- [ ] Store name in header with uppercase + letter-spacing
- [ ] "Did you forget something?" as H1
- [ ] Personalized greeting below H1
- [ ] AI-generated body text
- [ ] Cart Summary card with dashed border
- [ ] Product items in white boxes with 8px radius
- [ ] Total aligned right with border-top separator
- [ ] Black pill-shaped CTA button centered
- [ ] Footer with support text

**Pass Criteria:**
- ✅ All visual elements present
- ✅ Consistent with post-purchase style

---

### 5. Integration Tests

#### Test 5.1: End-to-End Cart Abandonment Flow
**Objective:** Verify complete campaign flow

**Steps:**
1. Customer adds items to cart
2. Customer abandons cart
3. System schedules cart abandonment campaign
4. Campaign executes after delay
5. Email is generated with correct template
6. Email is sent to customer

**Expected Results:**
- Campaign scheduled correctly
- Email generated with correct brand voice
- All variables populated correctly
- Email sent successfully

**Pass Criteria:**
- ✅ Complete flow executes without errors
- ✅ Correct template used
- ✅ Personalization works

---

#### Test 5.2: Variable Population
**Objective:** Verify all template variables are populated

**Variables to Check:**
- `{first_name}` - Customer's first name
- `{store_name}` - Store name
- `{ai_generated_body}` - AI-generated content
- `{product_images_section}` - Product images HTML
- `{cart_value}` - Cart total
- `{checkout_url}` - Recovery URL

**Pass Criteria:**
- ✅ All variables populated with correct values
- ✅ No empty or malformed variables

---

## Test Execution Checklist

### Pre-Test Setup
- [ ] Database migrations applied
- [ ] Test store configured
- [ ] Test customer created
- [ ] Sample products available

### Test Execution
- [ ] Run Test 1.1: AI Prompt Templates Migration
- [ ] Run Test 1.2: Content Templates Migration
- [ ] Run Test 2.1: Product Images Section Generation
- [ ] Run Test 2.2: Products in Cart List Generation
- [ ] Run Test 2.3: Cart Variables Builder
- [ ] Run Test 3.1: Professional Voice Email
- [ ] Run Test 3.2: Friendly Voice Email
- [ ] Run Test 3.3: Minimal Voice Email
- [ ] Run Test 3.4: Playful Voice Email
- [ ] Run Test 4.1: Email Client Compatibility
- [ ] Run Test 4.2: Visual Hierarchy
- [ ] Run Test 5.1: End-to-End Flow
- [ ] Run Test 5.2: Variable Population

### Post-Test Verification
- [ ] All tests passed
- [ ] No regressions in existing functionality
- [ ] Documentation updated (if needed)

## Success Criteria Summary

1. ✅ **AI Prompts:** Goal-oriented, strict formatting rules, 4 brand voices
2. ✅ **Content Templates:** Personalized greetings, "Gilded Pen" visual style
3. ✅ **Variable Builders:** `product_images_section` and `products_in_cart` working
4. ✅ **Email Generation:** All 4 voices generate correct emails
5. ✅ **Visual Design:** Table-based layout, Outlook-compatible
6. ✅ **Integration:** End-to-end flow works correctly

## Notes

- Test with real email clients before production deployment
- Verify image loading works with actual product images
- Test with various cart sizes (1 item, 2 items, 5+ items)
- Ensure unsubscribe links work correctly
