"""
测试脚本：验证套餐切换后 current_period_start/end 更新

使用方法:
1. 查询当前状态: python test_subscription_period_update.py query
2. 测试 webhook: python test_subscription_period_update.py webhook
3. 验证结果: python test_subscription_period_update.py verify
4. 恢复数据: python test_subscription_period_update.py cleanup
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sqlalchemy.orm import Session
from datetime import datetime, timezone, timedelta
import requests
import json

# 测试配置
TEST_STORE_DOMAIN = "yona-prod.myshopify.com"  # 根据实际测试商店修改
TEST_SUBSCRIPTION_ID = "fd8efe0a-3564-4112-9f01-da7331c91aee"  # 根据实际订阅修改


def query_subscription():
    """查询当前订阅状态"""
    from app.db import engine
    from app.models.billing import Subscription
    from app.models.store_sqlalchemy import Store
    
    with Session(engine) as session:
        store = session.query(Store).filter(
            (Store.domain == TEST_STORE_DOMAIN) | (Store.myshopify_domain == TEST_STORE_DOMAIN)
        ).first()
        
        if not store:
            print(f"❌ Store not found: {TEST_STORE_DOMAIN}")
            return None
        
        subscription = session.query(Subscription).filter(
            Subscription.store_id == store.id
        ).order_by(Subscription.created_at.desc()).first()
        
        if not subscription:
            print(f"❌ No subscription found for store: {store.id}")
            return None
        
        print("=" * 60)
        print("当前订阅状态")
        print("=" * 60)
        print(f"Store ID: {store.id}")
        print(f"Store Domain: {store.domain}")
        print(f"Subscription ID: {subscription.id}")
        print(f"Plan ID: {subscription.plan_id}")
        print(f"Status: {subscription.status}")
        print(f"Current Period Start: {subscription.current_period_start}")
        print(f"Current Period End: {subscription.current_period_end}")
        print(f"Shopify Subscription ID: {subscription.shopify_subscription_id}")
        print(f"Updated At: {subscription.updated_at}")
        print("=" * 60)
        
        return {
            "store_id": str(store.id),
            "subscription_id": str(subscription.id),
            "plan_id": str(subscription.plan_id),
            "status": subscription.status,
            "current_period_start": subscription.current_period_start,
            "current_period_end": subscription.current_period_end,
            "shopify_subscription_id": subscription.shopify_subscription_id,
            "updated_at": subscription.updated_at
        }


def test_webhook():
    """测试 Webhook 处理"""
    # 首先查询当前状态
    current = query_subscription()
    if not current:
        return
    
    # 构造新的 period dates（模拟套餐切换后的新周期）
    new_period_end = datetime.now(timezone.utc) + timedelta(days=30)
    new_period_start = new_period_end - timedelta(days=30)
    
    # 构造 webhook payload
    payload = {
        "app_subscription": {
            "id": f"gid://shopify/AppSubscription/{current['shopify_subscription_id']}",
            "status": "active",  # 状态不变，模拟套餐切换
            "name": "Starter",
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "current_period_start": new_period_start.isoformat(),
            "current_period_end": new_period_end.isoformat()
        },
        "shop_domain": TEST_STORE_DOMAIN
    }
    
    print("\n" + "=" * 60)
    print("发送测试 Webhook")
    print("=" * 60)
    print(f"New Period Start: {new_period_start}")
    print(f"New Period End: {new_period_end}")
    print(f"Payload: {json.dumps(payload, indent=2, default=str)}")
    
    # 发送 webhook
    headers = {
        "X-Shopify-Topic": "app_subscriptions/update",
        "X-Shopify-Shop-Domain": TEST_STORE_DOMAIN,
        "Content-Type": "application/json"
    }
    
    try:
        response = requests.post(
            "http://localhost:8000/api/v1/billing/webhooks/shopify",
            json=payload,
            headers=headers,
            timeout=10
        )
        
        print(f"\nResponse Status: {response.status_code}")
        print(f"Response Body: {response.text}")
        
        if response.status_code == 200:
            print("\n✅ Webhook sent successfully!")
        else:
            print(f"\n❌ Webhook failed with status {response.status_code}")
            
    except Exception as e:
        print(f"\n❌ Error sending webhook: {e}")


def verify_update():
    """验证更新结果"""
    from app.db import engine
    from app.models.billing import Subscription
    from app.models.store_sqlalchemy import Store
    
    with Session(engine) as session:
        store = session.query(Store).filter(
            (Store.domain == TEST_STORE_DOMAIN) | (Store.myshopify_domain == TEST_STORE_DOMAIN)
        ).first()
        
        if not store:
            print(f"❌ Store not found: {TEST_STORE_DOMAIN}")
            return
        
        subscription = session.query(Subscription).filter(
            Subscription.store_id == store.id
        ).order_by(Subscription.created_at.desc()).first()
        
        if not subscription:
            print(f"❌ No subscription found")
            return
        
        print("\n" + "=" * 60)
        print("验证更新结果")
        print("=" * 60)
        print(f"Current Period Start: {subscription.current_period_start}")
        print(f"Current Period End: {subscription.current_period_end}")
        print(f"Updated At: {subscription.updated_at}")
        
        # 检查是否更新（与原始值 2026-04-12 比较）
        original_start = datetime(2026, 4, 12, 1, 18, 21, tzinfo=timezone.utc)
        
        if subscription.current_period_start and subscription.current_period_start != original_start:
            print("\n✅ current_period_start updated!")
        else:
            print("\n❌ current_period_start NOT updated!")
            
        if subscription.current_period_end:
            print("✅ current_period_end has value")
        else:
            print("❌ current_period_end is None!")


def cleanup():
    """恢复测试数据"""
    from app.db import engine
    from app.models.billing import Subscription
    from app.models.store_sqlalchemy import Store
    
    with Session(engine) as session:
        store = session.query(Store).filter(
            (Store.domain == TEST_STORE_DOMAIN) | (Store.myshopify_domain == TEST_STORE_DOMAIN)
        ).first()
        
        if not store:
            print(f"❌ Store not found: {TEST_STORE_DOMAIN}")
            return
        
        subscription = session.query(Subscription).filter(
            Subscription.store_id == store.id
        ).order_by(Subscription.created_at.desc()).first()
        
        if not subscription:
            print(f"❌ No subscription found")
            return
        
        # 保存当前值用于显示
        old_start = subscription.current_period_start
        old_end = subscription.current_period_end
        
        # 恢复原始值（根据用户提供的数据）
        subscription.current_period_start = datetime(2026, 4, 12, 1, 18, 21, tzinfo=timezone.utc)
        subscription.current_period_end = datetime(2026, 5, 12, 1, 18, 21, tzinfo=timezone.utc)
        
        session.commit()
        
        print("\n" + "=" * 60)
        print("恢复测试数据")
        print("=" * 60)
        print(f"Old Period Start: {old_start}")
        print(f"Old Period End: {old_end}")
        print(f"Restored Period Start: {subscription.current_period_start}")
        print(f"Restored Period End: {subscription.current_period_end}")
        print("\n✅ Test data restored!")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python test_subscription_period_update.py <command>")
        print("Commands:")
        print("  query   - 查询当前订阅状态")
        print("  webhook - 测试 webhook 处理")
        print("  verify  - 验证更新结果")
        print("  cleanup - 恢复测试数据")
        sys.exit(1)
    
    command = sys.argv[1]
    
    if command == "query":
        query_subscription()
    elif command == "webhook":
        test_webhook()
    elif command == "verify":
        verify_update()
    elif command == "cleanup":
        cleanup()
    else:
        print(f"Unknown command: {command}")
        sys.exit(1)
