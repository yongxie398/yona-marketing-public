#!/usr/bin/env python3
"""
Migration: Add mobile-responsive refund email templates

Follows the same fluid design pattern as cart_abandonment emails:
- Viewport meta tag for proper scaling
- max-width: 600px container that shrinks on mobile
- Percentage-based spacing
- Touch-friendly buttons (min 44px height)
- Fluid images with max-width: 100%

Usage:
    cd yona-marketing/backend
    python migrations/add_refund_email_templates.py
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from sqlalchemy import text
from app.db import engine


def add_refund_email_templates():
    """Add mobile-responsive refund email templates."""

    # Refund Confirmation Template - Mobile Responsive
    confirmation_body = '''<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Refund Confirmation</title>
</head>
<body style="font-family: 'Helvetica Neue', Helvetica, Arial, sans-serif; line-height: 1.6; color: #1a1a1a; background-color: #f4f4f4; margin: 0; padding: 20px;">
    <!-- Fluid container: max-width on desktop, 100% on mobile -->
    <div style="max-width: 600px; margin: 0 auto; background-color: #ffffff;">
        
        <!-- Header -->
        <div style="text-align: center; padding: 30px 20px 20px 20px;">
            <p style="text-transform: uppercase; letter-spacing: 3px; font-size: 11px; margin: 0; color: #888;">{store_name}</p>
        </div>
        
        <!-- Body - Fluid padding (20px on all screen sizes) -->
        <div style="padding: 0 20px;">
            <!-- Responsive heading: 24px scales well on mobile -->
            <h1 style="font-size: 24px; margin: 0 0 15px 0; font-weight: 500; line-height: 1.3;">Refund Confirmation</h1>
            <p style="font-size: 16px; margin: 0 0 10px 0;">Hello,</p>
            <p style="font-size: 15px; color: #333; margin: 0 0 20px 0;">Your refund request has been processed successfully.</p>
        </div>
        
        <!-- Refund Details Card - Fluid margin (20px on all sides) -->
        <div style="background-color: #f8f9fa; border: 1px dashed #ced4da; border-radius: 12px; padding: 25px 20px; margin: 20px;">
            <p style="font-size: 11px; font-weight: bold; color: #adb5bd; text-transform: uppercase; margin: 0 0 20px 0; letter-spacing: 1px;">Refund Details</p>
            
            <!-- Table-based layout for email client compatibility -->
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
        
        <!-- Important Notice Card (Amber) - Fluid margin -->
        <div style="background-color: #fffbeb; border: 1px solid #f59e0b; border-radius: 12px; padding: 20px; margin: 20px;">
            <p style="font-size: 14px; color: #92400e; margin: 0 0 10px 0; font-weight: bold; line-height: 1.4;">Important: App Credit</p>
            <p style="font-size: 13px; color: #92400e; margin: 0; line-height: 1.5;">
                This refund has been issued as an <strong>App Credit</strong>. The credit will be automatically applied as a deduction on your next Shopify invoice under the 'Apps' section. It is not a cash refund to your payment method.
            </p>
        </div>
        
        <!-- Support CTA - Centered, touch-friendly button -->
        <div style="text-align: center; padding: 20px;">
            <p style="font-size: 14px; color: #666; margin: 0 0 15px 0;">Need a cash refund instead?</p>
            <!-- 
                Mobile-friendly button:
                - Large padding (14px 35px) for touch target
                - display: inline-block for proper sizing
                - border-radius: 50px for pill shape
            -->
            <a href="mailto:support@yonamark.com" style="background-color: #000000; color: #ffffff; padding: 14px 35px; text-decoration: none; border-radius: 50px; font-weight: bold; font-size: 12px; text-transform: uppercase; display: inline-block; letter-spacing: 1px; min-height: 44px; box-sizing: border-box;">
                Contact Support
            </a>
        </div>
        
        <!-- Footer -->
        <div style="text-align: center; padding: 20px; font-size: 12px; color: #bbb; border-top: 1px solid #eee;">
            <p style="margin: 0;">Refund ID: {refund_id}</p>
            <p style="margin: 5px 0 0 0;">Questions? Just reply to this email.</p>
        </div>
        
    </div>
</body>
</html>'''

    # Refund Rejection Template - Mobile Responsive
    rejection_body = '''<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Refund Request Update</title>
</head>
<body style="font-family: 'Helvetica Neue', Helvetica, Arial, sans-serif; line-height: 1.6; color: #1a1a1a; background-color: #f4f4f4; margin: 0; padding: 20px;">
    <!-- Fluid container -->
    <div style="max-width: 600px; margin: 0 auto; background-color: #ffffff;">
        
        <!-- Header -->
        <div style="text-align: center; padding: 30px 20px 20px 20px;">
            <p style="text-transform: uppercase; letter-spacing: 3px; font-size: 11px; margin: 0; color: #888;">{store_name}</p>
        </div>
        
        <!-- Body -->
        <div style="padding: 0 20px;">
            <h1 style="font-size: 24px; margin: 0 0 15px 0; font-weight: 500; line-height: 1.3;">Refund Request Update</h1>
            <p style="font-size: 16px; margin: 0 0 10px 0;">Hello,</p>
            <p style="font-size: 15px; color: #333; margin: 0 0 20px 0;">We have reviewed your refund request for invoice <strong>#{invoice_id}</strong>.</p>
        </div>
        
        <!-- Request Details Card -->
        <div style="background-color: #f8f9fa; border: 1px dashed #ced4da; border-radius: 12px; padding: 25px 20px; margin: 20px;">
            <p style="font-size: 11px; font-weight: bold; color: #adb5bd; text-transform: uppercase; margin: 0 0 20px 0; letter-spacing: 1px;">Request Details</p>
            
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
        
        <!-- Rejection Reason Card -->
        <div style="background-color: #fef2f2; border: 1px solid #fecaca; border-radius: 12px; padding: 20px; margin: 20px;">
            <p style="font-size: 14px; color: #991b1b; margin: 0 0 10px 0; font-weight: bold; line-height: 1.4;">Unable to Approve</p>
            <p style="font-size: 13px; color: #991b1b; margin: 0; line-height: 1.5;">{rejection_reason}</p>
        </div>
        
        <!-- Support CTA -->
        <div style="text-align: center; padding: 20px;">
            <p style="font-size: 14px; color: #666; margin: 0 0 15px 0;">Have questions about this decision?</p>
            <!-- Touch-friendly button -->
            <a href="mailto:support@yonamark.com" style="background-color: #000000; color: #ffffff; padding: 14px 35px; text-decoration: none; border-radius: 50px; font-weight: bold; font-size: 12px; text-transform: uppercase; display: inline-block; letter-spacing: 1px; min-height: 44px; box-sizing: border-box;">
                Contact Support
            </a>
        </div>
        
        <!-- Footer -->
        <div style="text-align: center; padding: 20px; font-size: 12px; color: #bbb; border-top: 1px solid #eee;">
            <p style="margin: 0;">Request ID: {refund_id}</p>
            <p style="margin: 5px 0 0 0;">Questions? Just reply to this email.</p>
        </div>
        
    </div>
</body>
</html>'''

    templates = [
        {
            "campaign_type": "refund_confirmation",
            "brand_voice": "professional",
            "subject_tpl": "Refund Processed - {store_name}",
            "body_tpl": confirmation_body
        },
        {
            "campaign_type": "refund_rejection",
            "brand_voice": "professional",
            "subject_tpl": "Refund Request Update - {store_name}",
            "body_tpl": rejection_body
        }
    ]

    try:
        with engine.connect() as conn:
            for template in templates:
                # Check if template already exists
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
                    # Update existing template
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
                    print(f"✅ Updated {template['campaign_type']} template")
                else:
                    # Insert new template
                    conn.execute(text("""
                        INSERT INTO content_templates (id, campaign_type, brand_voice, subject_tpl, body_tpl)
                        VALUES (gen_random_uuid(), :campaign_type, :brand_voice, :subject_tpl, :body_tpl)
                    """), {
                        "campaign_type": template["campaign_type"],
                        "brand_voice": template["brand_voice"],
                        "subject_tpl": template["subject_tpl"],
                        "body_tpl": template["body_tpl"]
                    })
                    print(f"✅ Created {template['campaign_type']} template")
            
            conn.commit()
            print("\n✅ Mobile-responsive refund email templates migration completed!")
            
    except Exception as e:
        print(f"\n❌ Error during migration: {e}")
        raise


if __name__ == "__main__":
    add_refund_email_templates()
