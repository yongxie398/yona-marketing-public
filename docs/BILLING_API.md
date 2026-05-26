# Billing API Documentation

## Overview

The Billing API provides endpoints for managing subscriptions, calculating fees, and retrieving billing dashboard data for the Yona AI Revenue Agent.

**Important Note on Billing Estimates:** Due to Shopify API limitations, all billing amounts returned by this API are **estimates**. The actual amount charged by Shopify may differ due to proration, credits, and billing cycle adjustments. Merchants should always refer to their [Shopify Admin Billing Section](https://admin.shopify.com/settings/billing) for exact amounts.

---

## Base URL

```
/api/v1/billing
```

---

## Authentication

All billing endpoints require Shopify merchant authentication via session token:

```http
X-Shopify-Session-Token: {session_token}
```

---

## Endpoints

### 1. Get Billing Dashboard

Retrieve the billing dashboard data for a store.

```http
GET /api/v1/billing/stores/{store_id}/dashboard
```

#### Response

```json
{
  "plan": {
    "name": "Growth",
    "type": "growth",
    "price_monthly": 19.00,
    "revenue_share_percentage": 5.0,
    "first_month_free": false
  },
  "billing_period": {
    "first_month_free_active": false,
    "first_month_days_remaining": 0,
    "current_period_end": "2026-05-15T00:00:00Z"
  },
  "metrics": {
    "recovered_revenue": 1250.00,
    "billable_revenue": 1050.00,
    "estimated_fee": 52.50,
    "base_monthly_fee": 19.00,
    "net_revenue": 1197.50
  },
  "show_upgrade_banner": false,
  "subscription_status": "active",
  "subscription_status_details": null,
  "disclaimer": "Estimated charges based on current usage. Final invoice may differ based on plan changes, prorations, and billing cycle adjustments. View exact amounts in Shopify Admin.",
  "shopify_admin_url": "https://admin.shopify.com/store/example/settings/billing"
}
```

#### Response Fields

| Field | Type | Description |
|-------|------|-------------|
| `plan` | object | Current plan details |
| `plan.name` | string | Plan name (Starter/Growth) |
| `plan.type` | string | Plan slug (starter/growth) |
| `plan.price_monthly` | number | Monthly base fee |
| `plan.revenue_share_percentage` | number | Revenue share percentage |
| `plan.first_month_free` | boolean | Whether plan has first month free |
| `billing_period` | object | Current billing period details |
| `billing_period.first_month_free_active` | boolean | Whether first month free is active |
| `billing_period.first_month_days_remaining` | number | Days remaining in first month free |
| `billing_period.current_period_end` | string | ISO 8601 date of billing period end |
| `metrics` | object | Billing metrics |
| `metrics.recovered_revenue` | number | Total recovered revenue |
| `metrics.billable_revenue` | number | Revenue subject to fees |
| `metrics.estimated_fee` | number | **Estimated** usage fee |
| `metrics.base_monthly_fee` | number | **Estimated** base monthly fee |
| `metrics.net_revenue` | number | Net revenue after fees |
| `show_upgrade_banner` | boolean | Whether to show upgrade banner |
| `subscription_status` | string | active/paused/pending_cancellation/cancelled |
| `subscription_status_details` | object \| null | Additional status details |
| `disclaimer` | string | **Important:** Disclaimer about estimated amounts |
| `shopify_admin_url` | string | Link to Shopify Admin for exact amounts |

---

### 2. Get Journey-Based Billing

Retrieve billing data using the Journey-Based Billing Engine (V1).

```http
GET /api/v1/billing/stores/{store_id}/billing/journey
```

#### Response

```json
{
  "billing_cycle": {
    "anchor_date": "2026-04-15T00:00:00Z",
    "end_date": "2026-05-15T00:00:00Z",
    "total_amount": 71.50,
    "window_days": 30
  },
  "line_items": [
    {
      "label": "Growth - Estimated",
      "amount": 19.00,
      "type": "subscription_fee"
    },
    {
      "label": "Revenue Share (Usage) - Estimated",
      "amount": 52.50,
      "type": "usage_fee",
      "details": {
        "total": 52.50,
        "waived": 0.00,
        "is_first_month_free": false
      }
    }
  ],
  "total_amount": 71.50,
  "disclaimer": "Estimated charges based on current usage. Final invoice may differ based on plan changes, prorations, and billing cycle adjustments."
}
```

#### Response Fields

| Field | Type | Description |
|-------|------|-------------|
| `billing_cycle` | object | Billing cycle information |
| `billing_cycle.anchor_date` | string | Start of billing window (ISO 8601) |
| `billing_cycle.end_date` | string | End of billing period (ISO 8601) |
| `billing_cycle.total_amount` | number | **Estimated** total amount |
| `billing_cycle.window_days` | number | Number of days in billing window |
| `line_items` | array | Breakdown of charges |
| `line_items[].label` | string | Description of line item |
| `line_items[].amount` | number | **Estimated** amount |
| `line_items[].type` | string | Type: subscription_fee/usage_fee |
| `line_items[].details` | object | Additional details (for usage fees) |
| `total_amount` | number | **Estimated** total amount |
| `disclaimer` | string | **Important:** Disclaimer about estimated amounts |

---

### 3. List Available Plans

Retrieve all available subscription plans.

```http
GET /api/v1/billing/plans
```

#### Response

```json
[
  {
    "id": "uuid",
    "name": "Starter",
    "slug": "starter",
    "description": "Perfect for testing and small stores",
    "price_monthly": 0.00,
    "revenue_share_percentage": 8.0,
    "first_month_free": true,
    "is_recommended": true,
    "features": [
      "$0 / month",
      "First month completely free",
      "8% of recovered revenue after",
      "Best for testing value"
    ]
  },
  {
    "id": "uuid",
    "name": "Growth",
    "slug": "growth",
    "description": "For established stores with higher volume",
    "price_monthly": 19.00,
    "revenue_share_percentage": 5.0,
    "first_month_free": false,
    "is_recommended": false,
    "features": [
      "$19 / month",
      "5% of recovered revenue",
      "Save at $1,167+ recovered",
      "A/B testing & analytics"
    ]
  }
]
```

---

### 4. Get Store Subscription

Retrieve the current subscription for a store.

```http
GET /api/v1/billing/stores/{store_id}/subscription
```

#### Response

```json
{
  "has_subscription": true,
  "subscription_id": "uuid",
  "status": "active",
  "current_period_start": "2026-04-15T00:00:00Z",
  "current_period_end": "2026-05-15T00:00:00Z",
  "plan": {
    "id": "uuid",
    "name": "Growth",
    "slug": "growth",
    "price_monthly": 19.00,
    "revenue_share_percentage": 5.0,
    "first_month_free": false
  },
  "first_month_free_status": {
    "first_month_free": false,
    "days_remaining": 0,
    "plan": "growth",
    "subscription_started": "2026-04-15T00:00:00Z"
  }
}
```

---

### 5. Upgrade Plan

Upgrade from Starter to Growth plan.

```http
POST /api/v1/billing/stores/{store_id}/upgrade
```

#### Response

```json
{
  "status": "success",
  "action": "immediate",
  "message": "Upgrade to Growth plan initiated",
  "confirmation_url": "https://{shop}.myshopify.com/admin/charges/...",
  "is_upgrade": true,
  "new_plan": {
    "name": "Growth",
    "slug": "growth",
    "price_monthly": 19.00,
    "revenue_share_percentage": 5.0
  }
}
```

---

### 6. Downgrade Plan

Downgrade from Growth to Starter plan.

```http
POST /api/v1/billing/stores/{store_id}/downgrade
```

#### Response

```json
{
  "status": "success",
  "action": "scheduled",
  "message": "Downgrade to Starter plan scheduled for next billing cycle",
  "confirmation_url": "https://{shop}.myshopify.com/admin/charges/...",
  "scheduled_date": "2026-05-15T00:00:00Z",
  "is_downgrade": true,
  "new_plan": {
    "name": "Starter",
    "slug": "starter",
    "price_monthly": 0.00,
    "revenue_share_percentage": 8.0
  }
}
```

---

### 7. Get Pending Plan Change

Check for any pending scheduled plan changes.

```http
GET /api/v1/billing/stores/{store_id}/pending-plan-change
```

#### Response

```json
{
  "has_pending_change": true,
  "pending_change": {
    "type": "downgrade",
    "to_plan_name": "Starter",
    "effective_date": "2026-05-15T00:00:00Z",
    "days_remaining": 15
  }
}
```

---

### 8. Calculate Savings

Calculate projected savings between Starter and Growth plans.

```http
POST /api/v1/billing/calculate-savings
Content-Type: application/json

{
  "projected_recovery_amount": 2000.00
}
```

#### Response

```json
{
  "starter_cost": 144.00,
  "growth_cost": 119.00,
  "savings_amount": 25.00,
  "savings_percentage": 17.4,
  "recommendation": "growth",
  "break_even_amount": 1167.00
}
```

---

## Error Responses

All endpoints return consistent error responses:

```json
{
  "detail": "Error description"
}
```

### Common Error Codes

| Status Code | Description |
|-------------|-------------|
| 400 | Bad Request - Invalid parameters |
| 401 | Unauthorized - Invalid or missing session token |
| 404 | Not Found - Store or subscription not found |
| 409 | Conflict - Subscription already exists |
| 500 | Internal Server Error |

---

## Important Notes

### Billing Estimates

> **⚠️ IMPORTANT:** All billing amounts returned by this API are **estimates**.
>
> Due to Shopify API limitations, we cannot capture the exact billed amounts for cancelled or changed subscriptions. The actual amount charged by Shopify may differ from these estimates due to:
> - Proration on plan changes
> - Credits applied by Shopify
> - Billing cycle adjustments
> - Currency conversion
>
> **Always refer to your [Shopify Admin Billing Section](https://admin.shopify.com/settings/billing) for exact amounts.**

### Removed Features

The following features have been removed from the billing system:

| Feature | Reason | Alternative |
|---------|--------|-------------|
| Net Delta Adjustment | Cannot capture actual billed amounts from Shopify API | Check exact amounts in Shopify Admin |
| State-Lock Mechanism | Cannot query cancelled subscriptions via Shopify API | Simplified status management |
| Capture-over-Calculate | Shopify API limitation | Transparent Estimated Billing |

### First Month Free

- Only applies to **Starter plan**
- 30-day window from **initial subscription date**
- Original date **never changes** on plan switches
- Waives **usage fees only** (revenue share), not base subscription

---

## Changelog

### Version 2.0 (2026-04-21)
- Added `disclaimer` field to all billing responses
- Added `shopify_admin_url` for direct access to exact billing amounts
- Removed Net Delta Adjustment from calculations
- Updated documentation to reflect "Transparent Estimated Billing" strategy

### Version 1.0 (2026-03-06)
- Initial billing API release
- Support for Starter and Growth plans
- First month free logic
- Plan upgrade/downgrade functionality

---

## Support

For questions about the Billing API:
- **API Issues**: Contact Yona AI Revenue Agent support
- **Billing Amounts**: Check [Shopify Admin](https://admin.shopify.com/settings/billing) or contact Shopify Support
