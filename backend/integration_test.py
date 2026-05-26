#!/usr/bin/env python3
"""
Yona Marketing Integration Test
验证PRD兼容系统的端到端数据流
"""

import sys
import os
import asyncio
from datetime import datetime

# 添加应用路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

def test_system_components():
    """测试系统组件完整性"""
    print("🔍 测试系统组件完整性")
    
    try:
        # 1. 测试配置加载
        from app.core.config import settings
        print("✅ 配置系统: 加载成功")
        print(f"   项目名称: {settings.PROJECT_NAME}")
        print(f"   数据库URL: {settings.DATABASE_URL}")
        
        # 2. 测试数据库连接
        from app.db import engine
        from sqlalchemy import text
        
        with engine.connect() as conn:
            # 测试连接
            result = conn.execute(text("SELECT version()"))
            version = result.fetchone()[0]
            print("✅ 数据库连接: 成功")
            print(f"   数据库版本: {version}")
            
            # 检查PRD表结构
            result = conn.execute(text("""
                SELECT table_name FROM information_schema.tables 
                WHERE table_schema = 'public' AND table_type = 'BASE TABLE'
                ORDER BY table_name
            """))
            tables = [row[0] for row in result.fetchall()]
            
            prd_tables = {
                'tenants', 'stores', 'customers', 'products', 'orders',
                'events', 'ai_contexts', 'ai_decisions', 'fatigue_state',
                'messages', 'revenue_attributions', 'content_templates',
                'ai_generations', 'store_metrics_daily',
                'billing_events', 'variants'
            }
            
            found_tables = set(tables) & prd_tables
            missing_tables = prd_tables - found_tables
            
            print(f"✅ PRD表结构: 找到 {len(found_tables)}/{len(prd_tables)} 个表")
            if missing_tables:
                print(f"⚠️  缺失的表: {missing_tables}")
        
        # 3. 测试模型导入
        from app.models import (
            Tenant, Store, Customer, Product, Order, Event,
            AIContext, AIDecision, FatigueState, Message
        )
        print("✅ 数据模型: 导入成功")
        
        # 4. 测试服务层
        from app.services.database_service import DatabaseService
        print("✅ 数据库服务: 导入成功")
        
        # 5. 测试API端点
        from app.api.api_v1.endpoints.admin import router
        endpoints = [route.path for route in router.routes]
        print(f"✅ API端点: 找到 {len(endpoints)} 个端点")
        
        return True
        
    except Exception as e:
        print(f"❌ 系统组件测试失败: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_data_models():
    """测试数据模型完整性"""
    print("\n🔍 测试数据模型完整性")
    
    try:
        # 导入所有模型类
        from app.models.multitenancy import TenantCreate, StoreCreate
        from app.models.customer import CustomerCreate
        from app.models.event import EventCreate
        from app.models.ai_engine import AIContextCreate, AIDecisionCreate, FatigueStateCreate
        from app.models.communication import MessageCreate
        
        # 测试模型创建
        test_tenant = TenantCreate(
            name="测试租户",
            plan="premium", 
            status="active"
        )
        
        test_store = StoreCreate(
            tenant_id="00000000-0000-0000-0000-000000000000",  # 虚拟ID
            platform="shopify",
            platform_store_id="test_123",
            domain="test.shopify.com",
            currency="USD",
            brand_tone="专业",
            status="active"
        )
        
        test_customer = CustomerCreate(
            store_id="00000000-0000-0000-0000-000000000000",  # 虚拟ID
            external_customer_id="customer_123",
            email="test@example.com",
            first_name="张",
            last_name="三",
            marketing_opt_in=True
        )
        
        print("✅ 数据模型: 创建测试对象成功")
        print(f"   租户: {test_tenant.name}")
        print(f"   商店: {test_store.domain}")
        print(f"   客户: {test_customer.first_name} {test_customer.last_name}")
        
        return True
        
    except Exception as e:
        print(f"❌ 数据模型测试失败: {e}")
        return False


async def test_database_operations():
    """测试数据库操作"""
    print("\n🔍 测试数据库操作")
    
    try:
        from app.services.database_service import DatabaseService
        
        # 测试健康检查
        health = await DatabaseService.health_check()
        print("✅ 数据库健康检查: 成功")
        print(f"   状态: {health}")
        
        # 测试表计数
        table_counts = await DatabaseService.get_table_counts()
        print("✅ 表计数: 成功")
        print(f"   找到 {len(table_counts)} 个表")
        
        return True
        
    except Exception as e:
        print(f"❌ 数据库操作测试失败: {e}")
        return False


async def main():
    """主测试函数"""
    print("🚀 Yona Marketing 集成测试")
    print("=" * 60)
    
    test_results = []
    
    # 运行测试
    test_results.append(("系统组件", test_system_components()))
    test_results.append(("数据模型", test_data_models()))
    test_results.append(("数据库操作", await test_database_operations()))
    
    # 输出结果
    print("\n" + "=" * 60)
    print("📊 集成测试结果")
    print("=" * 60)
    
    passed = sum(1 for _, result in test_results if result)
    total = len(test_results)
    
    for test_name, result in test_results:
        status = "✅ 通过" if result else "❌ 失败"
        print(f"{test_name:<15} {status}")
    
    print(f"\n总体结果: {passed}/{total} 项测试通过")
    
    if passed == total:
        print("\n🎉 集成测试全部通过！")
        print("系统已准备好进行端到端测试和部署。")
        return True
    else:
        print(f"\n⚠️  {total - passed} 项测试失败。")
        print("请解决相关问题后再继续。")
        return False


if __name__ == "__main__":
    try:
        result = asyncio.run(main())
        sys.exit(0 if result else 1)
    except KeyboardInterrupt:
        print("\n测试被用户中断")
        sys.exit(1)
    except Exception as e:
        print(f"\n意外错误: {e}")
        sys.exit(1)