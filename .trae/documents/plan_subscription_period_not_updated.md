# Plan: 切换套餐后 current_period_start 和 current_period_end 未更新问题

## 问题描述

用户在切换套餐（从 Growth 到 Starter）后，数据库中的 `current_period_start` 和 `current_period_end` 字段没有更新，但 Shopify 已经显示新的计费周期（Next charge is on 15 May 2026）。

### 切换前数据
```
current_period_start: 2026-04-12 01:18:21.907081+08
current_period_end: 2026-05-12 01:18:21.907081+08
```

### 切换后数据
```
current_period_start: 2026-04-12 01:18:21.907081+08  (未变化)
current_period_end: 2026-05-12 01:18:21.907081+08    (未变化)
```

### Shopify 显示
- Next charge is on 15 May 2026
- 说明 Shopify 已经更新了计费周期

## 根因分析

### 1. 代码流程分析

当用户切换套餐时，流程如下：

1. **billing_service.py:update_subscription_plan()** (line 211-347)
   - 对于降级操作，使用 `replacement_behavior="APPLY_ON_NEXT_BILLING_CYCLE"`
   - 只设置 `pending_downgrade = True`，不立即更新套餐
   - 等待 Shopify webhook 回调确认

2. **shopify_webhooks.py:handle_subscription_update()** (line 99-262)
   - 处理 Shopify 的 `APP_SUBSCRIPTIONS_UPDATE` webhook
   - 调用 `SubscriptionSyncService.sync_from_shopify()` 同步状态

3. **subscription_sync_service.py:sync_from_shopify()** (line 22-95)
   - 这是核心问题所在！
   - **问题1**: Idempotency check (line 71-73) 在状态相同时直接返回
   - **问题2**: Status transition 处理逻辑不完整

### 2. 核心问题定位

#### 问题 1: Status 相同时直接跳过

在 `subscription_sync_service.py` line 71-73:
```python
if old_status == new_status:
    logger.info(f"[SYNC] No status change ({old_status}), skipping")
    return False
```

**问题**: 当套餐切换时，状态保持 `active` 不变，这里会直接返回 `False`，导致后续的 `_handle_status_transition` 根本不会执行，period dates 也就不会被更新。

#### 问题 2: Status Transition 逻辑不完整

在 `subscription_sync_service.py` line 97-180 的 `_handle_status_transition` 方法中：

```python
# 只处理以下状态转换：
# 1. paused -> active (RESUME) - 更新 period dates
# 2. pending -> active (NEW SUBSCRIPTION) - 更新 period dates  
# 3. pausing -> paused (PAUSE)
# 4. active -> cancelled (CANCELLATION)
```

**缺失**: 没有处理 `active -> active` 的套餐切换场景！

当用户切换套餐时：
- 状态保持 `active` 不变
- 但 `current_period_start` 和 `current_period_end` 应该更新

### 3. 数据验证

从用户提供的数据可以看到：
- `shopify_subscription_id` 从 `35951739168` 变为 `35954589984`（已更新）
- `shopify_line_item_id` 已更新
- `plan_id` 已更新（从 Growth 变为 Starter）
- 但 `current_period_start/end` 没有更新

这说明：
1. Shopify 回调已经处理
2. 套餐 ID 已经更新
3. 但计费周期字段没有被更新

## 解决方案：State-Lock Pattern

根据用户要求，所有涉及确认的计费场景都应该使用统一的 State-Lock 模式。核心原则是：

1. **统一 Sync Service**: `SubscriptionSyncService.sync_from_shopify()` 是唯一的同步入口
2. **Idempotency**: 通过 `updated_at` 时间戳防止重复处理
3. **Callback 和 Webhook 都调用同一个函数**
4. **无论状态是否变化，都要更新 period dates**

### 修改点 1: subscription_sync_service.py

**核心修改**: 移除 "status 相同就跳过" 的逻辑，改为：
1. 如果 status 变化，处理状态转换逻辑
2. **无论 status 是否变化，都更新 period dates**（如果 Shopify 提供了新值）

```python
# 修改前 (line 71-73):
if old_status == new_status:
    logger.info(f"[SYNC] No status change ({old_status}), skipping")
    return False

# 修改后:
# 1. 如果 status 变化，处理状态转换
if old_status != new_status:
    changes_made = SubscriptionSyncService._handle_status_transition(...)
else:
    changes_made = False

# 2. 无论 status 是否变化，都更新 period dates
if shopify_data.get('current_period_start') or shopify_data.get('current_period_end'):
    # 更新 period dates
    changes_made = True
```

### 修改点 2: shopify_webhooks.py

确保 webhook 处理时：
1. 调用 `sync_from_shopify()` 同步状态
2. 如果 sync 返回 False（可能因为时间戳问题），**仍然尝试更新 period dates**

### 修改点 3: billing.py callback

确保 callback 处理 `switch_to_starter` 时：
1. 调用 `sync_from_shopify()` 同步状态
2. **更新 period dates**

## 实施步骤

1. **修改 `subscription_sync_service.py`**
   - 移除 line 71-73 "status 相同就跳过" 的逻辑
   - 添加逻辑：无论 status 是否变化，都更新 period dates
   - 修改 `_handle_status_transition`，确保它处理所有状态转换

2. **修改 `shopify_webhooks.py`**
   - 确保 webhook 处理时，即使 sync 返回 False，也尝试更新 period dates

3. **修改 `billing.py`**
   - 确保 callback 处理 `switch_to_starter` 时更新 period dates

4. **添加日志**
   - 在关键位置添加日志，便于后续排查问题

5. **测试验证**
   - 测试套餐切换场景
   - 验证 `current_period_start` 和 `current_period_end` 是否正确更新
