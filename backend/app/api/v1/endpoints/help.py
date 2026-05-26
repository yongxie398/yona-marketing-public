"""Help Center API endpoints"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import List, Optional

router = APIRouter()


class HelpCategory(BaseModel):
    slug: str
    title: str
    description: str
    articles: List[dict]


class HelpArticle(BaseModel):
    slug: str
    title: str
    content: str
    category: str


class ContactSupportRequest(BaseModel):
    name: str
    email: str
    subject: str
    message: str
    store_id: Optional[str] = None


# Static help content
HELP_CATEGORIES = [
    {
        "slug": "getting-started",
        "title": "Getting Started",
        "description": "Installation, setup, and first steps",
        "articles": [
            {"slug": "quick-start", "title": "Quick Start Guide"},
            {"slug": "installation", "title": "Installation"},
            {"slug": "first-campaign", "title": "First Campaign Setup"}
        ]
    },
    {
        "slug": "billing",
        "title": "Billing & Plans",
        "description": "Pricing, refunds, and subscriptions",
        "articles": [
            {"slug": "pricing-plans", "title": "Pricing Plans"},
            {"slug": "request-refund", "title": "Request a Refund"},
            {"slug": "understanding-invoice", "title": "Understanding Your Invoice"}
        ]
    },
    {
        "slug": "campaigns",
        "title": "Campaigns",
        "description": "Email types, settings, and best practices",
        "articles": [
            {"slug": "email-types", "title": "Email Types"},
            {"slug": "campaign-settings", "title": "Campaign Settings"},
            {"slug": "best-practices", "title": "Best Practices"}
        ]
    },
    {
        "slug": "troubleshooting",
        "title": "Troubleshooting",
        "description": "Common issues and solutions",
        "articles": [
            {"slug": "common-issues", "title": "Common Issues"},
            {"slug": "email-deliverability", "title": "Email Deliverability"},
            {"slug": "shopify-integration", "title": "Shopify Integration"}
        ]
    }
]

HELP_ARTICLES = {
    "quick-start": {
        "slug": "quick-start",
        "title": "Quick Start Guide",
        "category": "getting-started",
        "content": """
# Quick Start Guide

Welcome to Yona AI! This guide will help you get started with your first AI-powered email campaigns.

## 1. Installation

1. Install the Yona AI app from the Shopify App Store
2. Complete the onboarding process
3. Grant necessary permissions

## 2. Connect Your Store

Yona AI will automatically sync with your Shopify store to:
- Import customer data
- Track orders and behavior
- Set up product catalogs

## 3. Configure Your First Campaign

1. Go to Campaigns → Create New
2. Select campaign type (Cart Abandonment, Browse Abandonment, etc.)
3. Customize email templates
4. Set timing and triggers
5. Activate your campaign

## 4. Monitor Performance

Use the Dashboard to track:
- Emails sent
- Open rates
- Click-through rates
- Revenue generated

## Need Help?

Contact us at support@yonamark.com
"""
    },
    "installation": {
        "slug": "installation",
        "title": "Installation",
        "category": "getting-started",
        "content": """
# Installation

## Requirements

- Shopify store (any plan)
- Admin access to install apps
- Valid email address

## Step-by-Step Installation

1. Visit the Shopify App Store
2. Search for "Yona AI"
3. Click "Add app"
4. Review permissions and click "Install app"
5. Complete the onboarding wizard
6. You're ready to go!

## Permissions Required

- Read products, orders, customers
- Write marketing events
- Manage email templates

## Troubleshooting

If you encounter issues during installation:
1. Clear your browser cache
2. Try incognito mode
3. Contact support@yonamark.com
"""
    },
    "first-campaign": {
        "slug": "first-campaign",
        "title": "First Campaign Setup",
        "category": "getting-started",
        "content": """
# First Campaign Setup

## Choose Your Campaign Type

### Cart Abandonment
- Trigger: Customer adds to cart but doesn't checkout
- Timing: 1 hour, 24 hours
- Goal: Recover lost sales

### Browse Abandonment
- Trigger: Customer views product but doesn't add to cart
- Timing: 30 minutes, 2 hours
- Goal: Re-engage shoppers

### Post-Purchase
- Trigger: After order confirmation
- Timing: Immediately, 7 days later
- Goal: Build loyalty

## Setup Steps

1. Select campaign type
2. Choose products to include
3. Customize email template
4. Set send timing
5. Review and activate

## Tips for Success

- Personalize subject lines
- Include product images
- Add clear CTAs
- Test before launching
"""
    },
    "pricing-plans": {
        "slug": "pricing-plans",
        "title": "Pricing Plans",
        "category": "billing",
        "content": """
# Pricing Plans

## Starter Plan (Free)
- Up to 100 emails/month
- Basic templates
- Standard support
- Perfect for testing

## Growth Plan ($49/month)
- Unlimited emails
- Advanced templates
- Priority support
- AI optimization
- Analytics dashboard

## Enterprise Plan (Custom)
- Dedicated account manager
- Custom integrations
- SLA guarantee
- White-label options

## Billing

- Monthly billing
- Prorated upgrades
- 14-day refund policy
- Cancel anytime

## Questions?

Email billing@yonamark.com
"""
    },
    "request-refund": {
        "slug": "request-refund",
        "title": "Request a Refund",
        "category": "billing",
        "content": """
# Request a Refund

## Eligibility

- Within 14 days of purchase
- Automatic for amounts under $100
- Manual review for larger amounts

## How to Request

1. Go to Billing → Invoice History
2. Find the invoice you want to refund
3. Click "Request Refund"
4. Select reason and provide details
5. Submit request

## Processing Time

- Auto-eligible: Instant
- Manual review: 24-48 hours

## Questions?

Email billing@yonamark.com
"""
    },
    "understanding-invoice": {
        "slug": "understanding-invoice",
        "title": "Understanding Your Invoice",
        "category": "billing",
        "content": """
# Understanding Your Invoice

## Invoice Components

### Base Fee
- Monthly subscription charge
- Based on your plan (Starter/Growth)

### Usage Charges
- Emails sent beyond plan limit
- AI processing fees
- Calculated monthly

### Taxes
- Applied based on your location
- Shown separately on invoice

## Payment

- Charged to card on file
- Receipt emailed automatically
- Available in Billing section

## Questions?

Email billing@yonamark.com
"""
    },
    "email-types": {
        "slug": "email-types",
        "title": "Email Types",
        "category": "campaigns",
        "content": """
# Email Types

## Cart Abandonment
Remind customers about items left in cart.
- Best timing: 1 hour, 24 hours
- Include: Product images, cart link

## Browse Abandonment
Re-engage shoppers who viewed products.
- Best timing: 30 minutes, 2 hours
- Include: Viewed products, recommendations

## Post-Purchase
Follow up after order confirmation.
- Best timing: Immediately, 7 days
- Include: Order details, review request

## Repeat Purchase
Encourage customers to buy again.
- Best timing: 30 days after purchase
- Include: Replenishment reminders

## Marketing
Promotional emails and announcements.
- Best timing: Varies by campaign
- Include: Offers, new products
"""
    },
    "campaign-settings": {
        "slug": "campaign-settings",
        "title": "Campaign Settings",
        "category": "campaigns",
        "content": """
# Campaign Settings

## Timing
Set when emails are sent:
- Immediate
- Delayed (hours/days)
- Specific time of day

## Audience
Choose who receives emails:
- All customers
- Specific segments
- Exclude certain groups

## Products
Select which products to include:
- All products
- Specific collections
- Individual products

## Templates
Customize email appearance:
- Subject line
- Email body
- Call-to-action
- Branding

## Testing
Always test before launching:
- Send test email
- Check mobile view
- Verify links work
"""
    },
    "best-practices": {
        "slug": "best-practices",
        "title": "Best Practices",
        "category": "campaigns",
        "content": """
# Best Practices

## Subject Lines
- Keep under 50 characters
- Use personalization
- Create urgency
- Avoid spam words

## Email Content
- Clear, concise message
- Single call-to-action
- Mobile-friendly design
- Professional images

## Timing
- Test different send times
- Consider time zones
- Avoid weekends for B2B
- Follow up appropriately

## Compliance
- Include unsubscribe link
- Honor opt-outs promptly
- Use accurate from name
- Include physical address

## Testing
- A/B test subject lines
- Test different content
- Monitor open rates
- Track conversions
"""
    },
    "common-issues": {
        "slug": "common-issues",
        "title": "Common Issues",
        "category": "troubleshooting",
        "content": """
# Common Issues

## Emails Not Sending
- Check campaign is active
- Verify audience selection
- Check email limits
- Review error logs

## Low Open Rates
- Improve subject lines
- Check sender reputation
- Test send times
- Segment your audience

## Shopify Sync Issues
- Check API permissions
- Reconnect store
- Clear cache
- Contact support

## Billing Questions
- Review invoice details
- Check payment method
- Verify plan limits
- Email billing@yonamark.com

## Still Need Help?

Contact support@yonamark.com
"""
    },
    "email-deliverability": {
        "slug": "email-deliverability",
        "title": "Email Deliverability",
        "category": "troubleshooting",
        "content": """
# Email Deliverability

## Best Practices
- Use recognizable sender name
- Maintain clean email list
- Avoid spam trigger words
- Send consistently

## Authentication
Yona AI handles:
- SPF records
- DKIM signing
- DMARC policy

## Monitoring
Track these metrics:
- Delivery rate
- Bounce rate
- Spam complaints
- Reputation score

## Issues?
If emails are going to spam:
1. Check content for spam words
2. Verify sender reputation
3. Review engagement rates
4. Contact support@yonamark.com
"""
    },
    "shopify-integration": {
        "slug": "shopify-integration",
        "title": "Shopify Integration",
        "category": "troubleshooting",
        "content": """
# Shopify Integration

## Data Sync
Yona AI syncs:
- Products
- Orders
- Customers
- Inventory

## Permissions
Required permissions:
- Read products
- Read orders
- Read customers
- Write marketing events

## Troubleshooting

### Sync Issues
1. Check connection status
2. Reauthorize if needed
3. Wait for next sync (hourly)

### Product Not Showing
1. Check product is active
2. Verify inventory > 0
3. Wait for sync

### Order Tracking
- Real-time for new orders
- Historical data on install

## Questions?

Contact support@yonamark.com
"""
    }
}


@router.get("/categories", response_model=List[HelpCategory])
async def get_help_categories():
    """Get all help categories with article listings."""
    return HELP_CATEGORIES


@router.get("/articles/{slug}", response_model=HelpArticle)
async def get_help_article(slug: str):
    """Get a specific help article by slug."""
    if slug not in HELP_ARTICLES:
        raise HTTPException(status_code=404, detail="Article not found")
    
    article = HELP_ARTICLES[slug]
    return HelpArticle(
        slug=article["slug"],
        title=article["title"],
        content=article["content"],
        category=article["category"]
    )


@router.get("/articles", response_model=List[dict])
async def list_all_articles():
    """List all help articles."""
    return [
        {"slug": slug, "title": article["title"], "category": article["category"]}
        for slug, article in HELP_ARTICLES.items()
    ]


@router.post("/contact")
async def contact_support(request: ContactSupportRequest):
    """
    Contact support via email.
    
    This endpoint generates a mailto: link that the frontend can use
    to open the user's email client with a pre-filled message.
    """
    # Determine support email based on request
    if request.store_id:
        # Merchant support
        support_email = "support@yonamark.com"
    else:
        # General support
        support_email = "support@yonamark.com"
    
    # Generate mailto link
    subject = f"[Yona AI Support] {request.subject}"
    body = f"""Name: {request.name}
Email: {request.email}
Store ID: {request.store_id or 'N/A'}

Message:
{request.message}
"""
    
    import urllib.parse
    mailto_link = f"mailto:{support_email}?subject={urllib.parse.quote(subject)}&body={urllib.parse.quote(body)}"
    
    return {
        "status": "success",
        "support_email": support_email,
        "mailto_link": mailto_link,
        "message": "Please use the mailto link to send your email, or email us directly at support@yonamark.com"
    }


@router.get("/support-emails")
async def get_support_emails():
    """Get support email addresses."""
    return {
        "merchant_support": "support@yonamark.com",
        "billing_inquiries": "billing@yonamark.com",
        "technical_issues": "tech@yonamark.com"
    }