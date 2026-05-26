# Plan: 测试套餐切换后 current_period_start/end 更新

## 测试目标

验证修改后的代码能正确处理套餐切换场景，确保 `current_period_start` 和 `current_period_end` 被正确更新。

## 测试环境

- 使用本地开发数据库（不模拟）
- 使用真实的 Shopify API（或记录真实的 Shopify 响应）
- 测试后恢复数据

## 测试步骤

### 步骤 1: 准备测试数据

1. **查找测试商店**
   - 在本地数据库中查找一个已安装应用的商店
   - 确保该商店有活跃的订阅

2. **记录当前状态**
   - 记录当前的 `current_period_start` 和 `current_period_end`
   - 记录当前的 `plan_id` 和 `status`
   - 记录当前的 `shopify_subscription_id`

### 步骤 2: 测试 Webhook 处理

1. **构造测试 Webhook Payload**
   - 模拟 Shopify 发送的 `APP_SUBSCRIPTIONS_UPDATE` webhook
   - Payload 包含新的 `current_period_start` 和 `current_period_end`
   - Status 保持 `active` 不变（模拟套餐切换场景）

2. **发送测试 Webhook**
   - 使用 curl 或 Python 脚本发送 webhook 到本地端点
   - 监控日志输出

3. **验证结果**
   - 检查数据库中的 `current_period_start` 和 `current_period_end` 是否更新
   - 检查日志中是否有 `[SYNC] Updating current_period_start/end` 的输出

### 步骤 3: 测试 Callback 处理

1. **模拟 Callback 场景**
   - 构造 `switch_to_starter` callback 请求
   - 包含新的 `current_period_start` 和 `current_period_end`

2. **发送测试请求**
   - 访问 callback URL 模拟用户确认后的回调

3. **验证结果**
   - 检查数据库中的 period dates 是否更新
   - 检查日志输出

### 步骤 4: 清理测试数据

1. **恢复原始数据**
   - 将 `current_period_start` 和 `current_period_end` 恢复为原始值
   - 将 `plan_id` 恢复为原始值

## 测试脚本

### 脚本 1: 查询当前订阅状态

```python
# test_query_subscription.py
from sqlalchemy.orm import Session
from app.db import engine
from app.models.billing import Subscription
from app.models.store_sqlalchemy import Store

with Session(engine) as session:
    # 查找测试商店
    store = session.query(Store).filter(Store.domain == "your-test-store.myshopify.com").first()
    if store:
        subscription = session.query(Subscription).filter(
            Subscription.store_id == store.id
        ).first()
        if subscription:
            print(f"Store ID: {store.id}")
            print(f"Subscription ID: {subscription.id}")
            print(f"Plan ID: {subscription.plan_id}")
            print(f"Status: {subscription.status}")
            print(f"Current Period Start: {subscription.current_period_start}")
            print(f"Current Period End: {subscription.current_period_end}")
            print(f"Shopify Subscription ID: {subscription.shopify_subscription_id}")
            print(f"Updated At: {subscription.updated_at}")
```

### 脚本 2: 测试 Webhook 处理

```python
# test_webhook.py
import requests
import json
from datetime import datetime, timezone

# 构造 webhook payload
payload = {
    "app_subscription": {
        "id": "gid://shopify/AppSubscription/35954589984",
        "status": "active",
        "name": "Starter",
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "current_period_start": "2026-04-15T00:00:00Z",
        "current_period_end": "2026-05-15T00:00:00Z"
    },
    "shop_domain": "your-test-store.myshopify.com"
}

# 发送 webhook
headers = {
    "X-Shopify-Topic": "app_subscriptions/update",
    "X-Shopify-Shop-Domain": "your-test-store.myshopify.com",
    "Content-Type": "application/json"
}

response = requests.post(
    "http://localhost:8000/api/v1/billing/webhooks/shopify",
    json=payload,
    headers=headers
)

print(f"Status: {response.status_code}")
print(f"Response: {response.json()}")
```

### 脚本 3: 验证更新结果

```python
# test_verify_update.py
from sqlalchemy.orm import Session
from app.db import engine
from app.models.billing import Subscription
from app.models.store_sqlalchemy import Store

with Session(engine) as session:
    store = session.query(Store).filter(Store.domain == "your-test-store.myshopify.com").first()
    if store:
        subscription = session.query(Subscription).filter(
            Subscription.store_id == store.id
        ).first()
        if subscription:
            print(f"Current Period Start: {subscription.current_period_start}")
            print(f"Current Period End: {subscription.current_period_end}")
            print(f"Expected Start: 2026-04-15 00:00:00+00:00")
            print(f"Expected End: 2026-05-15 00:00:00+00:00")
            
            # 验证
            if subscription.current_period_start and subscription.current_period_end:
                print("\n✅ Period dates updated successfully!")
            else:
                print("\n❌ Period dates not updated!")
```

### 脚本 4: 恢复测试数据

```python
# test_cleanup.py
from sqlalchemy.orm import Session
from app.db import engine
from app.models.billing import Subscription
from app.models.store_sqlalchemy import Store
from datetime import datetime, timezone

with Session(engine) as session:
    store = session.query(Store).filter(Store.domain == "your-test-store.myshopify.com").first()
    if store:
        subscription = session.query(Subscription).filter(
            Subscription.store_id == store.id
        ).first()
        if subscription:
            # 恢复原始值
            subscription.current_period_start = datetime(2026, 4, 12, 1, 18, 21, tzinfo=timezone.utc)
            subscription.current_period_end = datetime(2026, 5, 12, 1, 18, 21, tzinfo=timezone.utc)
            session.commit()
            print("✅ Test data restored!")
```

## 预期结果

### 成功场景

1. **Webhook 处理成功**
   - 日志显示: `[SYNC] No status change (active), but will check for period date updates`
   - 日志显示: `[SYNC] Updating current_period_start: ... -> ...`
   - 日志显示: `[SYNC] Updating current_period_end: ... -> ...`
   - 数据库中的 period dates 更新为新值

2. **Callback 处理成功**
   - 日志显示: `[CALLBACK] switch_to_starter: Sync result=True`
   - 数据库中的 period dates 更新为新值

### 失败场景

1. **Idempotency check 失败**
   - 日志显示: `[SYNC] Skipping - Shopify data (...) is not newer than local (...)`
   - 数据库中的 period dates 保持不变

2. **数据解析失败**
   - 日志显示: `[SYNC] Could not parse current_period_start: ...`
   - 数据库中的 period dates 保持不变

## 注意事项

1. **备份数据**: 测试前备份相关数据
2. **使用测试商店**: 不要在生产商店上测试
3. **检查日志**: 测试时密切关注日志输出
4. **恢复数据**: 测试完成后恢复原始数据
