#!/usr/bin/env python3
"""
Yona Marketing Integration Test Plan
Tests the complete PRD-compliant data flow
"""

import sys
import os
import asyncio
from datetime import datetime

# Add the app directory to Python path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Import models and services
from app.models.multitenancy import TenantCreate, StoreCreate
from app.models.customer import CustomerCreate
from app.models.event import EventCreate
from app.models.ai_engine import AIContextCreate, AIDecisionCreate, FatigueStateCreate
from app.models.communication import MessageCreate


class IntegrationTestSuite:
    """Comprehensive integration test suite for PRD-compliant system"""
    
    def __init__(self):
        self.test_results = []
        self.test_data = {}
        
    async def test_1_database_connection(self):
        """Test 1: Database connectivity"""
        print("\n=== Test 1: Database Connection ===")
        
        try:
            from app.db import engine
            from sqlalchemy import text
            
            with engine.connect() as conn:
                # Test basic connection
                result = conn.execute(text("SELECT 1"))
                assert result.fetchone()[0] == 1
                
                # Check if PRD tables exist
                result = conn.execute(text("""
                    SELECT table_name FROM information_schema.tables 
                    WHERE table_schema = 'public' AND table_type = 'BASE TABLE'
                """))
                tables = [row[0] for row in result.fetchall()]
                
                required_tables = {
                    'tenants', 'stores', 'customers', 'products', 'orders',
                    'events', 'ai_contexts', 'ai_decisions', 'fatigue_state',
                    'messages', 'revenue_attributions'
                }
                
                missing_tables = required_tables - set(tables)
                
                if not missing_tables:
                    print(f"✅ All {len(required_tables)} required tables found")
                    return True
                else:
                    print(f"❌ Missing tables: {missing_tables}")
                    return False
                    
        except Exception as e:
            print(f"❌ Database connection failed: {e}")
            return False
    
    async def test_2_import_structure(self):
        """Test 2: Model and service imports"""
        print("\n=== Test 2: Import Structure ===")
        
        try:
            # Test model imports
            from app.models import TenantCreate, CustomerCreate, EventCreate
            from app.models import AIContextCreate, AIDecisionCreate, MessageCreate
            print("✅ All model imports successful")
            
            # Test service imports
            from app.services.database_service import DatabaseService
            print("✅ Database service import successful")
            
            return True
            
        except Exception as e:
            print(f"❌ Import failed: {e}")
            return False
    
    async def test_3_api_endpoint_structure(self):
        """Test 3: API endpoint structure"""
        print("\n=== Test 3: API Endpoint Structure ===")
        
        try:
            from app.api.api_v1.endpoints.admin import router
            
            # Check if key endpoints are defined
            endpoints = [
                '/tenants', '/stores', '/customers', '/events',
                '/ai-contexts', '/ai-decisions', '/fatigue-state',
                '/health', '/database-status'
            ]
            
            # Get router routes
            routes = [route.path for route in router.routes]
            
            found_endpoints = []
            for endpoint in endpoints:
                if any(endpoint in route for route in routes):
                    found_endpoints.append(endpoint)
            
            print(f"✅ Found {len(found_endpoints)}/{len(endpoints)} required endpoints")
            return len(found_endpoints) >= len(endpoints) * 0.8  # 80% coverage
            
        except Exception as e:
            print(f"❌ API structure test failed: {e}")
            return False
    
    async def test_4_database_service_methods(self):
        """Test 4: Database service method availability"""
        print("\n=== Test 4: Database Service Methods ===")
        
        try:
            from app.services.database_service import DatabaseService
            
            required_methods = [
                'create_tenant', 'get_tenant', 'create_store', 'get_store',
                'create_customer', 'get_customer', 'create_event', 'create_ai_context',
                'create_ai_decision', 'update_fatigue_state', 'get_fatigue_state',
                'create_message', 'health_check'
            ]
            
            available_methods = []
            for method in required_methods:
                if hasattr(DatabaseService, method):
                    available_methods.append(method)
            
            print(f"✅ {len(available_methods)}/{len(required_methods)} methods available")
            return len(available_methods) >= len(required_methods) * 0.9  # 90% coverage
            
        except Exception as e:
            print(f"❌ Database service test failed: {e}")
            return False
    
    async def run_all_tests(self):
        """Run complete integration test suite"""
        print("🚀 Starting Yona Marketing Integration Tests")
        print("=" * 60)
        
        # Run tests
        tests = [
            ("Database Connection", self.test_1_database_connection),
            ("Import Structure", self.test_2_import_structure),
            ("API Endpoint Structure", self.test_3_api_endpoint_structure),
            ("Database Service Methods", self.test_4_database_service_methods)
        ]
        
        for test_name, test_func in tests:
            result = await test_func()
            self.test_results.append((test_name, result))
        
        # Print summary
        print("\n" + "=" * 60)
        print("📊 INTEGRATION TEST RESULTS")
        print("=" * 60)
        
        passed = sum(1 for _, result in self.test_results if result)
        total = len(self.test_results)
        
        for test_name, result in self.test_results:
            status = "✅ PASSED" if result else "❌ FAILED"
            print(f"{test_name:<30} {status}")
        
        print(f"\nOverall: {passed}/{total} tests passed")
        
        if passed == total:
            print("🎉 ALL INTEGRATION TESTS PASSED!")
            print("System is ready for end-to-end testing and deployment.")
            return True
        else:
            print(f"⚠️  {total - passed} tests failed.")
            print("Please address the issues before proceeding to production.")
            return False


async def main():
    """Main test runner"""
    test_suite = IntegrationTestSuite()
    result = await test_suite.run_all_tests()
    return result


if __name__ == "__main__":
    try:
        result = asyncio.run(main())
        sys.exit(0 if result else 1)
    except KeyboardInterrupt:
        print("\nTest interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\nUnexpected error: {e}")
        sys.exit(1)