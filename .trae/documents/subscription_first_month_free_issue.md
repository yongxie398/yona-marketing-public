# 问题分析：切换到 Starter 计划但显示还有 27 天剩余

## 问题描述
用户反馈：商店已经切换到 Starter 计划，但界面上显示 "27 days remaining in your free trial"。

商店 ID: `c0bd2655-f86e-4441-bf59-a7080e72f3e5`

## 数据库查询结果

### 订阅信息
```json
{
  "id": "fd8efe0a-3564-4112-9f01-da7331c91aee",
  "store_id": "c0bd2655-f86e-4441-bf59-a7080e72f3e5",
  "plan_id": "4961ace7-8048-49ee-96ef-5255e721e69c",
  "status": "active",
  "current_period_start": "2026-04-11T17:18:21.907Z",
  "current_period_end": "2026-05-11T17:18:21.907Z",
  "cancelled_at": "2026-04-14T12:43:08.385Z",
  "created_at": "2026-04-11T09:18:21.944Z",
  "updated_at": "2026-04-15T08:20:12.268Z",
  "pause_start": "2026-04-14T12:43:04.947Z",
  "pause_end": "2026-04-14T12:43:04.947Z"
}
```

### 计划信息 (Starter)
```json
{
  "id": "4961ace7-8048-49ee-96ef-5255e721e69c",
  "name": "Starter",
  "slug": "starter",
  "first_month_free": true,
  "has_free_tier": true,
  "free_tier_amount": "200.00"
}
```

## 问题根因分析

### 计算逻辑
当前代码计算 "首月免费剩余天数" 的逻辑在 [billing.py:242-245](file:///e:/workspaces/ai_revenue_agent/yona-marketing/backend/app/api/v1/endpoints/billing.py#L242-L245) 和 [attribution_service.py:508-511](file:///e:/workspaces/ai_revenue_agent/yona-marketing/backend/app/services/attribution_service.py#L508-L511)：

```python
if first_month_free and subscription_started:
    days_since_subscription = (datetime.now(timezone.utc) - subscription_started).days
    is_first_month_free = days_since_subscription <= 30
    days_remaining = max(0, 30 - days_since_subscription)
```

### 问题原因
1. **订阅创建时间**: `created_at: "2026-04-11T09:18:21.944Z"`
2. **当前日期**: `2026-04-15` (今天)
3. **计算**: 从 4月11日 到 4月15日 = 4天
4. **剩余天数**: 30 - 4 = **26天** (界面上显示27天，可能是时区或计算精度问题)

### 核心问题
用户说"切换到 Starter 计划"，但从数据来看：
- 订阅创建于 2026-04-11
- 今天是 2026-04-15
- 所以显示还有 26-27 天剩余是**符合当前代码逻辑的**

**真正的问题是**：
用户期望的是"切换计划后重新开始计算首月免费期"，但当前代码使用 `subscription.created_at`（订阅创建时间）来计算，而不是使用"切换到 Starter 计划的时间"。

### 发现的代码问题

在 `create_subscription` 方法（[billing_service.py:140-148](file:///e:/workspaces/ai_revenue_agent/yona-marketing/backend/app/services/billing_service.py#L140-L148)）中，当用户切换计划时：

```python
if existing:
    # Update existing subscription
    existing.plan_id = plan_id
    existing.status = "pending"
    existing.updated_at = datetime.now(timezone.utc)
    existing.current_period_start = datetime.now(timezone.utc)  # ✅ 更新为当前时间
    existing.current_period_end = datetime.now(timezone.utc) + timedelta(days=30)
    # ❌ 但 created_at 没有被更新！
```

而首月免费的计算使用的是 `subscription.created_at`：
```python
# attribution_service.py:479
SELECT p.slug, p.first_month_free, sub.created_at  -- 使用 created_at
```

## 修复方案（已采纳方案 1）

### 方案 1：修改首月免费计算逻辑 ✅
使用 `current_period_start` 而不是 `created_at` 来计算首月免费期。因为当用户切换计划时，`current_period_start` 会被重置为当前时间。

**修改文件**：
1. [app/services/attribution_service.py](file:///e:/workspaces/ai_revenue_agent/yona-marketing/backend/app/services/attribution_service.py)
   - `get_first_month_free_status` 方法 (第 457-522 行)
   - 主查询逻辑 (第 125-155 行)

2. [app/api/v1/endpoints/billing.py](file:///e:/workspaces/ai_revenue_agent/yona-marketing/backend/app/api/v1/endpoints/billing.py)
   - `get_billing_dashboard` 方法 (第 230-245 行)
   - `get_subscription_status` 方法 (第 508-517 行)

**具体修改**：
- 将查询中的 `sub.created_at` 改为 `sub.current_period_start`
- 保持其他逻辑不变

### 方案 2：更新 created_at（未采纳）
在切换计划时也更新 `created_at` 字段，但这可能会影响其他依赖 `created_at` 的逻辑。

### 方案 3：澄清产品逻辑（未采纳）
如果产品定义就是"从订阅创建开始计算首月免费"，则需要向用户澄清。

## 实施计划

1. **修改 attribution_service.py**
   - 修改 `get_first_month_free_status` 方法中的 SQL 查询，使用 `current_period_start` 替代 `created_at`
   - 修改主查询逻辑中的 `subscription_started` 获取方式

2. **修改 billing.py**
   - 修改 `get_billing_dashboard` 方法中的 `subscription_started` 获取逻辑
   - 修改 `get_subscription_status` 方法中的同样逻辑

3. **验证修复**
   - 重新查询该商店的首月免费状态
   - 确认显示正确

## 相关代码文件

1. [app/services/attribution_service.py:457-522](file:///e:/workspaces/ai_revenue_agent/yona-marketing/backend/app/services/attribution_service.py#L457-L522) - `get_first_month_free_status`
2. [app/services/attribution_service.py:125-155](file:///e:/workspaces/ai_revenue_agent/yona-marketing/backend/app/services/attribution_service.py#L125-L155) - 主查询逻辑
3. [app/api/v1/endpoints/billing.py:230-245](file:///e:/workspaces/ai_revenue_agent/yona-marketing/backend/app/api/v1/endpoints/billing.py#L230-L245) - `get_billing_dashboard`
4. [app/api/v1/endpoints/billing.py:508-517](file:///e:/workspaces/ai_revenue_agent/yona-marketing/backend/app/api/v1/endpoints/billing.py#L508-L517) - `get_subscription_status`
5. [app/services/billing_service.py:140-148](file:///e:/workspaces/ai_revenue_agent/yona-marketing/backend/app/services/billing_service.py#L140-L148) - `create_subscription` (计划切换逻辑)
