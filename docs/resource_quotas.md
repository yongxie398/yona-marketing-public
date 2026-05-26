# Resource Quotas System

## Overview

The resource quotas system in Yona Marketing allows administrators to define limits on resource usage for different subscription plans. This ensures fair usage and enables tiered pricing models.

## How It Works

### 1. Plans
Each subscription plan has associated metadata that defines the plan:
- **Plan ID**: Unique identifier for the plan (e.g., "starter", "professional", "enterprise")
- **Name**: Human-readable name of the plan
- **Description**: Detailed description of the plan
- **Price**: Cost of the plan
- **Billing Cycle**: How often the plan is billed (monthly, yearly)
- **Is Active**: Whether the plan is currently available

### 2. Plan Quotas
Each subscription plan has associated quotas that define resource limits:
- **Plan ID**: Identifier for the subscription plan (links to the Plan table)
- **Metric**: Resource type being limited (e.g., "users", "contacts", "messages")
- **Limit**: Maximum allowed usage for the metric
- **Description**: Human-readable description of the quota

### 3. Usage Tracking
Resource usage is tracked through the BillingUsage model:
- Each resource consumption is recorded as a usage event
- Usage is aggregated by tenant and metric
- Real-time quota checking is performed before resource allocation

### 4. Quota Enforcement
Before creating new resources, the system checks:
1. What plan the tenant is on
2. What quotas are defined for that plan
3. Current usage against those quotas
4. Whether there's sufficient quota available

## Default Plans and Quotas

### Starter Plan ($29/month)
- Users: 5
- Contacts: 1,000
- Campaigns per month: 10
- Messages per month: 10,000
- AI generations per month: 1,000

### Professional Plan ($99/month)
- Users: 20
- Contacts: 10,000
- Campaigns per month: 100
- Messages per month: 100,000
- AI generations per month: 10,000

### Enterprise Plan ($299/month)
- Users: 100
- Contacts: 100,000
- Campaigns per month: 1,000
- Messages per month: 1,000,000
- AI generations per month: 100,000

## Implementation

### Database Models
1. `Plan` - Defines subscription plans
2. `PlanQuota` - Defines quotas for each plan
3. `BillingUsage` - Tracks actual resource consumption
4. `Tenant` - Links to plan via `plan_id`

### Service Methods
1. `get_plan(plan_id)` - Get plan details
2. `list_plans()` - List all active plans
3. `get_plan_quota(plan_id, metric)` - Get quota limit for a plan
4. `get_tenant_usage(tenant_id, metric)` - Get current usage for a tenant
5. `check_quota_available(tenant_id, metric, additional_amount)` - Check if quota is available

## Usage Examples

```python
# Get plan details
plan = db_service.get_plan("professional")
print(f"Professional plan costs ${plan['price']} per {plan['billing_cycle']}")

# List all available plans
plans = db_service.list_plans()
for plan in plans:
    print(f"{plan['name']}: ${plan['price']}/{plan['billing_cycle']}")

# Check if tenant can create another user
if db_service.check_quota_available(tenant_id, "users", 1):
    # Create user
    create_user(tenant_id)
else:
    # Return quota exceeded error
    raise QuotaExceededError("User quota exceeded")

# Record resource usage
record_billing_usage(tenant_id, "ai_generations", 1)
```

## Extending the System

To add new resource types:
1. Add new metric definitions to plan quotas
2. Implement usage tracking in relevant services
3. Add quota checks before resource creation
4. Update documentation and admin interfaces

## Benefits

1. **Fair Usage**: Prevents abuse of shared resources
2. **Revenue Protection**: Ensures paid plans provide appropriate value
3. **Scalability**: Enables tiered pricing models
4. **Transparency**: Clear communication of resource limits to customers