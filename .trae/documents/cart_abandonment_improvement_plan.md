# Cart Abandonment Campaign Improvement Plan

## Overview
This plan outlines the improvements to the cart abandonment campaign to match the "Gilded Pen" unified style established for post-purchase campaigns. The goal is to inject more personalization and better structural hierarchy.

## Current State Analysis

### Current Cart Abandonment Templates
Located in: `backend/migrations/update_cart_templates_with_image_placeholder.py`

**Issues identified:**
1. **Generic Greeting**: Uses "Dear Valued Customer" instead of personalized "Hi {first_name}"
2. **Plain Text Layout**: No visual card structure like post-purchase templates
3. **Basic AI Prompting**: Simple "Generate content" without goal-oriented instructions
4. **Missing Visual Consistency**: No light-grey card or pill-shaped button matching post-purchase style

### Current AI Prompt Templates
Located in: Database table `ai_prompt_templates` (populated via migrations)

**Issues identified:**
1. System prompts don't strictly enforce "no greetings/closings" rule
2. User templates don't leverage specific brand voice characteristics
3. Missing goal-oriented instructions (focus on overcoming friction)

## Proposed Changes

### 1. Update AI Prompt Templates (ai_prompt_templates table)

Create new migration: `backend/migrations/update_cart_abandonment_ai_prompts_v2.py`

**Revised System Prompt (Common for all voices):**
```
You are an expert e-commerce copywriter. Write 2-3 sentences. Do NOT include greetings or closings. Focus ONLY on the body copy. Tone: {brand_voice}. No markdown. No subject lines.
```

**Revised User Templates by Voice:**

| Voice | User Template Logic |
|-------|---------------------|
| Professional | Acknowledge the {products_in_cart} in their cart. Offer assistance if they have questions about quality or specifications. Keep it sophisticated. |
| Friendly | Warmly remind them they left something behind. Tell them we've saved their {products_in_cart} so they don't have to search for them again. |
| Minimal | Direct and clear. Your cart is waiting. The {products_in_cart} are ready for checkout. |
| Playful | Use a light hook like 'Your cart misses you!' or 'Don't let these get away.' Focus on the excitement of receiving {products_in_cart}. |

### 2. Update Content Templates (content_templates table)

Create new migration: `backend/migrations/update_cart_abandonment_content_templates_v2.py`

**New HTML Template Structure:**
```html
<div style="max-width: 600px; margin: 0 auto; font-family: sans-serif; color: #1a1a1a;">
  <!-- Header -->
  <div style="text-align: center; padding: 20px 0;">
    <p style="text-transform: uppercase; letter-spacing: 2px; font-size: 12px; color: #888;">{store_name}</p>
  </div>

  <!-- Body -->
  <div style="padding: 0 20px;">
    <h2 style="font-size: 22px; margin-bottom: 10px;">Did you forget something?</h2>
    <p>Hi {first_name},</p>
    <p>{ai_generated_body}</p>
  </div>

  <!-- Cart Items Card -->
  <div style="background-color: #f8f9fa; border: 1px dashed #ced4da; border-radius: 12px; padding: 25px; margin: 20px;">
    <p style="font-size: 11px; font-weight: bold; color: #adb5bd; text-transform: uppercase; margin-bottom: 15px;">Your Cart Summary</p>
    {product_images_section}
    <div style="margin-top: 15px; border-top: 1px solid #dee2e6; padding-top: 10px; text-align: right;">
      <p style="font-size: 16px;">Total: <strong>{cart_value}</strong></p>
    </div>
  </div>

  <!-- CTA Button -->
  <div style="text-align: center; padding: 30px 0;">
    <a href="{checkout_url}" style="background-color: #000000; color: #ffffff; padding: 18px 45px; text-decoration: none; border-radius: 50px; font-weight: bold; font-size: 14px; text-transform: uppercase; display: inline-block;">
      Resume Checkout
    </a>
  </div>

  <!-- Footer -->
  <div style="text-align: center; font-size: 12px; color: #bbb; border-top: 1px solid #eee; padding-top: 20px;">
    <p>Questions? Just reply to this email.</p>
  </div>
</div>
```

**{product_images_section} Element Code:**

The `{product_images_section}` placeholder will be replaced with a loop of the following HTML structure for each item in the cart:

```html
<!-- Single Abandoned Item Row -->
<table width="100%" border="0" cellspacing="0" cellpadding="0" style="margin-bottom: 15px;">
  <tr>
    <!-- Product Thumbnail -->
    <td width="64" valign="top">
      <div style="border: 1px solid #e9ecef; border-radius: 8px; overflow: hidden; background-color: #ffffff;">
        <img src="{product_image_url}" width="64" height="64" style="display: block; object-fit: cover;" alt="{product_name}">
      </div>
    </td>
    
    <!-- Product Details -->
    <td style="padding-left: 15px;" valign="middle">
      <p style="margin: 0; font-size: 14px; font-weight: 600; color: #1a1a1a; line-height: 1.4;">
        {product_name}
      </p>
      <!-- Optional: Show variant info like Size/Color if available -->
      <p style="margin: 2px 0 0 0; font-size: 12px; color: #6c757d;">
        {product_variant_title}
      </p>
    </td>
    
    <!-- Product Price -->
    <td align="right" valign="middle" style="white-space: nowrap;">
      <p style="margin: 0; font-size: 14px; font-weight: 600; color: #1a1a1a;">
        {product_price}
      </p>
    </td>
  </tr>
</table>
```

**Why this product row design works:**
- **Unified Aesthetic**: Uses the same 8px border-radius and spacing as the `{order_items}` in post-purchase email, maintaining the "Gilded Pen" brand feel
- **White-on-Grey Pop**: White product thumbnail box inside the light-grey card (#f8f9fa) makes abandoned items the visual hero
- **No-Zoom Readability**: Text stays large enough on mobile, with the "Resume Checkout" button directly below for high conversion
- **Flexible Rendering**: Table structure stacks vertically whether customer has 1 item or 5 items
- **Outlook Compatible**: Table-based layout ensures perfect alignment even in image-heavy email clients

**Key Improvements:**
1. **Personalized Greeting**: Changed from "Dear Valued Customer" to "Hi {first_name}"
2. **Visual Card Concept**: Light-grey dashed-border box for cart items (matches post-purchase)
3. **Pill-Shaped CTA**: Black rounded button matching post-purchase style
4. **Cleaner Structure**: Better visual hierarchy with header, body, card, CTA, footer
5. **Table-Based Product Layout**: Ensures perfect alignment across all email clients including Outlook

**Subject Lines by Voice:**
| Voice | Subject Line |
|-------|--------------|
| Professional | Complete Your Order - {first_name} |
| Friendly | You left something behind, {first_name}! |
| Minimal | Your cart is waiting |
| Playful | {first_name}, your cart misses you! |

### 3. Update Variable Builders (if needed)

Check `backend/app/services/message_builders/variable_builders.py`:
- Ensure `cart_value` variable is being built correctly
- Ensure `products_in_cart` variable is available for AI prompts

### 4. Files to Modify

1. **Create New Migration Files:**
   - `backend/migrations/update_cart_abandonment_ai_prompts_v2.py`
   - `backend/migrations/update_cart_abandonment_content_templates_v2.py`

2. **Review/Update (if needed):**
   - `backend/app/services/message_builders/variable_builders.py` - Add `cart_value` and `products_in_cart` variables

## Implementation Steps

### Step 1: Create AI Prompt Migration
- Create migration file with updated system_prompt and user_template for all 4 brand voices
- Focus on goal-oriented AI prompting
- Enforce strict "no greetings/closings" rule

### Step 2: Create Content Template Migration
- Create migration file with new HTML template structure
- Update subject lines for personalization
- Implement visual card design matching post-purchase style

### Step 3: Update Variable Builders (if needed)
- Add `cart_value` variable for cart total display
- Add `products_in_cart` variable for AI prompt context

### Step 4: Test and Verify
- Run migrations in development
- Test email generation for all 4 brand voices
- Verify visual consistency with post-purchase emails

## Success Criteria

1. ✅ Cart abandonment emails use personalized greeting ("Hi {first_name}")
2. ✅ Visual design matches post-purchase "Gilded Pen" style
3. ✅ AI prompts are goal-oriented (focus on overcoming friction)
4. ✅ All 4 brand voices have consistent but differentiated messaging
5. ✅ Cart items display in light-grey dashed-border card
6. ✅ CTA button uses pill-shaped black style

## Reference Files

- Current cart templates: `backend/migrations/update_cart_templates_with_image_placeholder.py`
- Post-purchase V2 templates: `backend/migrations/add_post_purchase_v2_content_templates.py`
- Post-purchase V2 AI prompts: `backend/migrations/add_post_purchase_v2_ai_prompts.py`
- Checkout abandonment templates: `backend/migrations/add_checkout_abandonment_templates.py`
- Checkout abandonment AI prompts: `backend/migrations/add_checkout_abandonment_ai_prompts.py`
- Variable builders: `backend/app/services/message_builders/variable_builders.py`
- Base builder: `backend/app/services/message_builders/base.py`
