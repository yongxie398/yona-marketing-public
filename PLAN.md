# Post-Purchase Campaign Improvement Plan

## Overview
This plan implements a multi-voice AI-powered post-purchase email campaign with visual alignment to the cart abandonment campaign, featuring:
- **4 Brand Voice Variations**: Minimal, Friendly, Professional, Playful
- **Unified Visual Design**: Dashed border container, pill-shaped CTA button
- **Revenue-Focused Layout**: White product cards inside grey order card for cross-sell

---

## Phase 1: Database Schema Updates

### 1.1 Update `ai_prompt_templates` Table
**File**: Migration script to add/update post_purchase templates

Add 4 new AI prompt templates for post_purchase campaign:

| brand_voice | Purpose |
|-------------|---------|
| `minimal` | Clear, direct language. No fluff. Under 40 words. |
| `friendly` | Warm, inviting language. Under 60 words. |
| `professional` | Formal, polished language. Under 60 words. |
| `playful` | Fun, energetic, lighthearted language. Under 60 words. |

Each template includes:
- `system_prompt`: Technical constraints (no markdown, no greetings/closings)
- `user_template`: Voice-specific instructions with variables

### 1.2 Update `content_templates` Table
**File**: Migration script to add HTML email templates

Create new modular HTML template with placeholders:
- `{store_name}` - Store branding
- `{customer_name}` - Personalization
- `{ai_generated_body}` - AI bridge content
- `{order_number}`, `{order_date}`, `{order_total}` - Order details
- `{order_items_html}` - Purchased items loop
- `{recommendations_section_html}` - Cross-sell products (2-column grid)
- `{store_url}`, `{contact_url}`, `{unsubscribe_url}` - Links

---

## Phase 2: Service Layer Updates

### 2.1 Update `PostPurchaseEmailService`
**File**: `backend/app/services/post_purchase_email_service.py`

**Changes**:
1. **New HTML Template Structure**:
   - Responsive width (max-width: 600px)
   - Dashed border order card (#f8f9fa background, #ced4da border)
   - Pill-shaped "Explore Accessories" button (border-radius: 50px)
   - White product cards for recommendations

2. **Element Builders**:
   - `_build_order_items_html()`: Table-based layout with product images
   - `_build_recommendations_html()`: 2-column grid with white cards
   - `_build_order_card()`: Grey container with dashed border

3. **Integration with Brand Voice**:
   - Fetch `brand_voice` from store settings
   - Pass to AI service for content generation

### 2.2 Update `TemplateService`
**File**: `backend/app/services/template_service.py`

**Changes**:
1. **New Prompt Method**:
   - `_generate_post_purchase_bridge_prompt()`: Generate AI bridge content based on brand voice
   - Support 4 voice variations with different tone instructions

2. **Voice-Aware Generation**:
   - Accept `brand_voice` parameter in `generate_ai_content()`
   - Select appropriate prompt template from database

### 2.3 Update `AIService`
**File**: `backend/app/services/ai_service.py`

**Changes**:
1. **Fetch Prompt by Brand Voice**:
   - Query `ai_prompt_templates` with `campaign_type='post_purchase'` AND `brand_voice=?`
   - Fallback to `friendly` if specific voice not found

2. **Variable Substitution**:
   - Replace `{customer_name}`, `{product_name}`, `{store_name}` in user_template
   - Pass to LLM with system_prompt

---

## Phase 3: HTML Template Structure

### 3.1 Email Layout
```html
<div style="max-width: 600px; margin: 0 auto;">
  <!-- Header -->
  <div style="text-align: center; padding: 30px 0 20px 0;">
    <p style="text-transform: uppercase; letter-spacing: 3px; font-size: 11px; color: #888;">
      {store_name}
    </p>
    <h1 style="font-size: 24px; margin: 10px 0 0 0; font-weight: 500;">
      Thank you for your order!
    </h1>
  </div>

  <!-- AI Bridge -->
  <div style="padding: 0 20px;">
    <p style="font-size: 16px; font-weight: 600;">Hi {customer_name},</p>
    <p style="font-size: 15px; color: #333;">{ai_generated_body}</p>
  </div>

  <!-- Order Card (Grey with Dashed Border) -->
  <div style="background-color: #f8f9fa; border: 1px dashed #ced4da; border-radius: 12px; padding: 25px; margin: 20px;">
    <!-- Order Header -->
    <table width="100%">
      <tr>
        <td style="font-size: 18px; font-weight: bold;">Order #{order_number}</td>
        <td align="right">
          <span style="background: #e9ecef; padding: 4px 10px; border-radius: 4px; font-size: 11px; font-weight: bold;">
            CONFIRMED
          </span>
        </td>
      </tr>
      <tr>
        <td style="font-size: 13px; color: #6c757d;">{order_date}</td>
        <td align="right" style="font-size: 15px; font-weight: bold;">Total: {order_total}</td>
      </tr>
    </table>

    <!-- Items Purchased -->
    <p style="font-size: 11px; font-weight: bold; color: #adb5bd; text-transform: uppercase;">
      Items Purchased
    </p>
    {order_items_html}

    <!-- Recommendations (White Cards) -->
    <div style="margin-top: 25px; padding-top: 20px; border-top: 1px solid #dee2e6;">
      <p style="font-size: 11px; font-weight: bold; color: #adb5bd; text-transform: uppercase;">
        Complete the Collection
      </p>
      {recommendations_section_html}
    </div>
  </div>

  <!-- CTA Button (Pill-shaped) -->
  <div style="text-align: center; padding: 30px 0;">
    <a href="{store_url}/collections/new-arrivals" 
       style="background-color: #000000; color: #ffffff; padding: 18px 45px; text-decoration: none; border-radius: 50px; font-weight: bold; font-size: 13px; text-transform: uppercase; display: inline-block; letter-spacing: 1px;">
      Explore Accessories
    </a>
  </div>

  <!-- Footer -->
  <div style="text-align: center; padding-top: 20px; font-size: 12px; color: #bbb; border-top: 1px solid #eee;">
    <p>
      <a href="{contact_url}" style="color: #bbb; text-decoration: none;">Support</a>
      &nbsp; | &nbsp;
      <a href="{unsubscribe_url}" style="color: #bbb; text-decoration: none;">Unsubscribe</a>
    </p>
  </div>
</div>
```

### 3.2 Order Items Snippet
```html
<table width="100%" border="0" cellspacing="0" cellpadding="0" style="margin-bottom: 12px;">
  <tr>
    <td width="55">
      <img src="{img}" width="50" height="50" style="border-radius: 6px; border: 1px solid #eee; object-fit: cover;">
    </td>
    <td style="padding-left: 12px; font-size: 14px;">
      <strong>{title}</strong><br>
      <span style="color:#888;">Qty: {qty}</span>
    </td>
    <td align="right" style="font-size: 14px; font-weight: 600;">{price}</td>
  </tr>
</table>
```

### 3.3 Recommendations Snippet (2-Column)
```html
<table width="100%" border="0" cellspacing="0" cellpadding="8">
  <tr>
    <td width="50%" valign="top" style="background: #ffffff; border-radius: 8px; border: 1px solid #efefef; text-align: center; padding: 12px;">
      <img src="{rec_img_1}" width="100%" style="border-radius: 4px; max-width: 100px; margin-bottom: 8px;">
      <p style="font-size: 12px; margin: 0 0 4px 0; color: #1a1a1a;"><strong>{rec_title_1}</strong></p>
      <p style="font-size: 12px; color: #007bff; margin: 0; font-weight: bold;">{rec_price_1}</p>
    </td>
    <td width="50%" valign="top" style="background: #ffffff; border-radius: 8px; border: 1px solid #efefef; text-align: center; padding: 12px;">
      <img src="{rec_img_2}" width="100%" style="border-radius: 4px; max-width: 100px; margin-bottom: 8px;">
      <p style="font-size: 12px; margin: 0 0 4px 0; color: #1a1a1a;"><strong>{rec_title_2}</strong></p>
      <p style="font-size: 12px; color: #007bff; margin: 0; font-weight: bold;">{rec_price_2}</p>
    </td>
  </tr>
</table>
```

---

## Phase 4: AI Prompt Templates

### 4.1 Minimal Voice
```
System Prompt:
You are a concise brand assistant. Use clear, direct language. No fluff. Under 40 words.

IMPORTANT: Write ONLY the bridge paragraph. Do NOT include:
- Greeting (Hi, Hello, Hey)
- Subject line
- Closing (Best regards, Thanks)
- Signature or name
- Markdown formatting (**bold**, *italic*, # headers)

Write in plain text only.

User Template:
Your {product_name} is being prepared. View the curated accessories below that complement your purchase.
```

### 4.2 Friendly Voice
```
System Prompt:
You are a warm, helpful brand advocate. Use inviting language. Under 60 words.

IMPORTANT: Write ONLY the bridge paragraph. Do NOT include:
- Greeting (Hi, Hello, Hey)
- Subject line
- Closing (Best regards, Thanks, Cheers)
- Signature or name
- Markdown formatting

Write in plain text only.

User Template:
We're so excited to get your {product_name} ready for you! While we work on that, check out these perfect pairings we've picked out just for you.
```

### 4.3 Professional Voice
```
System Prompt:
You are a sophisticated brand representative. Use formal, polished language. Under 60 words.

IMPORTANT: Write ONLY the bridge paragraph. Do NOT include:
- Greeting (Dear, Hello)
- Subject line
- Closing (Sincerely, Best regards)
- Signature or name
- Markdown formatting

Write in plain text only.

User Template:
We are currently processing your order for the {product_name}. To enhance your experience, we invite you to explore the selected accessories below.
```

### 4.4 Playful Voice
```
System Prompt:
You are a fun, energetic brand personality. Use lighthearted and spirited language. Under 60 words.

IMPORTANT: Write ONLY the bridge paragraph. Do NOT include:
- Greeting (Hey, What's up)
- Subject line
- Closing (Catch ya later, Peace out)
- Signature or name
- Markdown formatting

Write in plain text only.

User Template:
Great taste! Your {product_name} is getting ready for its big debut. Want to level up? Check out these cool add-ons we found for you!
```

---

## Phase 5: Migration Scripts

### 5.1 AI Prompt Migration
**File**: `backend/migrations/add_post_purchase_v2_ai_prompts.py`

- Insert/update 4 ai_prompt_templates records for post_purchase campaign
- Each with unique brand_voice: minimal, friendly, professional, playful

### 5.2 Content Template Migration
**File**: `backend/migrations/add_post_purchase_v2_content_templates.py`

- Insert/update content_templates record for post_purchase campaign
- Store the modular HTML template with all placeholders
- Subject: "Thank you for your order from {store_name}!"

---

## Phase 6: Testing & Validation

### 6.1 Unit Tests
- Test each brand voice generates appropriate tone
- Test HTML template renders correctly with all placeholders
- Test fallback to friendly voice when brand_voice not found

### 6.2 Integration Tests
- End-to-end email generation with real order data
- Visual regression testing for email HTML
- Cross-client email rendering tests (Gmail, Outlook, Apple Mail)

### 6.3 Revenue Tracking
- Verify tracking tokens on all product links
- Confirm "Explore Accessories" CTA tracking
- Validate recommendation click attribution

---

## Implementation Order

1. **Database Migrations** (Phase 1, 5)
   - Run ai_prompt_templates migration
   - Run content_templates migration

2. **Service Updates** (Phase 2)
   - Update AIService for voice-aware prompts
   - Update TemplateService for bridge content
   - Update PostPurchaseEmailService with new HTML

3. **Testing** (Phase 6)
   - Run unit tests
   - Run integration tests
   - Validate email rendering

---

## Success Metrics

- **Visual Consistency**: Email matches cart abandonment design language
- **Voice Accuracy**: AI content matches selected brand voice: minimal, friendly, professional, playful
- **Revenue Impact**: Cross-sell click-through rate on recommendations
- **Email Rendering**: Proper display across major email clients
