#!/usr/bin/env python3
"""
Migration: Unify all campaign email design to match post-purchase baseline

This migration resolves 14 design inconsistencies across 7 campaign types
by adopting the post-purchase template as the canonical design baseline.

Key unification changes:
1. White canvas (#ffffff) background — no gray frame
2. Title centered in header alongside store name
3. Consistent font-weight: 600 on greeting line
4. line-height: 1.6 on outer container div
5. No letter-spacing on card labels
6. Full-size CTA button (18px 45px padding, 13px font)
7. Clean font stack: 'Helvetica Neue', Arial, sans-serif
8. Unified footer with Contact, Help, Unsubscribe links

Campaigns updated:
- cart_abandonment (major: background, title, greeting, font)
- browse_abandonment (major: background, add title, font)
- checkout_abandonment (moderate: title, footer, line-height)
- re_engagement (moderate: h2→h1, title, color, label)
- refund_confirmation (major: background, title, CTA, footer)
- refund_rejection (major: background, title, CTA, footer)
- post_purchase (minor: add Help link to footer)

Usage:
    cd yona-marketing/backend
    python migrations/unify_email_design_v1.py
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from sqlalchemy import text
from app.db import engine


CART_ABANDONMENT_BODY = '''<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
</head>
<body style="margin: 0; padding: 0; background-color: #ffffff;">
<div style="max-width: 600px; margin: 0 auto; font-family: 'Helvetica Neue', Arial, sans-serif; color: #1a1a1a; line-height: 1.6;">

  <div style="text-align: center; padding: 30px 0 20px 0;">
    <p style="text-transform: uppercase; letter-spacing: 3px; font-size: 11px; margin: 0; color: #888;">{store_name}</p>
    <h1 style="font-size: 24px; margin: 10px 0 0 0; font-weight: 500;">Did you forget something?</h1>
  </div>

  <div style="padding: 0 20px;">
    <p style="font-size: 16px; font-weight: 600;">Hi {first_name},</p>
    <p style="font-size: 15px; color: #333;">{ai_generated_body}</p>
  </div>

  <div style="background-color: #f8f9fa; border: 1px dashed #ced4da; border-radius: 12px; padding: 25px; margin: 20px;">
    <p style="font-size: 11px; font-weight: bold; color: #adb5bd; text-transform: uppercase; margin-bottom: 15px;">Your Cart Summary</p>
    {product_images_section}
    <div style="margin-top: 20px; border-top: 1px solid #dee2e6; padding-top: 15px; text-align: right;">
      <p style="font-size: 16px; margin: 0;">Total: <strong style="font-size: 18px;">{cart_value}</strong></p>
    </div>
  </div>

  <div style="text-align: center; padding: 30px 0;">
    <a href="{checkout_url}" style="background-color: #000000; color: #ffffff; padding: 18px 45px; text-decoration: none; border-radius: 50px; font-weight: bold; font-size: 13px; text-transform: uppercase; display: inline-block; letter-spacing: 1px;">
      Resume Checkout
    </a>
  </div>

  <div style="text-align: center; padding: 20px; font-size: 12px; color: #bbb; border-top: 1px solid #eee;">
    <p style="margin: 0;"><a href="mailto:{support_email}" style="color: #bbb; text-decoration: none;">Contact</a> • <a href="{help_url}" style="color: #bbb; text-decoration: none;">Help</a> • <a href="{unsubscribe_url}" style="color: #bbb; text-decoration: none;">Unsubscribe</a></p>
  </div>

</div>
</body>
</html>'''


BROWSE_ABANDONMENT_BODY = '''<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
</head>
<body style="margin: 0; padding: 0; background-color: #ffffff;">
<div style="max-width: 600px; margin: 0 auto; font-family: 'Helvetica Neue', Arial, sans-serif; color: #1a1a1a; line-height: 1.6;">

  <div style="text-align: center; padding: 30px 0 20px 0;">
    <p style="text-transform: uppercase; letter-spacing: 3px; font-size: 11px; margin: 0; color: #888;">{store_name}</p>
    <h1 style="font-size: 24px; margin: 10px 0 0 0; font-weight: 500;">Still thinking about it?</h1>
  </div>

  <div style="padding: 0 20px;">
    <p style="font-size: 16px; font-weight: 600;">Hi {first_name},</p>
    <p style="font-size: 15px; color: #333;">{ai_generated_body}</p>
  </div>

  <div style="background-color: #f8f9fa; border: 1px dashed #ced4da; border-radius: 12px; padding: 25px; margin: 20px; text-align: center;">
    <p style="font-size: 11px; font-weight: bold; color: #adb5bd; text-transform: uppercase; margin-bottom: 15px;">Recently Viewed</p>
    <img src="{product_image_url}" width="200" style="border-radius: 8px; margin-bottom: 15px; border: 1px solid #eee; max-width: 100%; height: auto;" alt="{product_name}">
    <h3 style="margin: 0; font-size: 18px; color: #1a1a1a;">{product_name}</h3>
    <p style="font-size: 16px; font-weight: bold; color: #000; margin: 10px 0 0 0;">{product_price}</p>
  </div>

  <div style="text-align: center; padding: 30px 0;">
    <a href="{product_url}" style="background-color: #000000; color: #ffffff; padding: 18px 45px; text-decoration: none; border-radius: 50px; font-weight: bold; font-size: 13px; text-transform: uppercase; display: inline-block; letter-spacing: 1px;">
      View Product
    </a>
  </div>

  <div style="text-align: center; padding: 20px; font-size: 12px; color: #bbb; border-top: 1px solid #eee;">
    <p style="margin: 0;"><a href="mailto:{support_email}" style="color: #bbb; text-decoration: none;">Contact</a> • <a href="{help_url}" style="color: #bbb; text-decoration: none;">Help</a> • <a href="{unsubscribe_url}" style="color: #bbb; text-decoration: none;">Unsubscribe</a></p>
  </div>

</div>
</body>
</html>'''


CHECKOUT_ABANDONMENT_BODY = '''<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
</head>
<body style="margin: 0; padding: 0; background-color: #ffffff;">
<div style="max-width: 600px; margin: 0 auto; font-family: 'Helvetica Neue', Arial, sans-serif; color: #1a1a1a; line-height: 1.6;">

  <div style="text-align: center; padding: 30px 0 20px 0;">
    <p style="text-transform: uppercase; letter-spacing: 3px; font-size: 11px; margin: 0; color: #888;">{store_name}</p>
    <h1 style="font-size: 24px; margin: 10px 0 0 0; font-weight: 500;">Complete Your Order</h1>
  </div>

  <div style="padding: 0 20px;">
    <p style="font-size: 16px; font-weight: 600;">Hi {first_name},</p>
    <p style="font-size: 15px; color: #333;">{ai_generated_body}</p>
  </div>

  <div style="background-color: #f8f9fa; border: 1px dashed #ced4da; border-radius: 12px; padding: 25px; margin: 20px;">
    <p style="font-size: 11px; font-weight: bold; color: #adb5bd; text-transform: uppercase; margin-bottom: 15px;">Order Summary</p>
    {checkout_items_grid}
    <div style="margin-top: 20px; border-top: 1px solid #dee2e6; padding-top: 15px; text-align: right;">
      <p style="font-size: 15px;">Total Reserved: <strong>{checkout_total}</strong></p>
    </div>
  </div>

  <div style="text-align: center; padding: 30px 0;">
    <a href="{secure_checkout_url}" style="background-color: #000000; color: #ffffff; padding: 18px 45px; text-decoration: none; border-radius: 50px; font-weight: bold; font-size: 13px; text-transform: uppercase; display: inline-block; letter-spacing: 1px;">
      Secure My Order Now
    </a>
  </div>

  <div style="text-align: center; padding: 20px; font-size: 12px; color: #bbb; border-top: 1px solid #eee;">
    <p style="margin: 0;"><a href="mailto:{support_email}" style="color: #bbb; text-decoration: none;">Contact</a> • <a href="{help_url}" style="color: #bbb; text-decoration: none;">Help</a> • <a href="{unsubscribe_url}" style="color: #bbb; text-decoration: none;">Unsubscribe</a></p>
  </div>

</div>
</body>
</html>'''


RE_ENGAGEMENT_BODY = '''<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
</head>
<body style="margin: 0; padding: 0; background-color: #ffffff;">
<div style="max-width: 600px; margin: 0 auto; font-family: 'Helvetica Neue', Arial, sans-serif; color: #1a1a1a; line-height: 1.6;">

  <div style="text-align: center; padding: 30px 0 20px 0;">
    <p style="text-transform: uppercase; letter-spacing: 3px; font-size: 11px; margin: 0; color: #888;">{store_name}</p>
    <h1 style="font-size: 24px; margin: 10px 0 0 0; font-weight: 500;">A long time no see...</h1>
  </div>

  <div style="padding: 0 20px;">
    <p style="font-size: 16px; font-weight: 600;">Hi {first_name},</p>
    <p style="font-size: 15px; color: #333;">{ai_generated_body}</p>
  </div>

  <div style="background-color: #f8f9fa; border: 1px dashed #ced4da; border-radius: 12px; padding: 25px; margin: 20px;">
    <p style="font-size: 11px; font-weight: bold; color: #adb5bd; text-transform: uppercase; margin-bottom: 15px;">Newly Curated for You</p>
    {new_arrivals_grid}
  </div>

  <div style="text-align: center; padding: 30px 0;">
    <a href="{explore_all_url}" style="background-color: #000000; color: #ffffff; padding: 18px 45px; text-decoration: none; border-radius: 50px; font-weight: bold; font-size: 13px; text-transform: uppercase; display: inline-block; letter-spacing: 1px;">
      Explore the Collection
    </a>
  </div>

  <div style="text-align: center; padding: 20px; font-size: 12px; color: #bbb; border-top: 1px solid #eee;">
    <p style="margin: 0;"><a href="mailto:{support_email}" style="color: #bbb; text-decoration: none;">Contact</a> • <a href="{help_url}" style="color: #bbb; text-decoration: none;">Help</a> • <a href="{unsubscribe_url}" style="color: #bbb; text-decoration: none;">Unsubscribe</a></p>
  </div>

</div>
</body>
</html>'''


POST_PURCHASE_BODY = '''<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
</head>
<body style="margin: 0; padding: 0; background-color: #ffffff;">
<div style="max-width: 600px; margin: 0 auto; font-family: 'Helvetica Neue', Arial, sans-serif; color: #1a1a1a; line-height: 1.6;">

  <div style="text-align: center; padding: 30px 0 20px 0;">
    <p style="text-transform: uppercase; letter-spacing: 3px; font-size: 11px; margin: 0; color: #888;">{store_name}</p>
    <h1 style="font-size: 24px; margin: 10px 0 0 0; font-weight: 500;">Thank you for your order!</h1>
  </div>

  <div style="padding: 0 20px;">
    <p style="font-size: 16px; font-weight: 600;">Hi {customer_name},</p>
    <p style="font-size: 15px; color: #333;">{ai_generated_body}</p>
  </div>

  <div style="background-color: #f8f9fa; border: 1px dashed #ced4da; border-radius: 12px; padding: 25px; margin: 20px;">
    <table width="100%" border="0" cellspacing="0" cellpadding="0" style="margin-bottom: 20px; border-bottom: 1px solid #dee2e6; padding-bottom: 15px;">
      <tr>
        <td style="font-size: 18px; font-weight: bold;">Order #{order_number}</td>
        <td align="right"><span style="background: #e9ecef; padding: 4px 10px; border-radius: 4px; font-size: 11px; font-weight: bold;">CONFIRMED</span></td>
      </tr>
      <tr>
        <td style="font-size: 13px; color: #6c757d; padding-top: 5px;">{order_date}</td>
        <td align="right" style="font-size: 15px; font-weight: bold; padding-top: 5px;">Total: {order_total}</td>
      </tr>
    </table>

    <p style="font-size: 11px; font-weight: bold; color: #adb5bd; text-transform: uppercase; margin-bottom: 15px;">Items Purchased</p>
    {order_items_html}

    <div style="margin-top: 25px; padding-top: 20px; border-top: 1px solid #dee2e6;">
      <p style="font-size: 11px; font-weight: bold; color: #adb5bd; text-transform: uppercase; margin-bottom: 15px;">Complete the Collection</p>
      {recommendations_section_html}
    </div>
  </div>

  <div style="text-align: center; padding: 30px 0;">
    <a href="{accessories_collection_url}" style="background-color: #000000; color: #ffffff; padding: 18px 45px; text-decoration: none; border-radius: 50px; font-weight: bold; font-size: 13px; text-transform: uppercase; display: inline-block; letter-spacing: 1px;">
      Explore Accessories
    </a>
  </div>

  <div style="text-align: center; padding: 20px; font-size: 12px; color: #bbb; border-top: 1px solid #eee;">
    <p style="margin: 0;"><a href="mailto:{support_email}" style="color: #bbb; text-decoration: none;">Contact</a> • <a href="{help_url}" style="color: #bbb; text-decoration: none;">Help</a> • <a href="{unsubscribe_url}" style="color: #bbb; text-decoration: none;">Unsubscribe</a></p>
  </div>

</div>
</body>
</html>'''


REFUND_CONFIRMATION_BODY = '''<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
</head>
<body style="margin: 0; padding: 0; background-color: #ffffff;">
<div style="max-width: 600px; margin: 0 auto; font-family: 'Helvetica Neue', Arial, sans-serif; color: #1a1a1a; line-height: 1.6;">

  <div style="text-align: center; padding: 30px 0 20px 0;">
    <p style="text-transform: uppercase; letter-spacing: 3px; font-size: 11px; margin: 0; color: #888;">{store_name}</p>
    <h1 style="font-size: 24px; margin: 10px 0 0 0; font-weight: 500;">Refund Confirmation</h1>
  </div>

  <div style="padding: 0 20px;">
    <p style="font-size: 16px; font-weight: 600;">Hello,</p>
    <p style="font-size: 15px; color: #333;">Your refund request has been processed successfully.</p>
  </div>

  <div style="background-color: #f8f9fa; border: 1px dashed #ced4da; border-radius: 12px; padding: 25px; margin: 20px;">
    <p style="font-size: 11px; font-weight: bold; color: #adb5bd; text-transform: uppercase; margin-bottom: 15px;">Refund Details</p>
    <table style="width: 100%; border-collapse: collapse;">
      <tr>
        <td style="padding: 8px 0; color: #666; font-size: 14px;">Refund Amount:</td>
        <td style="padding: 8px 0; text-align: right; font-weight: bold; font-size: 16px;">${refund_amount} {currency}</td>
      </tr>
      <tr>
        <td style="padding: 8px 0; color: #666; font-size: 14px;">Credit ID:</td>
        <td style="padding: 8px 0; text-align: right; font-family: monospace; font-size: 12px; color: #888;">{credit_id}</td>
      </tr>
      <tr>
        <td style="padding: 8px 0; color: #666; font-size: 14px;">Processed:</td>
        <td style="padding: 8px 0; text-align: right; font-size: 14px;">{processed_at}</td>
      </tr>
    </table>
  </div>

  <div style="background-color: #fffbeb; border: 1px solid #f59e0b; border-radius: 12px; padding: 20px; margin: 20px;">
    <p style="font-size: 14px; color: #92400e; margin: 0 0 10px 0; font-weight: bold; line-height: 1.4;">Important: App Credit</p>
    <p style="font-size: 13px; color: #92400e; margin: 0; line-height: 1.5;">
      This refund has been issued as an <strong>App Credit</strong>. The credit will be automatically applied as a deduction on your next Shopify invoice under the 'Apps' section. It is not a cash refund to your payment method.
    </p>
  </div>

  <div style="text-align: center; padding: 30px 0;">
    <p style="font-size: 14px; color: #666; margin: 0 0 15px 0;">Need a cash refund instead?</p>
    <a href="mailto:support@yonamark.com" style="background-color: #000000; color: #ffffff; padding: 18px 45px; text-decoration: none; border-radius: 50px; font-weight: bold; font-size: 13px; text-transform: uppercase; display: inline-block; letter-spacing: 1px;">
      Contact Support
    </a>
  </div>

  <div style="text-align: center; padding: 20px; font-size: 12px; color: #bbb; border-top: 1px solid #eee;">
    <p style="margin: 0;">Refund ID: {refund_id}</p>
    <p style="margin: 5px 0 0 0;"><a href="mailto:{support_email}" style="color: #bbb; text-decoration: none;">Contact</a> • <a href="{help_url}" style="color: #bbb; text-decoration: none;">Help</a> • <a href="{unsubscribe_url}" style="color: #bbb; text-decoration: none;">Unsubscribe</a></p>
  </div>

</div>
</body>
</html>'''


REFUND_REJECTION_BODY = '''<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
</head>
<body style="margin: 0; padding: 0; background-color: #ffffff;">
<div style="max-width: 600px; margin: 0 auto; font-family: 'Helvetica Neue', Arial, sans-serif; color: #1a1a1a; line-height: 1.6;">

  <div style="text-align: center; padding: 30px 0 20px 0;">
    <p style="text-transform: uppercase; letter-spacing: 3px; font-size: 11px; margin: 0; color: #888;">{store_name}</p>
    <h1 style="font-size: 24px; margin: 10px 0 0 0; font-weight: 500;">Refund Request Update</h1>
  </div>

  <div style="padding: 0 20px;">
    <p style="font-size: 16px; font-weight: 600;">Hello,</p>
    <p style="font-size: 15px; color: #333;">We have reviewed your refund request for invoice <strong>#{invoice_id}</strong>.</p>
  </div>

  <div style="background-color: #f8f9fa; border: 1px dashed #ced4da; border-radius: 12px; padding: 25px; margin: 20px;">
    <p style="font-size: 11px; font-weight: bold; color: #adb5bd; text-transform: uppercase; margin-bottom: 15px;">Request Details</p>
    <table style="width: 100%; border-collapse: collapse;">
      <tr>
        <td style="padding: 8px 0; color: #666; font-size: 14px;">Requested Amount:</td>
        <td style="padding: 8px 0; text-align: right; font-weight: bold; font-size: 16px;">${refund_amount} {currency}</td>
      </tr>
      <tr>
        <td style="padding: 8px 0; color: #666; font-size: 14px;">Reviewed:</td>
        <td style="padding: 8px 0; text-align: right; font-size: 14px;">{reviewed_at}</td>
      </tr>
    </table>
  </div>

  <div style="background-color: #fef2f2; border: 1px solid #fecaca; border-radius: 12px; padding: 20px; margin: 20px;">
    <p style="font-size: 14px; color: #991b1b; margin: 0 0 10px 0; font-weight: bold; line-height: 1.4;">Unable to Approve</p>
    <p style="font-size: 13px; color: #991b1b; margin: 0; line-height: 1.5;">{rejection_reason}</p>
  </div>

  <div style="text-align: center; padding: 30px 0;">
    <p style="font-size: 14px; color: #666; margin: 0 0 15px 0;">Have questions about this decision?</p>
    <a href="mailto:support@yonamark.com" style="background-color: #000000; color: #ffffff; padding: 18px 45px; text-decoration: none; border-radius: 50px; font-weight: bold; font-size: 13px; text-transform: uppercase; display: inline-block; letter-spacing: 1px;">
      Contact Support
    </a>
  </div>

  <div style="text-align: center; padding: 20px; font-size: 12px; color: #bbb; border-top: 1px solid #eee;">
    <p style="margin: 0;">Request ID: {refund_id}</p>
    <p style="margin: 5px 0 0 0;"><a href="mailto:{support_email}" style="color: #bbb; text-decoration: none;">Contact</a> • <a href="{help_url}" style="color: #bbb; text-decoration: none;">Help</a> • <a href="{unsubscribe_url}" style="color: #bbb; text-decoration: none;">Unsubscribe</a></p>
  </div>

</div>
</body>
</html>'''


def get_all_templates() -> list:
    return [
        {
            "campaign_type": "cart_abandonment",
            "brand_voice": "professional",
            "subject_tpl": "Your cart awaits, {first_name}",
            "body_tpl": CART_ABANDONMENT_BODY
        },
        {
            "campaign_type": "cart_abandonment",
            "brand_voice": "friendly",
            "subject_tpl": "You left something behind, {first_name}!",
            "body_tpl": CART_ABANDONMENT_BODY
        },
        {
            "campaign_type": "cart_abandonment",
            "brand_voice": "minimal",
            "subject_tpl": "Your cart is waiting",
            "body_tpl": CART_ABANDONMENT_BODY
        },
        {
            "campaign_type": "cart_abandonment",
            "brand_voice": "playful",
            "subject_tpl": "{first_name}, your cart misses you!",
            "body_tpl": CART_ABANDONMENT_BODY
        },
        {
            "campaign_type": "browse_abandonment",
            "brand_voice": "professional",
            "subject_tpl": "Still thinking about it, {first_name}?",
            "body_tpl": BROWSE_ABANDONMENT_BODY
        },
        {
            "campaign_type": "browse_abandonment",
            "brand_voice": "friendly",
            "subject_tpl": "Take another look, {first_name}!",
            "body_tpl": BROWSE_ABANDONMENT_BODY
        },
        {
            "campaign_type": "browse_abandonment",
            "brand_voice": "minimal",
            "subject_tpl": "You recently viewed this",
            "body_tpl": BROWSE_ABANDONMENT_BODY
        },
        {
            "campaign_type": "browse_abandonment",
            "brand_voice": "playful",
            "subject_tpl": "{first_name}, your {product_name} misses you!",
            "body_tpl": BROWSE_ABANDONMENT_BODY
        },
        {
            "campaign_type": "checkout_abandonment",
            "brand_voice": "professional",
            "subject_tpl": "Complete Your Order - Secure Checkout",
            "body_tpl": CHECKOUT_ABANDONMENT_BODY
        },
        {
            "campaign_type": "checkout_abandonment",
            "brand_voice": "friendly",
            "subject_tpl": "You're almost there! Complete your order",
            "body_tpl": CHECKOUT_ABANDONMENT_BODY
        },
        {
            "campaign_type": "checkout_abandonment",
            "brand_voice": "minimal",
            "subject_tpl": "Complete your order",
            "body_tpl": CHECKOUT_ABANDONMENT_BODY
        },
        {
            "campaign_type": "checkout_abandonment",
            "brand_voice": "playful",
            "subject_tpl": "Don't leave your items behind!",
            "body_tpl": CHECKOUT_ABANDONMENT_BODY
        },
        {
            "campaign_type": "re_engagement",
            "brand_voice": "professional",
            "subject_tpl": "We Value Your Business - {store_name}",
            "body_tpl": RE_ENGAGEMENT_BODY
        },
        {
            "campaign_type": "re_engagement",
            "brand_voice": "friendly",
            "subject_tpl": "We've missed you, {first_name}!",
            "body_tpl": RE_ENGAGEMENT_BODY
        },
        {
            "campaign_type": "re_engagement",
            "brand_voice": "minimal",
            "subject_tpl": "New arrivals at {store_name}",
            "body_tpl": RE_ENGAGEMENT_BODY
        },
        {
            "campaign_type": "re_engagement",
            "brand_voice": "playful",
            "subject_tpl": "Where have you been, {first_name}?",
            "body_tpl": RE_ENGAGEMENT_BODY
        },
        {
            "campaign_type": "post_purchase",
            "brand_voice": "professional",
            "subject_tpl": "Order Confirmation - #{order_number}",
            "body_tpl": POST_PURCHASE_BODY
        },
        {
            "campaign_type": "post_purchase",
            "brand_voice": "friendly",
            "subject_tpl": "Your order is confirmed!",
            "body_tpl": POST_PURCHASE_BODY
        },
        {
            "campaign_type": "post_purchase",
            "brand_voice": "minimal",
            "subject_tpl": "Order Confirmed",
            "body_tpl": POST_PURCHASE_BODY
        },
        {
            "campaign_type": "post_purchase",
            "brand_voice": "playful",
            "subject_tpl": "Woo-hoo! Your order is on its way!",
            "body_tpl": POST_PURCHASE_BODY
        },
        {
            "campaign_type": "refund_confirmation",
            "brand_voice": "professional",
            "subject_tpl": "Refund Processed - {store_name}",
            "body_tpl": REFUND_CONFIRMATION_BODY
        },
        {
            "campaign_type": "refund_rejection",
            "brand_voice": "professional",
            "subject_tpl": "Refund Request Update - {store_name}",
            "body_tpl": REFUND_REJECTION_BODY
        },
    ]


def unify_email_design():
    templates = get_all_templates()

    with engine.connect() as conn:
        print("Unifying email design across all campaigns...")
        print("=" * 60)

        for template in templates:
            try:
                result = conn.execute(text("""
                    SELECT id FROM content_templates
                    WHERE campaign_type = :campaign_type
                    AND brand_voice = :brand_voice
                """), {
                    "campaign_type": template["campaign_type"],
                    "brand_voice": template["brand_voice"]
                })

                existing = result.fetchone()

                if existing:
                    conn.execute(text("""
                        UPDATE content_templates
                        SET subject_tpl = :subject_tpl,
                            body_tpl = :body_tpl
                        WHERE id = :id
                    """), {
                        "id": existing[0],
                        "subject_tpl": template["subject_tpl"],
                        "body_tpl": template["body_tpl"]
                    })
                    print(f"  Updated {template['campaign_type']}/{template['brand_voice']}")
                else:
                    conn.execute(text("""
                        INSERT INTO content_templates
                        (id, campaign_type, brand_voice, subject_tpl, body_tpl)
                        VALUES (gen_random_uuid(), :campaign_type, :brand_voice, :subject_tpl, :body_tpl)
                    """), template)
                    print(f"  Created {template['campaign_type']}/{template['brand_voice']}")

                conn.commit()

            except Exception as e:
                print(f"  ERROR {template['campaign_type']}/{template['brand_voice']}: {e}")
                conn.rollback()

    print("\n" + "=" * 60)
    print("Email Design Unification Completed!")
    print("=" * 60)
    print("\nUnified changes applied:")
    print("  [x] White canvas (#ffffff) - no gray frame")
    print("  [x] Title centered in header alongside store name")
    print("  [x] font-weight: 600 on greeting line")
    print("  [x] line-height: 1.6 on outer container div")
    print("  [x] No letter-spacing on card labels")
    print("  [x] Full-size CTA button (18px 45px, 13px font)")
    print("  [x] Clean font stack: 'Helvetica Neue', Arial, sans-serif")
    print("  [x] Unified footer: Contact, Help, Unsubscribe")
    print("\nCampaign-specific changes:")
    print("  cart_abandonment:  background, title, greeting, font, label")
    print("  browse_abandonment: background, add title, font, label, CTA padding")
    print("  checkout_abandonment: title, footer, line-height, CTA padding")
    print("  re_engagement: h2->h1, title, color #444->#333, label, CTA padding")
    print("  refund_confirmation: background, title, greeting, CTA, footer, font")
    print("  refund_rejection: background, title, greeting, CTA, footer, font")
    print("  post_purchase: footer (add Help link)")


if __name__ == "__main__":
    unify_email_design()
