"""
直接测试 SubscriptionSyncService，不依赖 HTTP 服务
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import asyncio
from datetime import datetime, timezone, timedelta
from sqlalchemy.orm import Session

from app.db import engine
from app.models.billing import Subscription
from app.models.store_sqlalchemy import Store
from app.services.subscription_sync_service import SubscriptionSyncService


async def test_sync_service():
    """直接测试 sync_from_shopify 函数"""
    
    with Session(engine) as session:
        # 查找测试商店
        store = session.query(Store).filter(
            (Store.domain == "yona-prod.myshopify.com") | 
            (Store.myshopify_domain == "yona-prod.myshopify.com")
        ).first()
        
        if not store:
            print("❌ Store not found")
            return
        
        # 查找订阅
        subscription = session.query(Subscription).filter(
            Subscription.store_id == store.id
        ).order_by(Subscription.created_at.desc()).first()
        
        if not subscription:
            print("❌ No subscription found")
            return
        
        print("=" * 60)
        print("测试前状态")
        print("=" * 60)
        print(f"Subscription ID: {subscription.id}")
        print(f"Status: {subscription.status}")
        print(f"Current Period Start: {subscription.current_period_start}")
        print(f"Current Period End: {subscription.current_period_end}")
        print(f"Updated At: {subscription.updated_at}")
        
        # 保存原始值
        original_start = subscription.current_period_start
        original_end = subscription.current_period_end
        original_updated_at = subscription.updated_at
        
        # 构造新的 period dates（模拟套餐切换后的新周期）
        new_period_end = datetime.now(timezone.utc) + timedelta(days=30)
        new_period_start = new_period_end - timedelta(days=30)
        
        print("\n" + "=" * 60)
        print("构造 Shopify 数据")
        print("=" * 60)
        print(f"New Period Start: {new_period_start}")
        print(f"New Period End: {new_period_end}")
        
        # 构造 shopify_data（模拟 webhook payload）
        shopify_data = {
            "id": subscription.shopify_subscription_id,
            "status": "active",  # 状态不变，模拟套餐切换
            "name": "Starter",
            "updated_at": datetime.now(timezone.utc).isoformat(),  # 更新的时间戳
            "current_period_start": new_period_start.isoformat(),
            "current_period_end": new_period_end.isoformat()
        }
        
        print(f"\nShopify Data: {shopify_data}")
        
        # 调用 sync_from_shopify
        print("\n" + "=" * 60)
        print("调用 SubscriptionSyncService.sync_from_shopify()")
        print("=" * 60)
        
        result = await SubscriptionSyncService.sync_from_shopify(
            subscription=subscription,
            shopify_data=shopify_data,
            source="test"
        )
        
        print(f"\nSync Result: {result}")
        
        # 提交更改
        session.commit()
        
        print("\n" + "=" * 60)
        print("测试后状态")
        print("=" * 60)
        print(f"Status: {subscription.status}")
        print(f"Current Period Start: {subscription.current_period_start}")
        print(f"Current Period End: {subscription.current_period_end}")
        print(f"Updated At: {subscription.updated_at}")
        
        # 验证结果
        print("\n" + "=" * 60)
        print("验证结果")
        print("=" * 60)
        
        if result:
            print("✅ Sync returned True (changes made)")
        else:
            print("❌ Sync returned False (no changes)")
        
        # 检查 period dates 是否更新
        start_changed = subscription.current_period_start != original_start
        end_changed = subscription.current_period_end != original_end
        
        if start_changed:
            print(f"✅ current_period_start updated: {original_start} -> {subscription.current_period_start}")
        else:
            print(f"❌ current_period_start NOT changed: {subscription.current_period_start}")
        
        if end_changed:
            print(f"✅ current_period_end updated: {original_end} -> {subscription.current_period_end}")
        else:
            print(f"❌ current_period_end NOT changed: {subscription.current_period_end}")
        
        # 恢复原始数据
        print("\n" + "=" * 60)
        print("恢复原始数据")
        print("=" * 60)
        subscription.current_period_start = original_start
        subscription.current_period_end = original_end
        subscription.updated_at = original_updated_at
        session.commit()
        print("✅ Original data restored")


if __name__ == "__main__":
    asyncio.run(test_sync_service())
