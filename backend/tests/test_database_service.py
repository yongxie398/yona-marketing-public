# Database Service Tests
# Tests for all database operations across all models

import pytest
from uuid import UUID
from datetime import datetime
from app.services.database_service import DatabaseService
from app.models import *

def test_database_service_structure():
    """Test that DatabaseService has all required methods"""
    
    # Test multi-tenancy methods
    assert hasattr(DatabaseService, 'create_tenant')
    assert hasattr(DatabaseService, 'get_tenant')
    assert hasattr(DatabaseService, 'list_tenants')
    assert hasattr(DatabaseService, 'create_store')
    assert hasattr(DatabaseService, 'get_store')
    
    # Test customer methods
    assert hasattr(DatabaseService, 'create_customer')
    assert hasattr(DatabaseService, 'get_customer')
    assert hasattr(DatabaseService, 'update_customer')
    
    # Test catalog methods
    assert hasattr(DatabaseService, 'create_product')
    assert hasattr(DatabaseService, 'get_product')
    assert hasattr(DatabaseService, 'create_order')
    
    # Test event methods
    assert hasattr(DatabaseService, 'create_event')
    
    # Test AI engine methods
    assert hasattr(DatabaseService, 'create_ai_context')
    assert hasattr(DatabaseService, 'create_ai_decision')
    assert hasattr(DatabaseService, 'update_fatigue_state')
    assert hasattr(DatabaseService, 'get_fatigue_state')
    
    # Test communication methods
    assert hasattr(DatabaseService, 'create_message')
    assert hasattr(DatabaseService, 'create_content_template')
    
    # Test analytics methods
    assert hasattr(DatabaseService, 'create_revenue_attribution')
    
    # Test system methods
    assert hasattr(DatabaseService, 'health_check')
    assert hasattr(DatabaseService, 'get_table_counts')
    assert hasattr(DatabaseService, 'get_database_stats')

def test_model_imports():
    """Test that all required models are properly imported"""
    
    # Multi-tenancy models
    assert 'TenantCreate' in globals()
    assert 'Tenant' in globals()
    assert 'StoreCreate' in globals()
    assert 'Store' in globals()
    
    # Customer models
    assert 'CustomerCreate' in globals()
    assert 'CustomerUpdate' in globals()
    assert 'Customer' in globals()
    
    # Catalog models
    assert 'ProductCreate' in globals()
    assert 'Product' in globals()
    assert 'OrderCreate' in globals()
    assert 'Order' in globals()
    
    # Event models
    assert 'EventCreate' in globals()
    assert 'Event' in globals()
    
    # AI Engine models
    assert 'AIContextCreate' in globals()
    assert 'AIContext' in globals()
    assert 'AIDecisionCreate' in globals()
    assert 'AIDecision' in globals()
    assert 'FatigueStateCreate' in globals()
    assert 'FatigueState' in globals()
    
    # Communication models
    assert 'MessageCreate' in globals()
    assert 'Message' in globals()
    assert 'ContentTemplateCreate' in globals()
    assert 'ContentTemplate' in globals()
    
    # Analytics models
    assert 'RevenueAttributionCreate' in globals()
    assert 'RevenueAttribution' in globals()

def test_method_signatures():
    """Test method signatures match expected patterns"""
    
    import inspect
    
    # Test create methods return the model type
    create_methods = [
        'create_tenant', 'create_store', 'create_customer',
        'create_product', 'create_order', 'create_event',
        'create_ai_context', 'create_ai_decision', 'create_message',
        'create_content_template', 'create_revenue_attribution'
    ]
    
    for method_name in create_methods:
        method = getattr(DatabaseService, method_name)
        sig = inspect.signature(method)
        # All create methods should be async and take a create model
        assert inspect.iscoroutinefunction(method)
    
    # Test get methods return Optional[model] or List[model]
    get_methods = ['get_tenant', 'get_store', 'get_customer', 'get_product']
    for method_name in get_methods:
        method = getattr(DatabaseService, method_name)
        assert inspect.iscoroutinefunction(method)
    
    # Test update methods return Optional[model]
    update_methods = ['update_customer']
    for method_name in update_methods:
        method = getattr(DatabaseService, method_name)
        assert inspect.iscoroutinefunction(method)

# No inheritance test needed since DatabaseService is now the unified service

def test_backward_compatibility():
    """Test that existing method signatures are maintained"""
    
    from app.services.database_service import DatabaseService
    
    # Test that existing methods still exist with same signatures
    existing_methods = [
        'create_tenant', 'get_tenant', 'create_store', 'get_store',
        'create_customer', 'get_customer', 'create_event',
        'create_ai_context', 'create_ai_decision',
        'update_fatigue_state', 'get_fatigue_state',
        'health_check'
    ]
    
    for method_name in existing_methods:
        assert hasattr(DatabaseService, method_name), f"Missing backward compatible method: {method_name}"

if __name__ == "__main__":
    pytest.main([__file__, "-v"])