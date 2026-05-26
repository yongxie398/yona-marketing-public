# Main API Router with PRD Configuration
# Dynamically generates routes based on API configuration

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import JSONResponse
from typing import List, Optional
import logging
import time as _time
from datetime import datetime, timezone
from uuid import UUID, uuid4
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.api_config import PRD_API_CONFIG, APIConfigManager
from app.core.config import settings
from app.services.multitenancy_service import TenantService, StoreService
from app.services.database_service import DatabaseService
from app.services.shopify_token_service import ShopifyTokenService
from app.core.exceptions import TokenExpiredError
from app.services.experiment_time_series_service import ExperimentTimeSeriesService
from app.services.audit_service import audit_service, AuditAction
from app.models import *
from app.api.api_v1.endpoints.auth import verify_api_key
from app.db import get_db
from fastapi_cache.decorator import cache

logger = logging.getLogger(__name__)

# Create main API router
api_router = APIRouter()

def create_dynamic_endpoints():
    """Create endpoints dynamically based on configuration"""
    
    def create_system_endpoints():
        """Create system-related endpoints"""
        @api_router.get("/system/health")
        async def health_check():
            """
            Lightweight health check endpoint.
            Returns immediately without database query for fast load balancer checks.
            """
            return {
                "status": "ok",
                "message": "Yona Marketing API is running",
                "timestamp": datetime.now(timezone.utc).isoformat()
            }

        @api_router.get("/system/health/detailed")
        async def health_check_detailed():
            """
            Detailed health check with database connectivity test.
            Use this for monitoring dashboards that need full system status.
            """
            return await DatabaseService.health_check()

        @api_router.get("/system/health/campaign-execution")
        async def campaign_execution_health(store_id: str = None):
            """
            Campaign execution data integrity health check.
            Detects orphaned executions, duplicate campaigns, NULL values, and empty messages.
            Optionally filter by store_id.
            """
            from uuid import UUID as UUIDType
            parsed_store_id = None
            if store_id:
                try:
                    parsed_store_id = UUIDType(store_id)
                except ValueError:
                    raise HTTPException(status_code=400, detail="Invalid store_id format")
            return await DatabaseService.campaign_execution_health_check(parsed_store_id)

        @api_router.get("/system/health/memory")
        async def memory_stats():
            from app.core.query_cache import get_cache_stats
            from app.services.billing_service import billing_cache
            from app.core.websocket_manager import websocket_manager

            process_info = {}
            try:
                import psutil
                process = psutil.Process()
                mem_info = process.memory_info()
                process_info = {
                    "rss_mb": round(mem_info.rss / (1024 * 1024), 2),
                    "vms_mb": round(mem_info.vms / (1024 * 1024), 2),
                    "percent": round(process.memory_percent(), 2),
                }
            except ImportError:
                try:
                    import resource
                    usage = resource.getrusage(resource.RUSAGE_SELF)
                    process_info = {
                        "max_rss_mb": round(usage.ru_maxrss / 1024, 2),
                        "note": "psutil not available, using resource module"
                    }
                except Exception:
                    process_info = {"note": "Memory profiling not available"}

            return {
                "query_cache": get_cache_stats(),
                "billing_cache": billing_cache.get_stats(),
                "websocket": websocket_manager.get_connection_stats(),
                "process": process_info,
                "timestamp": datetime.now(timezone.utc).isoformat()
            }

        @api_router.get("/system/health/redis")
        async def redis_health():
            from app.core.redis import check_redis_health
            return await check_redis_health()

        @api_router.get("/system/database-status", response_model=DatabaseStatus)
        async def database_status():
            """Get database connection status and schema information"""
            try:
                health = await DatabaseService.health_check()
                
                # Get table counts (this would be implemented in DatabaseService)
                table_counts = {
                    'tenants': 'N/A',
                    'stores': 'N/A', 
                    'customers': 'N/A',
                    'products': 'N/A',
                    'orders': 'N/A',
                    'events': 'N/A',
                    'ai_contexts': 'N/A',
                    'ai_decisions': 'N/A',
                    'messages': 'N/A',
                    'revenue_attributions': 'N/A'
                }
                
                return DatabaseStatus(
                    database_health=health,
                    table_counts=table_counts,
                    schema_version="PRD-compliant",
                    last_updated=datetime.now(timezone.utc).isoformat()
                )
            except Exception as e:
                raise HTTPException(status_code=500, detail=f"Failed to get database status: {str(e)}")

        @api_router.get("/system/config")
        async def get_system_config():
            """Get system configuration"""
            return {
                "app_name": "Yona Marketing",
                "version": "1.0.0",
                "environment": "development",
                "database_type": "PostgreSQL",
                "schema_compliance": "PRD",
                "features": [
                    "Multi-tenancy",
                    "AI Decision Engine",
                    "Real-time Analytics",
                    "Shopify Integration"
                ],
                "api_config": {
                    "modules": len(PRD_API_CONFIG.modules),
                    "endpoints": len(APIConfigManager.get_prd_endpoints())
                }
            }

        @api_router.get("/system/analytics/overview", response_model=AnalyticsOverview)
        async def get_analytics_overview():
            """Get analytics overview data"""
            try:
                # This would integrate with DatabaseService
                metrics = {
                    "tenants": 0,
                    "stores": 0,
                    "customers": 0,
                    "events": 0
                }
                
                return AnalyticsOverview(
                    metrics=metrics,
                    period="all_time",
                    generated_at=datetime.now(timezone.utc).isoformat()
                )
            except Exception as e:
                raise HTTPException(status_code=500, detail=f"Failed to get analytics: {str(e)}")
    
    def create_tenant_endpoints():
        """Create tenant-related endpoints"""
        @api_router.post("/tenants", response_model=Tenant)
        async def create_tenant(tenant: TenantCreate):
            """Create a new tenant"""
            try:
                return await TenantService.create_tenant(tenant)
            except Exception as e:
                raise HTTPException(status_code=400, detail=f"Failed to create tenant: {str(e)}")

        @api_router.get("/tenants/{tenant_id}", response_model=Tenant)
        async def get_tenant(tenant_id: str):
            """Get tenant by ID"""
            try:
                tenant = await TenantService.get_tenant(UUID(tenant_id))
                if not tenant:
                    raise HTTPException(status_code=404, detail="Tenant not found")
                return tenant
            except ValueError:
                raise HTTPException(status_code=400, detail="Invalid tenant ID format")
            except Exception as e:
                raise HTTPException(status_code=500, detail=str(e))
    
    def create_store_endpoints():
        """Create store-related endpoints"""
        @api_router.post("/stores", response_model=Store)
        async def create_store(store: StoreCreate):
            """Create a new store"""
            try:
                return await StoreService.create_store(store)
            except Exception as e:
                raise HTTPException(status_code=400, detail=f"Failed to create store: {str(e)}")

        @api_router.get("/stores/needing-reauth")
        async def get_stores_needing_reauth(api_key_valid: bool = Depends(verify_api_key)):
            """List all stores that need re-authorization due to expired refresh tokens"""
            try:
                from app.db import engine as db_engine_reauth
                with Session(db_engine_reauth) as session:
                    result = session.execute(
                        text("""
                            SELECT id, domain, myshopify_domain, status,
                                   shopify_access_token_expires_at,
                                   shopify_refresh_token_expires_at,
                                   token_needs_reauth
                            FROM stores
                            WHERE token_needs_reauth = TRUE
                            ORDER BY updated_at DESC
                        """)
                    )
                    rows = result.fetchall()

                stores = []
                for row in rows:
                    store_id = str(row[0])
                    shop_domain = row[2] or row[1]
                    client_id = ""
                    try:
                        client_id = ShopifyTokenService._get_client_id()
                    except ValueError:
                        pass
                    scopes = "read_customers,read_orders,read_products,read_checkouts,read_themes,write_themes,write_app_proxy"
                    from urllib.parse import urlencode
                    params = urlencode({
                        "client_id": client_id,
                        "scope": scopes,
                        "redirect_uri": f"{settings.FRONTEND_URL}/api/auth/callback",
                        "state": store_id,
                    })
                    reauth_url = f"https://{shop_domain}/admin/oauth/authorize?{params}" if shop_domain and client_id else None

                    stores.append({
                        "store_id": store_id,
                        "domain": row[1],
                        "myshopify_domain": row[2],
                        "status": row[3],
                        "access_token_expires_at": row[4].isoformat() if row[4] else None,
                        "refresh_token_expires_at": row[5].isoformat() if row[5] else None,
                        "token_needs_reauth": row[6],
                        "reauth_url": reauth_url,
                    })

                return {"stores": stores, "count": len(stores)}
            except HTTPException:
                raise
            except Exception as e:
                raise HTTPException(status_code=500, detail=str(e))

        @api_router.get("/stores/auth-status")
        async def get_auth_status(domain: str):
            """Combined auth status: store lookup + token diagnostics in one call"""
            try:
                from datetime import datetime, timezone
                store = await StoreService.get_store_by_domain(domain)
                if not store:
                    return {"needs_reauth": True, "onboarding_complete": False, "onboarding_step": None, "reason": "store_not_found"}

                if store.status == "uninstalled":
                    return {"needs_reauth": True, "onboarding_complete": False, "onboarding_step": None, "reason": "store_uninstalled"}

                store_id = str(store.id)
                now = datetime.now(timezone.utc)
                access_token_expired = ShopifyTokenService.is_token_expired(store.shopify_access_token_expires_at) if store.shopify_access_token_expires_at else True
                refresh_token_expired = ShopifyTokenService.is_refresh_token_expired(store.shopify_refresh_token_expires_at) if store.shopify_refresh_token_expires_at else True
                token_needs_reauth_flag = store.token_needs_reauth or False
                needs_reauth = (access_token_expired and refresh_token_expired) or token_needs_reauth_flag

                if needs_reauth and not refresh_token_expired and store.status != "uninstalled":
                    try:
                        await ShopifyTokenService.get_valid_access_token(store.id)
                        needs_reauth = False
                        token_needs_reauth_flag = False
                    except Exception:
                        needs_reauth = True

                return {
                    "needs_reauth": needs_reauth,
                    "onboarding_complete": store.onboarding_complete or False,
                    "onboarding_step": store.onboarding_step or None,
                    "store_id": store_id,
                    "domain": store.domain,
                    "status": store.status,
                    "access_token_expired": access_token_expired,
                    "refresh_token_expired": refresh_token_expired,
                    "token_needs_reauth_flag": token_needs_reauth_flag,
                }
            except HTTPException:
                raise
            except Exception as e:
                raise HTTPException(status_code=500, detail=str(e))

        @api_router.get("/stores/{store_id}", response_model=Store)
        async def get_store(store_id: str):
            """Get store by ID"""
            try:
                store = await StoreService.get_store(UUID(store_id))
                if not store:
                    raise HTTPException(status_code=404, detail="Store not found")
                return store
            except HTTPException:
                raise
            except ValueError:
                raise HTTPException(status_code=400, detail="Invalid store ID format")
            except Exception as e:
                raise HTTPException(status_code=500, detail=str(e))

        @api_router.get("/stores/{store_id}/checkout-readiness")
        async def get_checkout_readiness(store_id: str):
            """
            Check store checkout readiness for AI email recovery
            
            Returns:
            - email_collection: Whether email collection is enabled at checkout
            - marketing_consent: Whether marketing consent is enabled at checkout
            - is_ready: Whether the store is ready for AI email recovery
            """
            try:
                readiness = await StoreService.get_checkout_readiness(UUID(store_id))
                return readiness
            except ValueError as e:
                raise HTTPException(status_code=404, detail=str(e))
            except Exception as e:
                raise HTTPException(status_code=500, detail=str(e))

        @api_router.post("/stores/{store_id}/verify-settings")
        async def verify_checkout_settings(store_id: str):
            """
            Mark store checkout settings as verified by the merchant.
            This is used for self-certification in the onboarding flow.
            
            Returns:
            - status: "success"
            - checkout_settings_verified_at: ISO timestamp of when settings were verified
            """
            from datetime import datetime, timezone
            
            try:
                store = await StoreService.get_store(UUID(store_id))
                if not store:
                    raise HTTPException(status_code=404, detail="Store not found")
                
                # Update the store with verification timestamp
                verified_at = datetime.now(timezone.utc)
                store_update = StoreUpdate(checkout_settings_verified_at=verified_at)
                await StoreService.update_store(UUID(store_id), store_update)

                from fastapi_cache import FastAPICache
                await FastAPICache.clear()
                
                return {
                    "status": "success",
                    "checkout_settings_verified_at": verified_at.isoformat()
                }
            except ValueError as e:
                raise HTTPException(status_code=404, detail=str(e))
            except Exception as e:
                raise HTTPException(status_code=500, detail=str(e))

        @api_router.get("/stores/{store_id}/reauth-url")
        async def get_reauth_url(store_id: str):
            """Generate a Shopify OAuth re-authorization URL for a store"""
            try:
                store = ShopifyTokenService._get_store(UUID(store_id))
                if not store:
                    raise HTTPException(status_code=404, detail=f"Store {store_id} not found")

                shop_domain = store.myshopify_domain or store.domain  # OAuth requires myshopify_domain, not custom domain
                client_id = ShopifyTokenService._get_client_id()
                scopes = "read_customers,read_orders,read_products,read_checkouts,read_themes,write_themes,write_app_proxy"

                from urllib.parse import urlencode
                params = urlencode({
                    "client_id": client_id,
                    "scope": scopes,
                    "redirect_uri": f"{settings.FRONTEND_URL}/api/auth/callback",
                    "state": store_id,
                })

                reauth_url = f"https://{shop_domain}/admin/oauth/authorize?{params}"

                return {
                    "reauth_url": reauth_url,
                    "shop_domain": shop_domain,
                    "store_id": store_id,
                    "needs_reauth": True,
                    "reason": "Token refresh failed - re-authorization required to obtain fresh tokens",
                }
            except HTTPException:
                raise
            except Exception as e:
                raise HTTPException(status_code=500, detail=str(e))

        @api_router.get("/stores/domain/{domain}", response_model=Store)
        @cache(expire=10)
        async def get_store_by_domain(domain: str):
            """Get store by domain"""
            try:
                store = await StoreService.get_store_by_domain(domain)
                if not store:
                    raise HTTPException(status_code=404, detail="Store not found")
                return store
            except HTTPException:
                raise
            except Exception as e:
                raise HTTPException(status_code=500, detail=str(e))

        @api_router.get("/stores/{store_id}/valid-access-token")
        async def get_valid_access_token(store_id: str, force_refresh: bool = False):
            """Get a valid (refreshed if needed) Shopify access token for a store"""
            try:
                if force_refresh:
                    try:
                        store = await StoreService.get_store(UUID(store_id))
                        if store and store.shopify_refresh_token:
                            await ShopifyTokenService._refresh_and_update(store)
                    except Exception as refresh_err:
                        logger.warning(f"Force refresh failed for store {store_id}: {refresh_err}")

                valid_token = await ShopifyTokenService.get_valid_access_token(UUID(store_id))
                return {"access_token": valid_token}
            except TokenExpiredError:
                raise
            except ValueError as e:
                raise HTTPException(status_code=404, detail=str(e))
            except Exception as e:
                raise HTTPException(status_code=500, detail=str(e))

        @api_router.get("/stores/{store_id}/token-diagnostics")
        async def get_token_diagnostics(store_id: str):
            """Get diagnostic information about a store's Shopify token status"""
            try:
                from datetime import datetime, timezone
                store = ShopifyTokenService._get_store(UUID(store_id))
                if not store:
                    raise HTTPException(status_code=404, detail=f"Store {store_id} not found")

                now = datetime.now(timezone.utc)
                access_token_expired = ShopifyTokenService.is_token_expired(store.shopify_access_token_expires_at) if store.shopify_access_token_expires_at else True
                refresh_token_expired = ShopifyTokenService.is_refresh_token_expired(store.shopify_refresh_token_expires_at) if store.shopify_refresh_token_expires_at else True

                token_needs_reauth_flag = store.token_needs_reauth or False

                needs_reauth = (access_token_expired and refresh_token_expired) or token_needs_reauth_flag

                diagnostics = {
                    "store_id": store_id,
                    "domain": store.domain,
                    "has_access_token": bool(store.access_token),
                    "access_token_prefix": store.access_token[:10] + "..." if store.access_token else None,
                    "access_token_expired": access_token_expired,
                    "access_token_expires_at": store.shopify_access_token_expires_at.isoformat() if store.shopify_access_token_expires_at else None,
                    "has_refresh_token": bool(store.shopify_refresh_token),
                    "refresh_token_prefix": store.shopify_refresh_token[:10] + "..." if store.shopify_refresh_token else None,
                    "refresh_token_expired": refresh_token_expired,
                    "refresh_token_expires_at": store.shopify_refresh_token_expires_at.isoformat() if store.shopify_refresh_token_expires_at else None,
                    "current_time": now.isoformat(),
                    "token_needs_reauth_flag": token_needs_reauth_flag,
                    "needs_refresh": access_token_expired and not refresh_token_expired and not token_needs_reauth_flag,
                    "needs_reauth": needs_reauth,
                    "credential_consistency": ShopifyTokenService.check_credential_consistency(),
                }
                return diagnostics
            except HTTPException:
                raise
            except Exception as e:
                raise HTTPException(status_code=500, detail=str(e))

        @api_router.post("/stores/{store_id}/clear-reauth")
        async def clear_store_reauth(store_id: str):
            """Clear token_needs_reauth flag and update config_updated_at for a store"""
            try:
                store = ShopifyTokenService._get_store(UUID(store_id))
                if not store:
                    raise HTTPException(status_code=404, detail=f"Store {store_id} not found")

                ShopifyTokenService._set_token_needs_reauth(UUID(store_id), False)
                ShopifyTokenService._update_config_updated_at(UUID(store_id))
                logger.info(f"Cleared token_needs_reauth and updated config_updated_at for store {store_id}")
                return {"success": True, "store_id": store_id}
            except HTTPException:
                raise
            except Exception as e:
                raise HTTPException(status_code=500, detail=str(e))

        @api_router.post("/stores/{store_id}/token-refresh")
        async def refresh_store_token(store_id: str):
            """Attempt to refresh a store's access token using its refresh token"""
            try:
                store = ShopifyTokenService._get_store(UUID(store_id))
                if not store:
                    raise HTTPException(status_code=404, detail=f"Store {store_id} not found")

                if store.status == "uninstalled":
                    raise HTTPException(status_code=400, detail="Cannot refresh token for uninstalled store")

                if not store.shopify_refresh_token:
                    raise HTTPException(status_code=400, detail="Store has no refresh token")

                await ShopifyTokenService.get_valid_access_token(UUID(store_id))
                logger.info(f"Token refresh succeeded for store {store_id}")
                return {"success": True, "store_id": store_id}
            except HTTPException:
                raise
            except TokenExpiredError as e:
                logger.warning(f"Token refresh failed for store {store_id}: {e.reason}")
                raise HTTPException(status_code=400, detail=f"Token refresh failed: {e.reason}")
            except Exception as e:
                logger.error(f"Token refresh error for store {store_id}: {e}")
                raise HTTPException(status_code=500, detail=str(e))

        @api_router.patch("/stores/domain/{domain}", response_model=Store)
        async def update_store_by_domain(domain: str, store_update: StoreUpdate):
            """Update store by domain"""
            try:
        # print(f"[DEBUG] update_store_by_domain called for {domain}")  # Removed debug print
        # print(f"[DEBUG] store_update: {store_update}")  # Removed debug print
        # print(f"[DEBUG] paused value: {store_update.paused}")  # Removed debug print
                
                store = await StoreService.get_store_by_domain(domain)
                if not store:
                    raise HTTPException(status_code=404, detail="Store not found")
                
                # Validate: cannot unpause AI Agent if subscription is paused (skip during onboarding completion)
                if store_update.paused is False and not store_update.onboarding_complete:
                    from app.services.billing_service import BillingService
                    from app.db import engine
                    from sqlalchemy.orm import Session
                    
                    try:
                        with Session(engine) as session:
                            from app.models.billing import Subscription
                            subscription = session.query(Subscription).filter(
                                Subscription.store_id == store.id
                            ).order_by(Subscription.created_at.desc()).first()
                            
                            if subscription and subscription.status == "paused":
        # print(f"[DEBUG] Cannot unpause AI Agent - subscription is paused for store {domain}")  # Removed debug print
                                raise HTTPException(
                                    status_code=400,
                                    detail="Cannot resume AI Agent while subscription is paused. Please resume your subscription first."
                                )
                    except HTTPException:
                        raise
                    except Exception as sub_err:
                        pass
                
                # Update the store with provided fields
                updated_store = await StoreService.update_store(store.id, store_update)

                # Invalidate cache for this store's domain lookup
                try:
                    from fastapi_cache import FastAPICache
                    await FastAPICache.clear()
                    logger.info(f"Cache invalidated after store update for domain: {domain}")
                except Exception as cache_err:
                    logger.warning(f"Failed to invalidate cache for domain {domain}: {cache_err}")

                return updated_store
            except HTTPException:
                raise
            except Exception as e:
                raise HTTPException(status_code=400, detail=f"Failed to update store: {str(e)}")

        @api_router.delete("/stores/domain/{domain}", response_model=Store)
        async def delete_store_by_domain(domain: str):
            """Delete store by domain"""
            try:
                store = await StoreService.get_store_by_domain(domain)
                if not store:
                    raise HTTPException(status_code=404, detail="Store not found")
                
                # For soft deletion, update status to 'deleted' instead of physically deleting
                store_update = StoreUpdate(status="deleted")
                updated_store = await StoreService.update_store(store.id, store_update)
                return updated_store
            except Exception as e:
                raise HTTPException(status_code=400, detail=f"Failed to delete store: {str(e)}")

        @api_router.post("/stores/domain/{domain}/uninstall")
        async def uninstall_store_by_domain(domain: str, api_key_valid: bool = Depends(verify_api_key)):
            try:
                store = await StoreService.get_store_by_domain(domain)
                if not store:
                    raise HTTPException(status_code=404, detail="Store not found")

                result = await StoreService.uninstall_store(store.id)
                return result
            except ValueError as e:
                raise HTTPException(status_code=404, detail=str(e))
            except Exception as e:
                raise HTTPException(status_code=500, detail=f"Failed to uninstall store: {str(e)}")

        @api_router.patch("/stores/{store_id}/reactivate")
        async def reactivate_store(
            store_id: str,
            db: Session = Depends(get_db),
            api_key_valid: bool = Depends(verify_api_key)
        ):
            try:
                from uuid import UUID as UUIDType
                try:
                    store_uuid = UUIDType(store_id)
                except ValueError:
                    raise HTTPException(status_code=400, detail="Invalid store ID format")

                existing = await StoreService.get_store(store_uuid)
                if not existing:
                    raise HTTPException(status_code=404, detail="Store not found")

                if existing.status == "active":
                    return existing

                store_obj = await StoreService.reactivate_store_full(store_uuid)

                try:
                    from fastapi_cache import FastAPICache
                    await FastAPICache.clear()
                except Exception as cache_err:
                    logger.warning(f"Failed to invalidate cache after reactivation: {cache_err}")

                token_valid = False
                try:
                    from app.services.shopify_token_service import ShopifyTokenService
                    valid_token = await ShopifyTokenService.get_valid_access_token(store_uuid)
                    token_valid = True
                    logger.info(f"Token refreshed during reactivation for store {store_id}")
                except Exception as token_err:
                    logger.warning(f"Token refresh failed during reactivation for store {store_id}: {token_err}")

                store_dict = store_obj.model_dump() if hasattr(store_obj, 'model_dump') else store_obj.dict()
                store_dict["token_valid"] = token_valid
                store_dict["token_needs_reauth"] = not token_valid
                return store_dict
            except HTTPException:
                raise
            except Exception as e:
                logger.error(f"Failed to reactivate store {store_id}: {e}")
                raise HTTPException(status_code=500, detail=f"Failed to reactivate store: {str(e)}")

        @api_router.get("/stores/domain/{domain}/first-sale")
        async def get_first_sale_status(domain: str):
            """Get first sale celebration status for a store"""
            try:
                store = await StoreService.get_store_by_domain(domain)
                if not store:
                    raise HTTPException(status_code=404, detail="Store not found")
                
                # Check if this is the first sale and celebration hasn't been shown yet
                is_first_sale = store.first_sale_recovered == True and store.first_sale_celebration_shown != True

                if store.first_sale_recovered and not store.first_sale_recovered_at:
                    logger.warning(
                        f"Store {store.id} ({store.domain}): first_sale_recovered=True but "
                        f"first_sale_recovered_at is NULL. Data inconsistency detected."
                    )

                time_to_first_sale = None
                if store.first_sale_recovered_at and store.installed_at:
                    from datetime import datetime, timezone
                    
                    # Ensure both datetimes are timezone-aware for accurate comparison
                    recovered_at = store.first_sale_recovered_at
                    installed_at = store.installed_at
                    
                    # Convert naive datetimes to timezone-aware
                    if recovered_at.tzinfo is None:
                        recovered_at = recovered_at.replace(tzinfo=timezone.utc)
                    if installed_at.tzinfo is None:
                        installed_at = installed_at.replace(tzinfo=timezone.utc)
                    
                    # Calculate difference (handle case where recovered_at might be slightly before installed_at due to data issues)
                    diff = recovered_at - installed_at
                    if diff.total_seconds() < 0:
                        logger.warning(
                            f"Store {store.id}: first_sale_recovered_at ({recovered_at}) is before "
                            f"installed_at ({installed_at}). Data quality issue detected."
                        )
                    diff_seconds = abs(diff.total_seconds())
                    diff_hours = diff_seconds / 3600
                    diff_days = int(diff_hours // 24)
                    remaining_hours = int(diff_hours % 24)
                    
                    if diff_days > 0:
                        time_to_first_sale = f"{diff_days}d {remaining_hours}h"
                    elif remaining_hours > 0:
                        diff_minutes = int((diff_seconds % 3600) // 60)
                        time_to_first_sale = f"{remaining_hours}h {diff_minutes}m"
                    else:
                        diff_minutes = int(diff_seconds // 60)
                        if diff_minutes < 1:
                            time_to_first_sale = "< 1m"
                        else:
                            time_to_first_sale = f"{diff_minutes}m"
                
                return {
                    "isFirstSale": is_first_sale,
                    "saleAmount": float(store.first_sale_amount) if store.first_sale_amount else 0,
                    "customerName": store.first_sale_customer_name or "Customer",
                    "recoveryTime": store.first_sale_recovery_time or "Just now",
                    "campaign": store.first_sale_campaign or "Cart Recovery",
                    "recoveredAt": store.first_sale_recovered_at.isoformat() if store.first_sale_recovered_at else None,
                    "timeToFirstSale": time_to_first_sale
                }
            except Exception as e:
                raise HTTPException(status_code=400, detail=f"Failed to get first sale status: {str(e)}")

        @api_router.post("/stores/domain/{domain}/first-sale")
        async def mark_first_sale_celebration_shown(domain: str):
            """Mark the first sale celebration as shown"""
            try:
                store = await StoreService.get_store_by_domain(domain)
                if not store:
                    raise HTTPException(status_code=404, detail="Store not found")
                
                # Update the store to mark celebration as shown
                from datetime import datetime, timezone
                store_update = StoreUpdate(
                    first_sale_celebration_shown=True,
                    first_sale_celebration_shown_at=datetime.now(timezone.utc)
                )
                updated_store = await StoreService.update_store(store.id, store_update)
                
                return {"success": True}
            except Exception as e:
                raise HTTPException(status_code=400, detail=f"Failed to mark celebration as shown: {str(e)}")

        @api_router.post("/settings")
        async def update_settings(request: dict):
            """Update store settings including brand voice"""
            try:
                store_id = request.get("store_id")
                brand_voice = request.get("brand_voice")
                
                if not store_id:
                    raise HTTPException(status_code=400, detail="store_id is required")
                
                # Get the store
                store = await StoreService.get_store(UUID(store_id))
                if not store:
                    raise HTTPException(status_code=404, detail="Store not found")
                
                # Update store settings with brand voice
                # Store brand_voice in config_json or settings field
                store_update = StoreUpdate(
                    config_json={
                        **(store.config_json or {}),
                        "brand_voice": brand_voice
                    }
                )
                
                updated_store = await StoreService.update_store(store.id, store_update)
                
                return {
                    "status": "success",
                    "message": "Settings updated successfully",
                    "store_id": str(store.id),
                    "brand_voice": brand_voice
                }
            except HTTPException:
                raise
            except Exception as e:
                raise HTTPException(status_code=400, detail=f"Failed to update settings: {str(e)}")
    
    def create_customer_endpoints():
        """Create customer-related endpoints"""
        @api_router.post("/customers", response_model=Customer)
        async def create_customer(customer: CustomerCreate):
            """Create a new customer"""
            try:
                return await DatabaseService.create_customer(customer)
            except Exception as e:
                raise HTTPException(status_code=400, detail=f"Failed to create customer: {str(e)}")

        @api_router.get("/customers/{customer_id}", response_model=Customer)
        async def get_customer(customer_id: str):
            """Get customer by ID"""
            try:
                customer = await DatabaseService.get_customer(customer_id)
                if not customer:
                    raise HTTPException(status_code=404, detail="Customer not found")
                return customer
            except Exception as e:
                raise HTTPException(status_code=500, detail=str(e))
        
        @api_router.patch("/customers/{customer_id}", response_model=Customer)
        async def update_customer(customer_id: str, customer_update: CustomerUpdate):
            """Update customer by ID"""
            try:
                from uuid import UUID
                customer = await DatabaseService.update_customer(UUID(customer_id), customer_update)
                if not customer:
                    raise HTTPException(status_code=404, detail="Customer not found")
                return customer
            except ValueError as e:
                raise HTTPException(status_code=400, detail=f"Invalid customer ID: {str(e)}")
            except Exception as e:
                raise HTTPException(status_code=500, detail=f"Failed to update customer: {str(e)}")
    
    def create_event_endpoints():
        """Create event-related endpoints"""
        @api_router.post("/events", response_model=Event)
        async def create_event(
            event: EventCreate,
            api_key_valid: bool = Depends(verify_api_key)
        ):
            """Create a new event and process it based on event type"""
            try:
                logger.debug(f"Processing event with event_type: {event.event_type}")
                
                # DEBUG: Log raw customer data from payload for checkout events
                if event.event_type and 'checkout' in event.event_type.lower():
                    payload = event.payload if event.payload is not None else {}
                    customer_data = payload.get('customer', {})
                    logger.info(f"[DEBUG BACKEND] Raw checkout event received - customer data: {customer_data}")
                    logger.info(f"[DEBUG BACKEND] Customer first_name from payload: {customer_data.get('first_name', 'NOT FOUND')}")
                    logger.info(f"[DEBUG BACKEND] Customer email from payload: {customer_data.get('email', 'NOT FOUND')}")
                    logger.info(f"[DEBUG BACKEND] Payload keys: {list(payload.keys())}")
                
                # Import EventProcessor to handle external-to-internal ID transformation
                from app.services.event_processor import EventProcessor
                event_processor = EventProcessor(DatabaseService)
                
                # Process the event through EventProcessor to handle ID transformations and business logic
                # This ensures external customer IDs are transformed to internal UUIDs before storage
                event_data = {
                    "id": str(uuid4()),
                    "timestamp": event.occurred_at.isoformat() if hasattr(event, 'occurred_at') and event.occurred_at else datetime.now(timezone.utc).isoformat(),
                    "verb": event.event_type or 'unknown_event',
                    "payload": event.payload if event.payload is not None else {}
                }
                
                # Process event through EventProcessor which handles external->internal ID transformation
                result = await event_processor.process_event(event_data, str(event.store_id))
                
                # Return the processed event - the EventProcessor handles all the storage and transformation
                # Get the event that was created by the EventProcessor
                if result.get("event_id"):
                    event_record = await DatabaseService.get_event(result["event_id"])
                    return event_record
                elif result.get("message") == "Duplicate event skipped":
                    logger.info(f"Duplicate event skipped for store {event.store_id}")
                    return JSONResponse(
                        status_code=200,
                        content={"success": True, "message": "Duplicate event skipped", "event_id": None}
                    )
                else:
                    logger.warning(f"Event processing did not return an event_id: {result}")
                    return Event(
                        id=uuid4(),
                        store_id=event.store_id,
                        external_customer_id=event.external_customer_id,
                        customer_id=None,
                        event_type=event.event_type,
                        occurred_at=event.occurred_at,
                        payload=event.payload,
                        created_at=datetime.now(timezone.utc)
                    )
            except Exception as e:
                logger.error(f"Error in create_event: {str(e)}", exc_info=True)
                raise HTTPException(status_code=400, detail=f"Failed to create event: {str(e)}")

    def create_shops_endpoints():
        """Create shop-related endpoints"""
        @api_router.post("/shops/register", response_model=Store)
        async def register_shop(
            store: StoreCreate,
            api_key_valid: bool = Depends(verify_api_key)
        ):
            """Register a new shop - handles first-time install and reactivation"""
            try:
                existing_store = None
                
                if store.platform_store_id:
                    existing_store = await StoreService.get_store_by_platform(
                        store.platform, 
                        store.platform_store_id
                    )
                
                if not existing_store and store.domain:
                    existing_store = await StoreService.get_store_by_domain(store.domain)
                
                if existing_store:
                    # Store exists - update credentials AND metadata during reinstallation
                    # If uninstalled, also reactivate; if already active, just update
                    # Also check uninstalled_at to handle race condition where
                    # app/uninstalled webhook hasn't been processed yet
                    is_uninstalled = (
                        existing_store.status == "uninstalled"
                        or getattr(existing_store, 'uninstalled_at', None) is not None
                    )
                    if is_uninstalled:
                        # Reactivate and update all fields in a single operation
                        result = await StoreService.reactivate_store_full(existing_store.id, store)
                        try:
                            from fastapi_cache import FastAPICache
                            await FastAPICache.clear()
                            logger.info(f"Cache invalidated after shop reactivation for domain: {store.domain}")
                        except Exception as cache_err:
                            logger.warning(f"Failed to invalidate cache after shop reactivation for domain {store.domain}: {cache_err}")
                        return result
                    else:
                        # Store already active - update credentials and metadata
                        result = await StoreService.update_store_with_metadata(existing_store.id, store)
                        try:
                            from fastapi_cache import FastAPICache
                            await FastAPICache.clear()
                            logger.info(f"Cache invalidated after shop registration for domain: {store.domain}")
                        except Exception as cache_err:
                            logger.warning(f"Failed to invalidate cache after shop registration for domain {store.domain}: {cache_err}")
                        return result
                else:
                    # First-time registration - handle tenant and store in single transaction
                    import json
                    from sqlalchemy.orm import Session
                    from app.db import engine
                    
                    with Session(engine) as session:
                        try:
                            # Begin transaction
                            if store.tenant_id:
                                # Tenant provided - verify it exists
                                tenant_result = session.execute(
                                    text("SELECT id FROM tenants WHERE id = :tenant_id"),
                                    {"tenant_id": str(store.tenant_id)}
                                )
                                if not tenant_result.fetchone():
                                    raise ValueError(f"Tenant with ID {store.tenant_id} does not exist")
                                tenant_id = store.tenant_id
                            else:
                                # No tenant provided - create new one
                                tenant_name = store.domain.split('.')[0] if store.domain else "New Store"
                                
                                # Create tenant
                                tenant_result = session.execute(
                                    text("""
                                        INSERT INTO tenants (name, plan, status, created_at)
                                        VALUES (:name, :plan, :status, NOW())
                                        RETURNING id
                                    """),
                                    {
                                        "name": tenant_name,
                                        "plan": "free",
                                        "status": "active"
                                    }
                                )
                                tenant_row = tenant_result.fetchone()
                                tenant_id = tenant_row[0]
                            
                            # Check if a store already exists with the same domain (from frontend registration)
                            existing_store_result = session.execute(
                                text("SELECT id, name, access_token, hmac_secret FROM stores WHERE domain = :domain LIMIT 1"),
                                {"domain": store.domain}
                            )
                            existing_store = existing_store_result.fetchone()
                            
                            if existing_store:
                                # Update existing store with multitenancy fields
                                # Always update access_token and hmac_secret with new values from OAuth response during reinstallation
                                update_access_token = store.access_token
                                update_hmac_secret = store.hmac_secret
                                
                                store_result = session.execute(
                                    text("""
                                        UPDATE stores SET
                                            tenant_id = :tenant_id,
                                            platform = :platform,
                                            platform_store_id = :platform_store_id,
                                            currency = :currency,
                                            brand_tone = :brand_tone,
                                            status = :status,
                                            frequency_caps = :frequency_caps,
                                            paused = :paused,
                                            name = :name,
                                            access_token = :access_token,
                                            shopify_access_token_expires_at = COALESCE(:shopify_access_token_expires_at, shopify_access_token_expires_at),
                                            shopify_refresh_token = COALESCE(:shopify_refresh_token, shopify_refresh_token),
                                            shopify_refresh_token_expires_at = COALESCE(:shopify_refresh_token_expires_at, shopify_refresh_token_expires_at),
                                            token_needs_reauth = FALSE,
                                            hmac_secret = :hmac_secret,
                                            config_updated_at = NOW(),
                                            email = COALESCE(:email, email),
                                            customer_email = COALESCE(:customer_email, customer_email),
                                            timezone = COALESCE(:timezone, timezone),
                                            myshopify_domain = COALESCE(:myshopify_domain, myshopify_domain),
                                            shop_owner = COALESCE(:shop_owner, shop_owner),
                                            money_format = COALESCE(:money_format, money_format),
                                            plan_display_name = COALESCE(:plan_display_name, plan_display_name)
                                        WHERE id = :store_id
                                        RETURNING id, tenant_id, platform, platform_store_id, domain, currency, brand_tone, status, frequency_caps, paused, installed_at, created_at, name, access_token, hmac_secret, config_updated_at, onboarding_complete, onboarding_step, email, customer_email, timezone, myshopify_domain, shop_owner, money_format, plan_display_name
                                    """),
                                    {
                                        "store_id": existing_store[0],  # Use existing store ID
                                        "tenant_id": str(tenant_id),
                                        "platform": store.platform,
                                        "platform_store_id": store.platform_store_id,
                                        "currency": store.currency,
                                        "brand_tone": store.brand_tone,
                                        "status": store.status,
                                        "frequency_caps": json.dumps(store.frequency_caps) if store.frequency_caps else json.dumps({"daily": settings.DEFAULT_FREQUENCY_CAPS_DAILY, "weekly": settings.DEFAULT_FREQUENCY_CAPS_WEEKLY}),
                                        "paused": store.paused,
                                        "name": store.name,
                                        "access_token": update_access_token,
                                        "shopify_access_token_expires_at": getattr(store, 'shopify_access_token_expires_at', None),
                                        "shopify_refresh_token": getattr(store, 'shopify_refresh_token', None),
                                        "shopify_refresh_token_expires_at": getattr(store, 'shopify_refresh_token_expires_at', None),
                                        "hmac_secret": update_hmac_secret,
                                        "email": store.email,
                                        "customer_email": store.customer_email,
                                        "timezone": store.timezone,
                                        "myshopify_domain": store.myshopify_domain,
                                        "shop_owner": store.shop_owner,
                                        "money_format": store.money_format,
                                        "plan_display_name": store.plan_display_name
                                    }
                                )
                            else:
                                # Create new store record
                                store_result = session.execute(
                                    text("""
                                        INSERT INTO stores (tenant_id, platform, platform_store_id, domain, currency, brand_tone, status, frequency_caps, paused, installed_at, created_at, name, access_token, shopify_access_token_expires_at, shopify_refresh_token, shopify_refresh_token_expires_at, hmac_secret, config_updated_at, email, customer_email, timezone, myshopify_domain, shop_owner, money_format, plan_display_name)
                                        VALUES (:tenant_id, :platform, :platform_store_id, :domain, :currency, :brand_tone, :status, :frequency_caps, :paused, NOW(), NOW(), :name, :access_token, :shopify_access_token_expires_at, :shopify_refresh_token, :shopify_refresh_token_expires_at, :hmac_secret, :config_updated_at, :email, :customer_email, :timezone, :myshopify_domain, :shop_owner, :money_format, :plan_display_name)
                                        RETURNING id, tenant_id, platform, platform_store_id, domain, currency, brand_tone, status, frequency_caps, paused, installed_at, created_at, name, access_token, hmac_secret, config_updated_at, onboarding_complete, onboarding_step, email, customer_email, timezone, myshopify_domain, shop_owner, money_format, plan_display_name
                                    """),
                                    {
                                        "tenant_id": str(tenant_id),
                                        "platform": store.platform,
                                        "platform_store_id": store.platform_store_id,
                                        "domain": store.domain,
                                        "currency": store.currency,
                                        "brand_tone": store.brand_tone,
                                        "status": store.status,
                                        "frequency_caps": json.dumps(store.frequency_caps) if store.frequency_caps else json.dumps({"daily": settings.DEFAULT_FREQUENCY_CAPS_DAILY, "weekly": settings.DEFAULT_FREQUENCY_CAPS_WEEKLY}),
                                        "paused": store.paused,
                                        "name": store.name,
                                        "access_token": store.access_token,
                                        "shopify_access_token_expires_at": getattr(store, 'shopify_access_token_expires_at', None),
                                        "shopify_refresh_token": getattr(store, 'shopify_refresh_token', None),
                                        "shopify_refresh_token_expires_at": getattr(store, 'shopify_refresh_token_expires_at', None),
                                        "hmac_secret": store.hmac_secret,
                                        "config_updated_at": store.config_updated_at,
                                        "email": store.email,
                                        "customer_email": store.customer_email,
                                        "timezone": store.timezone,
                                        "myshopify_domain": store.myshopify_domain,
                                        "shop_owner": store.shop_owner,
                                        "money_format": store.money_format,
                                        "plan_display_name": store.plan_display_name
                                    }
                                )
                            
                            # Fetch results BEFORE committing (cursor will be closed after commit)
                            store_row = store_result.fetchone()
                            if not store_row:
                                raise ValueError("Failed to create or update store - no row returned")
                            
                            # Store the values we need before committing
                            store_data = {
                                "id": store_row[0],
                                "tenant_id": store_row[1],
                                "platform": store_row[2],
                                "platform_store_id": store_row[3],
                                "domain": store_row[4],
                                "currency": store_row[5],
                                "brand_tone": store_row[6],
                                "status": store_row[7],
                                "frequency_caps": store_row[8],
                                "paused": store_row[9],
                                "installed_at": store_row[10],
                                "created_at": store_row[11],
                                "name": store_row[12],
                                "access_token": store_row[13],
                                "hmac_secret": store_row[14],
                                "config_updated_at": store_row[15],
                                "onboarding_complete": store_row[16],
                                "onboarding_step": store_row[17] if len(store_row) > 17 else None,
                                "email": store_row[18] if len(store_row) > 18 else None,
                                "customer_email": store_row[19] if len(store_row) > 19 else None,
                                "timezone": store_row[20] if len(store_row) > 20 else None,
                                "myshopify_domain": store_row[21] if len(store_row) > 21 else None,
                                "shop_owner": store_row[22] if len(store_row) > 22 else None,
                                "money_format": store_row[23] if len(store_row) > 23 else None,
                                "plan_display_name": store_row[24] if len(store_row) > 24 else None
                            }
                            
                            # Debug logging for onboarding_step
                            logger.info(f"Shop registration - store_row length: {len(store_row)}, onboarding_step value: {store_row[17] if len(store_row) > 17 else 'N/A'}, store_data onboarding_step: {store_data['onboarding_step']}")
                            
                            # Commit transaction
                            session.commit()
                            
                            # Process results using stored data
                            return Store(
                                id=store_data["id"],
                                tenant_id=store_data["tenant_id"],
                                platform=store_data["platform"],
                                platform_store_id=store_data["platform_store_id"],
                                domain=store_data["domain"],
                                currency=store_data["currency"],
                                brand_tone=store_data["brand_tone"],
                                status=store_data["status"],
                                frequency_caps=json.loads(store_data["frequency_caps"]) if store_data["frequency_caps"] and isinstance(store_data["frequency_caps"], str) else store_data["frequency_caps"] if store_data["frequency_caps"] else {},
                                paused=store_data["paused"],
                                installed_at=store_data["installed_at"],
                                created_at=store_data["created_at"],
                                name=store_data["name"],
                                access_token=store_data["access_token"],
                                hmac_secret=store_data["hmac_secret"],
                                config_updated_at=store_data["config_updated_at"],
                                onboarding_complete=store_data["onboarding_complete"],
                                onboarding_step=store_data["onboarding_step"],
                                email=store_data["email"],
                                customer_email=store_data["customer_email"],
                                timezone=store_data["timezone"],
                                myshopify_domain=store_data["myshopify_domain"],
                                shop_owner=store_data["shop_owner"],
                                money_format=store_data["money_format"],
                                plan_display_name=store_data["plan_display_name"]
                            )
                            
                        except Exception as e:
                            # Rollback transaction if any error occurs
                            session.rollback()
                            raise
            except Exception as e:
                raise HTTPException(status_code=400, detail=f"Failed to register shop: {str(e)}")
        
        @api_router.post("/shops/{store_id}/uninstall")
        async def uninstall_shop(store_id: UUID):
            """Uninstall a shop"""
            try:
                # First check if the store exists
                store = await StoreService.get_store(store_id)
                if not store:
                    raise HTTPException(status_code=404, detail=f"Store with ID {store_id} does not exist")
                
                # If store exists, proceed with uninstallation
                return await StoreService.uninstall_store(store_id)
            except HTTPException:
                # Re-raise HTTP exceptions as-is
                raise
            except ValueError as e:
                raise HTTPException(status_code=404, detail=str(e))
            except Exception as e:
                raise HTTPException(status_code=500, detail=f"Failed to uninstall shop: {str(e)}")
    
    def create_ai_engine_endpoints():
        """Create AI engine-related endpoints"""
        @api_router.post("/ai/contexts", response_model=AIContext)
        async def create_ai_context(
            context: AIContextCreate,
            api_key_valid: bool = Depends(verify_api_key)
        ):
            """Create a new AI context"""
            try:
                return await DatabaseService.create_ai_context(context)
            except Exception as e:
                raise HTTPException(status_code=400, detail=f"Failed to create AI context: {str(e)}")

        @api_router.post("/ai/decisions", response_model=AIDecision)
        async def create_ai_decision(
            decision: AIDecisionCreate,
            api_key_valid: bool = Depends(verify_api_key)
        ):
            """Create a new AI decision"""
            try:
                return await DatabaseService.create_ai_decision(decision)
            except Exception as e:
                raise HTTPException(status_code=400, detail=f"Failed to create AI decision: {str(e)}")
    
    def create_analytics_endpoints():
        """Create analytics-related endpoints"""
        @api_router.post("/analytics/revenue-attribution", response_model=RevenueAttribution)
        async def create_revenue_attribution(attribution: RevenueAttributionCreate):
            """Create revenue attribution connecting messages to purchases"""
            try:
                return await DatabaseService.create_revenue_attribution(attribution)
            except Exception as e:
                raise HTTPException(status_code=500, detail=f"Failed to create revenue attribution: {str(e)}")
        
        @api_router.get("/analytics/revenue/{storeId}")
        @cache(expire=300)
        async def get_revenue_analytics(storeId: str, time_range: str = "30days"):
            """Get revenue analytics for a specific store

            Query parameters:
            - time_range: 'today', '7days', or '30days' (default: 30days)
            """
            _t0 = _time.perf_counter()
            try:
                if time_range not in ["today", "7days", "30days"]:
                    time_range = "30days"

                _t1 = _time.perf_counter()
                result = await DatabaseService.get_store_revenue_analytics(storeId, time_range)
                _t2 = _time.perf_counter()
                _db_ms = (_t2 - _t1) * 1000
                _total_ms = (_t2 - _t0) * 1000
                logger.info(f"[PERF] revenue_analytics: total={_total_ms:.1f}ms, db_service={_db_ms:.1f}ms, store={storeId}, range={time_range}")
                return result
            except Exception as e:
                _total_ms = (_time.perf_counter() - _t0) * 1000
                logger.error(f"[PERF] revenue_analytics FAILED: total={_total_ms:.1f}ms, store={storeId}, error={e}")
                raise HTTPException(status_code=500, detail=f"Failed to get revenue analytics: {str(e)}")
        
        @api_router.get("/analytics/metrics/{storeId}")
        @cache(expire=300)  # Cache for 5 minutes
        async def get_store_metrics(storeId: str, time_range: str = "30days"):
            """Get store metrics for a specific store
            
            Query parameters:
            - time_range: 'today', '7days', or '30days' (default: 30days)
            """
            try:
                # Validate time_range
                if time_range not in ["today", "7days", "30days"]:
                    time_range = "30days"
                
                # Get actual store metrics from DatabaseService
                return await DatabaseService.get_store_metrics(storeId, time_range)
            except Exception as e:
                raise HTTPException(status_code=500, detail=f"Failed to get store metrics: {str(e)}")
        
        @api_router.get("/analytics/campaign-performance/{storeId}")
        @cache(expire=300)
        async def get_campaign_performance(storeId: str, time_range: str = "30days"):
            """Get campaign performance metrics for a specific store

            Query parameters:
            - time_range: 'today', '7days', or '30days' (default: 30days)
            """
            _t0 = _time.perf_counter()
            try:
                if time_range not in ["today", "7days", "30days"]:
                    time_range = "30days"

                _t1 = _time.perf_counter()
                result = await DatabaseService.get_campaign_performance(storeId, time_range)
                _t2 = _time.perf_counter()
                _db_ms = (_t2 - _t1) * 1000
                _total_ms = (_t2 - _t0) * 1000
                logger.info(f"[PERF] campaign_performance: total={_total_ms:.1f}ms, db_service={_db_ms:.1f}ms, store={storeId}, range={time_range}")
                return result
            except Exception as e:
                _total_ms = (_time.perf_counter() - _t0) * 1000
                logger.error(f"[PERF] campaign_performance FAILED: total={_total_ms:.1f}ms, store={storeId}, error={e}")
                raise HTTPException(status_code=500, detail=f"Failed to get campaign performance: {str(e)}")
        
        @api_router.get("/analytics/performance-chart/{storeId}")
        @cache(expire=300)
        async def get_performance_chart(storeId: str, time_range: str = "30days"):
            """Get performance chart data for a specific store

            Query parameters:
            - time_range: 'today', '7days', or '30days' (default: 30days)
            """
            _t0 = _time.perf_counter()
            try:
                if time_range not in ["today", "7days", "30days"]:
                    time_range = "30days"

                _t1 = _time.perf_counter()
                data = await DatabaseService.get_performance_chart(storeId, time_range)
                _t2 = _time.perf_counter()
                _db_ms = (_t2 - _t1) * 1000
                _total_ms = (_t2 - _t0) * 1000
                logger.info(f"[PERF] performance_chart: total={_total_ms:.1f}ms, db_service={_db_ms:.1f}ms, store={storeId}, range={time_range}")
                return data
            except Exception as e:
                _total_ms = (_time.perf_counter() - _t0) * 1000
                logger.error(f"[PERF] performance_chart FAILED: total={_total_ms:.1f}ms, store={storeId}, error={e}")
                raise HTTPException(status_code=500, detail=f"Failed to get performance chart data: {str(e)}")
        
        @api_router.get("/ai/next-actions/{storeId}")
        async def get_next_actions(storeId: str):
            """Get next AI actions for a specific store"""
            try:
                # Get next AI actions from DatabaseService
                return await DatabaseService.get_next_actions(storeId)
            except Exception as e:
                raise HTTPException(status_code=500, detail=f"Failed to get next actions: {str(e)}")

        @api_router.get("/ai/decisions/{storeId}")
        @cache(expire=300)  # Cache for 5 minutes
        async def get_ai_decisions(storeId: str):
            """Get AI decisions for a specific store"""
            try:
                # Get AI decisions from DatabaseService
                return await DatabaseService.get_ai_decisions(storeId)
            except Exception as e:
                raise HTTPException(status_code=500, detail=f"Failed to get AI decisions: {str(e)}")
        
        @api_router.get("/ai/insights/{storeId}")
        @cache(expire=300)
        async def get_ai_insights(storeId: str, time_range: str = "30days"):
            """Get AI insights for a specific store

            Query parameters:
            - time_range: 'today', '7days', or '30days' (default: 30days)
            """
            _t0 = _time.perf_counter()
            try:
                if time_range not in ["today", "7days", "30days"]:
                    time_range = "30days"

                _t1 = _time.perf_counter()
                result = await DatabaseService.get_ai_insights(storeId, time_range)
                _t2 = _time.perf_counter()
                _db_ms = (_t2 - _t1) * 1000
                _total_ms = (_t2 - _t0) * 1000
                logger.info(f"[PERF] ai_insights: total={_total_ms:.1f}ms, db_service={_db_ms:.1f}ms, store={storeId}, range={time_range}")
                return result
            except Exception as e:
                _total_ms = (_time.perf_counter() - _t0) * 1000
                logger.error(f"[PERF] ai_insights FAILED: total={_total_ms:.1f}ms, store={storeId}, error={e}")
                raise HTTPException(status_code=500, detail=f"Failed to get AI insights: {str(e)}")

        @api_router.get("/ai/agent-performance/{storeId}")
        @cache(expire=300)
        async def get_agent_performance(storeId: str, time_range: str = "7days"):
            """Get AI agent performance metrics for a specific store

            Query parameters:
            - time_range: 'today', '7days', or '30days' (default: 7days)

            Returns:
                Agent performance metrics including decision speed and learning rate
            """
            _t0 = _time.perf_counter()
            try:
                if time_range not in ["today", "7days", "30days"]:
                    time_range = "7days"

                _t1 = _time.perf_counter()
                result = await DatabaseService.get_agent_performance(storeId, time_range)
                _t2 = _time.perf_counter()
                _db_ms = (_t2 - _t1) * 1000
                _total_ms = (_t2 - _t0) * 1000
                logger.info(f"[PERF] agent_performance: total={_total_ms:.1f}ms, db_service={_db_ms:.1f}ms, store={storeId}, range={time_range}")
                return result
            except Exception as e:
                _total_ms = (_time.perf_counter() - _t0) * 1000
                logger.error(f"[PERF] agent_performance FAILED: total={_total_ms:.1f}ms, store={storeId}, error={e}")
                raise HTTPException(status_code=500, detail=f"Failed to get agent performance: {str(e)}")
        
        @api_router.get("/experiments/{storeId}", response_model=ExperimentListResponse)
        async def get_experiments(storeId: str, time_range: str = "30days"):
            """Get A/B testing experiments for a specific store
            
            Query parameters:
            - time_range: 'today', '7days', or '30days' (default: 30days)
            
            Returns:
                ExperimentListResponse with experiments list and summary statistics
            """
            try:
                # Check A/B testing feature access
                from app.services.cost_control_service import CostControlService
                access = await CostControlService.can_access_feature(UUID(storeId), "ab_testing")
                if not access['allowed']:
                    raise HTTPException(
                        status_code=403,
                        detail={
                            "error": "A/B Testing requires Growth plan",
                            "upgrade_required": True,
                            "upgrade_url": "/billing?upgrade=growth"
                        }
                    )
                
                # Validate time_range
                if time_range not in ["today", "7days", "30days"]:
                    time_range = "30days"
                
                # Get experiments from DatabaseService
                experiments = await DatabaseService.get_experiments(storeId, time_range)
                
                # Get summary statistics
                summary = await DatabaseService.get_experiment_summary(storeId)
                
                # Convert experiments to response format
                experiment_responses = [ExperimentResponse.from_experiment(exp) for exp in experiments]
                
                return ExperimentListResponse(
                    experiments=experiment_responses,
                    total=summary["total"],
                    running_count=summary["running_count"],
                    completed_count=summary["completed_count"],
                    total_revenue_lift=summary["total_revenue_lift"],
                    average_lift=summary["average_lift"]
                )
            except HTTPException:
                raise
            except Exception as e:
                logger.error(f"Failed to get experiments: {e}")
                raise HTTPException(status_code=500, detail=f"Failed to get experiments: {str(e)}")
        
        @api_router.get("/experiments/{storeId}/{experimentId}", response_model=ExperimentResponse)
        async def get_experiment(storeId: str, experimentId: str):
            """Get a single experiment by ID
            
            Args:
                storeId: The store UUID
                experimentId: The experiment UUID
            """
            try:
                from app.services.cost_control_service import CostControlService
                access = await CostControlService.can_access_feature(UUID(storeId), "ab_testing")
                if not access['allowed']:
                    raise HTTPException(
                        status_code=403,
                        detail={
                            "error": "A/B Testing requires Growth plan",
                            "upgrade_required": True,
                            "upgrade_url": "/billing?upgrade=growth"
                        }
                    )
                
                experiment = await DatabaseService.get_experiment(experimentId)
                
                if not experiment:
                    raise HTTPException(status_code=404, detail="Experiment not found")
                
                # Verify the experiment belongs to this store
                if str(experiment.store_id) != storeId:
                    raise HTTPException(status_code=403, detail="Experiment does not belong to this store")
                
                return ExperimentResponse.from_experiment(experiment)
            except HTTPException:
                raise
            except Exception as e:
                logger.error(f"Failed to get experiment: {e}")
                raise HTTPException(status_code=500, detail=f"Failed to get experiment: {str(e)}")
        
        @api_router.post("/experiments/{storeId}", response_model=ExperimentResponse)
        async def create_experiment(storeId: str, request: ExperimentCreateRequest):
            """Create a new A/B testing experiment (auto-starts immediately)
            
            Args:
                storeId: The store UUID
                request: Experiment creation request
            """
            try:
                # Check A/B testing feature access
                from app.services.cost_control_service import CostControlService
                access = await CostControlService.can_access_feature(UUID(storeId), "ab_testing")
                if not access['allowed']:
                    raise HTTPException(
                        status_code=403,
                        detail={
                            "error": "A/B Testing requires Growth plan",
                            "upgrade_required": True,
                            "upgrade_url": "/billing?upgrade=growth"
                        }
                    )
                
                from datetime import datetime, timezone
                
                existing_experiments = await DatabaseService.get_experiments(storeId)
                running_count = sum(1 for e in existing_experiments if e.status == "running")
                if running_count > 0:
                    raise HTTPException(
                        status_code=409,
                        detail={
                            "error": "Only one running experiment is allowed per store",
                            "suggestion": "Pause or stop the existing running experiment before creating a new one"
                        }
                    )

                if not request.target_event:
                    raise HTTPException(
                        status_code=400,
                        detail={
                            "error": "target_event is required",
                            "suggestion": "Specify a target event such as 'cart_abandonment', 'checkout_abandonment', or 'post_purchase'"
                        }
                    )
                
                experiment_data = ExperimentCreate(
                    store_id=UUID(storeId),
                    name=request.name,
                    description=request.description,
                    status="running",
                    target_event=request.target_event,
                    traffic_allocation=request.traffic_allocation,
                    primary_metric=request.primary_metric,
                    start_date=datetime.now(timezone.utc)  # Auto-start immediately
                )
                
                experiment = await DatabaseService.create_experiment(experiment_data)
                return ExperimentResponse.from_experiment(experiment)
            except HTTPException:
                raise
            except Exception as e:
                logger.error(f"Failed to create experiment: {e}")
                raise HTTPException(status_code=500, detail=f"Failed to create experiment: {str(e)}")
        
        @api_router.patch("/experiments/{storeId}/{experimentId}", response_model=ExperimentResponse)
        async def update_experiment(storeId: str, experimentId: str, request: ExperimentUpdate):
            """Update an existing experiment
            
            Args:
                storeId: The store UUID
                experimentId: The experiment UUID
                request: Experiment update data
            """
            try:
                # Check A/B testing feature access
                from app.services.cost_control_service import CostControlService
                access = await CostControlService.can_access_feature(UUID(storeId), "ab_testing")
                if not access['allowed']:
                    raise HTTPException(
                        status_code=403,
                        detail={
                            "error": "A/B Testing requires Growth plan",
                            "upgrade_required": True,
                            "upgrade_url": "/billing?upgrade=growth"
                        }
                    )
                
                # Verify the experiment exists and belongs to this store
                existing = await DatabaseService.get_experiment(experimentId)
                if not existing:
                    raise HTTPException(status_code=404, detail="Experiment not found")
                if str(existing.store_id) != storeId:
                    raise HTTPException(status_code=403, detail="Experiment does not belong to this store")
                
                experiment = await DatabaseService.update_experiment(experimentId, request)
                return ExperimentResponse.from_experiment(experiment)
            except HTTPException:
                raise
            except Exception as e:
                logger.error(f"Failed to update experiment: {e}")
                raise HTTPException(status_code=500, detail=f"Failed to update experiment: {str(e)}")
        
        @api_router.post("/experiments/{storeId}/{experimentId}/action", response_model=ExperimentResponse)
        async def experiment_action(storeId: str, experimentId: str, request: ExperimentActionRequest):
            """Perform an action on an experiment (start, pause, resume, stop, archive)
            
            Args:
                storeId: The store UUID
                experimentId: The experiment UUID
                request: Action request
            """
            try:
                # Check A/B testing feature access
                from app.services.cost_control_service import CostControlService
                access = await CostControlService.can_access_feature(UUID(storeId), "ab_testing")
                if not access['allowed']:
                    raise HTTPException(
                        status_code=403,
                        detail={
                            "error": "A/B Testing requires Growth plan",
                            "upgrade_required": True,
                            "upgrade_url": "/billing?upgrade=growth"
                        }
                    )
                
                # Verify the experiment exists and belongs to this store
                existing = await DatabaseService.get_experiment(experimentId)
                if not existing:
                    raise HTTPException(status_code=404, detail="Experiment not found")
                if str(existing.store_id) != storeId:
                    raise HTTPException(status_code=403, detail="Experiment does not belong to this store")
                
                # Map action to status
                action_to_status = {
                    "start": "running",
                    "pause": "paused",
                    "resume": "running",
                    "stop": "completed",
                    "archive": "archived"
                }
                
                new_status = action_to_status.get(request.action)
                if not new_status:
                    raise HTTPException(status_code=400, detail=f"Invalid action: {request.action}")
                
                # Validate state transitions
                current_status = existing.status
                valid_transitions = {
                    "draft": ["running"],
                    "running": ["paused", "completed"],
                    "paused": ["running", "completed"],
                    "completed": ["archived"],
                    "archived": []
                }
                
                if new_status not in valid_transitions.get(current_status, []):
                    raise HTTPException(
                        status_code=400, 
                        detail=f"Cannot {request.action} experiment in '{current_status}' state"
                    )
                
                if new_status == "running" and current_status != "running":
                    other_experiments = await DatabaseService.get_experiments(storeId)
                    other_running = sum(1 for e in other_experiments if e.status == "running" and str(e.id) != experimentId)
                    if other_running > 0:
                        raise HTTPException(
                            status_code=409,
                            detail={
                                "error": "Only one running experiment is allowed per store",
                                "suggestion": "Pause or stop the existing running experiment first"
                            }
                        )
                
                # Create update data
                from datetime import datetime, timezone
                update_data = ExperimentUpdate(status=new_status)
                
                # Set start_date when starting from draft
                if current_status == "draft" and new_status == "running":
                    update_data.start_date = datetime.now(timezone.utc)
                
                experiment = await DatabaseService.update_experiment(experimentId, update_data)
                return ExperimentResponse.from_experiment(experiment)
            except HTTPException:
                raise
            except Exception as e:
                logger.error(f"Failed to perform experiment action: {e}")
                raise HTTPException(status_code=500, detail=f"Failed to perform action: {str(e)}")
        
        @api_router.patch("/experiments/{storeId}/{experimentId}/stats", response_model=ExperimentResponse)
        async def update_experiment_stats(storeId: str, experimentId: str, request: ExperimentStatsUpdate):
            """Update experiment statistics (for data collection)
            
            Args:
                storeId: The store UUID
                experimentId: The experiment UUID
                request: Statistics update data
            """
            try:
                from app.services.cost_control_service import CostControlService
                access = await CostControlService.can_access_feature(UUID(storeId), "ab_testing")
                if not access['allowed']:
                    raise HTTPException(
                        status_code=403,
                        detail={
                            "error": "A/B Testing requires Growth plan",
                            "upgrade_required": True,
                            "upgrade_url": "/billing?upgrade=growth"
                        }
                    )
                
                existing = await DatabaseService.get_experiment(experimentId)
                if not existing:
                    raise HTTPException(status_code=404, detail="Experiment not found")
                if str(existing.store_id) != storeId:
                    raise HTTPException(status_code=403, detail="Experiment does not belong to this store")
                
                experiment = await DatabaseService.update_experiment_stats(experimentId, request)
                return ExperimentResponse.from_experiment(experiment)
            except HTTPException:
                raise
            except Exception as e:
                logger.error(f"Failed to update experiment stats: {e}")
                raise HTTPException(status_code=500, detail=f"Failed to update stats: {str(e)}")
        
        @api_router.delete("/experiments/{storeId}/{experimentId}")
        async def delete_experiment(storeId: str, experimentId: str):
            """Delete an experiment
            
            Args:
                storeId: The store UUID
                experimentId: The experiment UUID
            """
            try:
                # Check A/B testing feature access
                from app.services.cost_control_service import CostControlService
                access = await CostControlService.can_access_feature(UUID(storeId), "ab_testing")
                if not access['allowed']:
                    raise HTTPException(
                        status_code=403,
                        detail={
                            "error": "A/B Testing requires Growth plan",
                            "upgrade_required": True,
                            "upgrade_url": "/billing?upgrade=growth"
                        }
                    )
                
                # Verify the experiment exists and belongs to this store
                existing = await DatabaseService.get_experiment(experimentId)
                if not existing:
                    raise HTTPException(status_code=404, detail="Experiment not found")
                if str(existing.store_id) != storeId:
                    raise HTTPException(status_code=403, detail="Experiment does not belong to this store")
                
                success = await DatabaseService.delete_experiment(experimentId)
                if success:
                    return {"success": True, "message": "Experiment deleted successfully"}
                else:
                    raise HTTPException(status_code=500, detail="Failed to delete experiment")
            except HTTPException:
                raise
            except Exception as e:
                logger.error(f"Failed to delete experiment: {e}")
                raise HTTPException(status_code=500, detail=f"Failed to delete experiment: {str(e)}")
        
        @api_router.get("/experiments/{storeId}/{experimentId}/time-series", response_model=ExperimentTimeSeriesResponse)
        async def get_experiment_time_series(
            storeId: str,
            experimentId: str,
            days: int = Query(None, description="Number of days to include (default: all days since experiment start)")
        ):
            """Get daily time series data for experiment charts
            
            Returns daily revenue and conversions for control and treatment groups,
            suitable for rendering Revenue Over Time and Conversions Over Time charts.
            
            Args:
                storeId: The store UUID
                experimentId: The experiment UUID
                days: Optional number of days to look back (e.g., 7, 30). If not provided,
                      returns all days since experiment start.
            
            Returns:
                ExperimentTimeSeriesResponse with daily statistics
            """
            try:
                # Check A/B testing feature access
                from app.services.cost_control_service import CostControlService
                access = await CostControlService.can_access_feature(UUID(storeId), "ab_testing")
                if not access['allowed']:
                    raise HTTPException(
                        status_code=403,
                        detail={
                            "error": "A/B Testing requires Growth plan",
                            "upgrade_required": True,
                            "upgrade_url": "/billing?upgrade=growth"
                        }
                    )
                
                # Verify the experiment exists and belongs to this store
                existing = await DatabaseService.get_experiment(experimentId)
                if not existing:
                    raise HTTPException(status_code=404, detail="Experiment not found")
                if str(existing.store_id) != storeId:
                    raise HTTPException(status_code=403, detail="Experiment does not belong to this store")
                
                # Get time series data
                time_series = await ExperimentTimeSeriesService.get_daily_stats(
                    UUID(experimentId),
                    days=days
                )
                
                if not time_series:
                    raise HTTPException(status_code=500, detail="Failed to generate time series data")
                
                return time_series
                
            except HTTPException:
                raise
            except Exception as e:
                logger.error(f"Failed to get experiment time series: {e}")
                raise HTTPException(status_code=500, detail=f"Failed to get time series data: {str(e)}")

    def create_messages_endpoints():
        """Create message-related endpoints"""
        @api_router.post("/messages", response_model=Message)
        async def create_message(message: MessageCreate):
            """Create a new message"""
            try:
                return await DatabaseService.create_message(message)
            except Exception as e:
                raise HTTPException(status_code=400, detail=f"Failed to create message: {str(e)}")

        @api_router.post("/messages/send", response_model=Message)
        async def send_message(message: MessageCreate):
            """Send a message"""
            try:
                # First create the message
                created_message = await DatabaseService.create_message(message)
                # In a real implementation, this would also send the message via email/SMS
                # For now, just return the created message
                return created_message
            except Exception as e:
                raise HTTPException(status_code=400, detail=f"Failed to send message: {str(e)}")

    def create_billing_endpoints():
        """Create billing-related endpoints"""
        # Import the billing router
        from app.api.v1.endpoints.billing import router as billing_router
        
        # Include the billing routes under /billing prefix
        api_router.include_router(billing_router, prefix="/billing")
    
    def create_api_documentation_endpoints():
        """Create API documentation endpoints"""
        @api_router.get("/api-spec")
        async def get_api_specification():
            """Get complete API specification based on current configuration"""
            endpoints = APIConfigManager.get_prd_endpoints()
            
            spec = {
                "api_version": PRD_API_CONFIG.version,
                "base_path": PRD_API_CONFIG.base_path,
                "modules": [],
                "total_endpoints": len(endpoints)
            }
            
            # Group endpoints by module
            module_endpoints = {}
            for endpoint in endpoints:
                module_name = endpoint.path.split('/')[1] if '/' in endpoint.path else 'root'
                if module_name not in module_endpoints:
                    module_endpoints[module_name] = []
                module_endpoints[module_name].append({
                    "method": endpoint.method,
                    "path": endpoint.path,
                    "tags": endpoint.tags,
                    "description": endpoint.description,
                    "requires_auth": endpoint.requires_auth
                })
            
            # Build module specifications
            for module in PRD_API_CONFIG.modules:
                if module.enabled:
                    spec["modules"].append({
                        "name": module.name,
                        "prefix": module.prefix,
                        "description": module.description,
                        "endpoints": module_endpoints.get(module.name.replace('_', '-'), [])
                    })
            
            return spec
    
    def create_gdpr_endpoints():
        """Create GDPR compliance endpoints for data privacy"""
        
        @api_router.get("/gdpr/customer-data/{shop_domain}")
        async def get_customer_data_for_export(
            shop_domain: str,
            customer_id: Optional[str] = None,
            customer_email: Optional[str] = None,
            webhook_id: Optional[str] = None,
            order_ids: Optional[str] = None,
            api_key_valid: bool = Depends(verify_api_key)
        ):
            """
            Get customer data for GDPR export request (customers/data_request)
            
            Returns all data associated with a customer for GDPR compliance.
            This includes customer profile, events, and AI decisions.
            
            Args:
                shop_domain: The shop domain (e.g., 'example.myshopify.com')
                customer_id: Optional customer ID from Shopify
                customer_email: Optional customer email address
                webhook_id: Optional Shopify webhook ID for audit trail
                order_ids: Optional comma-separated list of Shopify order IDs from orders_requested
                
            Returns:
                Dictionary containing customer data, events, and AI decisions
            """
            try:
                if not customer_id and not customer_email:
                    raise HTTPException(
                        status_code=400, 
                        detail="Either customer_id or customer_email must be provided"
                    )
                
                parsed_order_ids = None
                if order_ids:
                    parsed_order_ids = [oid.strip() for oid in order_ids.split(',') if oid.strip()]
                
                customer_data = await DatabaseService.get_customer_data_for_export(
                    shop_domain, customer_id, customer_email, parsed_order_ids
                )
                
                if not customer_data:
                    raise HTTPException(status_code=404, detail="Customer not found")
                
                missing_order_ids = customer_data.pop("missing_order_ids", [])
                if missing_order_ids:
                    logger.warning(f"GDPR data export missing {len(missing_order_ids)} orders: {missing_order_ids}, attempting backfill")
                    try:
                        from app.services.event_processor import EventProcessor
                        from app.services.multitenancy_service import StoreService

                        store = await StoreService.get_store_by_domain(shop_domain)
                        if store:
                            event_processor = EventProcessor(DatabaseService)
                            for missing_oid in missing_order_ids:
                                backfilled = await event_processor._backfill_order_from_shopify(str(store.id), missing_oid)
                                if backfilled:
                                    logger.info(f"Successfully backfilled missing order {missing_oid} for GDPR export")
                                else:
                                    logger.warning(f"Failed to backfill missing order {missing_oid} for GDPR export")

                        customer_data = await DatabaseService.get_customer_data_for_export(
                            shop_domain, customer_id, customer_email, parsed_order_ids
                        )
                        if customer_data:
                            customer_data.pop("missing_order_ids", None)
                    except Exception as backfill_err:
                        logger.error(f"Error during GDPR order backfill: {backfill_err}", exc_info=True)
                
                try:
                    import json as json_mod
                    from app.db import engine as db_engine2
                    from sqlalchemy import text as sql_text2
                    from sqlalchemy.orm import Session
                    from datetime import datetime as dt2, timezone as tz2
                    
                    with Session(db_engine2) as store_session:
                        dedup_conditions = ["shop_domain = :shop_domain"]
                        dedup_params = {"shop_domain": shop_domain}
                        if customer_id:
                            dedup_conditions.append("customer_id = :customer_id")
                            dedup_params["customer_id"] = customer_id
                        if webhook_id:
                            dedup_conditions.append("webhook_id = :webhook_id")
                            dedup_params["webhook_id"] = webhook_id
                        dedup_where = " AND ".join(dedup_conditions)

                        existing = store_session.execute(
                            sql_text2(f"SELECT id FROM gdpr_data_exports WHERE {dedup_where} LIMIT 1"),
                            dedup_params
                        ).fetchone()

                        if existing:
                            logger.info(f"GDPR data export already exists for shop={shop_domain}, customer={customer_id}, webhook={webhook_id}, skipping duplicate")
                        else:
                            store_session.execute(
                                sql_text2("""
                                    INSERT INTO gdpr_data_exports 
                                    (shop_domain, customer_id, customer_email, webhook_id, export_data, status)
                                    VALUES (:shop_domain, :customer_id, :customer_email, :webhook_id, :export_data, 'pending')
                                """),
                                {
                                    "shop_domain": shop_domain,
                                    "customer_id": customer_id,
                                    "customer_email": customer_email,
                                    "webhook_id": webhook_id,
                                    "export_data": json_mod.dumps(customer_data, default=str)
                                }
                            )
                            store_session.commit()
                except Exception as store_err:
                    logger.warning(f"Failed to store GDPR data export: {store_err}")
                
                await audit_service.log_gdpr_event(
                    action=AuditAction.GDPR_DATA_REQUEST,
                    shop_domain=shop_domain,
                    customer_id=customer_id,
                    customer_email=customer_email,
                    webhook_id=webhook_id,
                    success=True,
                    details={"data_types": list(customer_data.keys())}
                )
                
                return customer_data
                
            except HTTPException:
                raise
            except Exception as e:
                logger.error(f"Error in get_customer_data_for_export: {e}", exc_info=True)
                await audit_service.log_gdpr_event(
                    action=AuditAction.GDPR_DATA_REQUEST,
                    shop_domain=shop_domain,
                    customer_id=customer_id,
                    customer_email=customer_email,
                    webhook_id=webhook_id,
                    success=False,
                    error_message=str(e)
                )
                raise HTTPException(
                    status_code=500, 
                    detail=f"Failed to get customer data: {str(e)}"
                )
        
        @api_router.post("/gdpr/redact-customer")
        async def redact_customer_data(
            request: dict,
            api_key_valid: bool = Depends(verify_api_key)
        ):
            """
            Redact customer PII for GDPR compliance (customers/redact)
            
            Anonymizes customer personal data while preserving analytics records.
            This is a soft delete that replaces PII with anonymized values.
            
            Request body:
                - shop_domain: The shop domain
                - customer_id: Optional customer ID from Shopify
                - customer_email: Optional customer email address
            """
            try:
                shop_domain = request.get("shop_domain")
                customer_id = str(request.get("customer_id")) if request.get("customer_id") is not None else None
                customer_email = request.get("customer_email")
                webhook_id = request.get("webhook_id")
                orders_to_redact = request.get("orders_to_redact", [])
                
                if not shop_domain:
                    raise HTTPException(status_code=400, detail="shop_domain is required")
                
                if not customer_id and not customer_email:
                    raise HTTPException(
                        status_code=400, 
                        detail="Either customer_id or customer_email must be provided"
                    )
                
                await DatabaseService.redact_customer_data(
                    shop_domain, customer_id, customer_email, orders_to_redact
                )
                
                await audit_service.log_gdpr_event(
                    action=AuditAction.GDPR_CUSTOMER_REDACT,
                    shop_domain=shop_domain,
                    customer_id=customer_id,
                    customer_email=customer_email,
                    webhook_id=webhook_id,
                    success=True
                )
                
                return {
                    "success": True,
                    "message": "Customer data redacted successfully",
                    "shop_domain": shop_domain,
                    "customer_id": customer_id,
                    "customer_email": "***" if customer_email else None
                }
                
            except HTTPException:
                raise
            except Exception as e:
                logger.error(f"Error in redact_customer_data: {e}", exc_info=True)
                await audit_service.log_gdpr_event(
                    action=AuditAction.GDPR_CUSTOMER_REDACT,
                    shop_domain=request.get("shop_domain", ""),
                    customer_id=request.get("customer_id"),
                    customer_email=request.get("customer_email"),
                    webhook_id=request.get("webhook_id"),
                    success=False,
                    error_message=str(e)
                )
                raise HTTPException(
                    status_code=500, 
                    detail=f"Failed to redact customer data: {str(e)}"
                )
        
        @api_router.post("/gdpr/delete-shop")
        async def delete_shop_data(
            request: dict,
            api_key_valid: bool = Depends(verify_api_key)
        ):
            """
            Delete all store data for GDPR compliance (shop/redact) - HARD DELETE
            
            Permanently deletes all data associated with a store.
            This is triggered when merchant requests data deletion after uninstall.
            
            WARNING: This is a HARD DELETE operation and cannot be undone!
            
            Request body:
                - shop_domain: The shop domain to delete
                - webhook_id: Optional Shopify webhook ID for audit trail
            """
            try:
                shop_domain = request.get("shop_domain")
                webhook_id = request.get("webhook_id")
                
                if not shop_domain:
                    raise HTTPException(status_code=400, detail="shop_domain is required")
                
                store = await StoreService.get_store_by_domain(shop_domain)
                if store and store.status == "active":
                    logger.info(f"Skipping GDPR shop/redact - store {shop_domain} has been reinstalled")
                    return {
                        "success": True,
                        "message": f"Store {shop_domain} is active (reinstalled), skipping deletion",
                        "shop_domain": shop_domain,
                        "skipped": True
                    }
                
                await DatabaseService.delete_store_data(shop_domain)
                
                await audit_service.log_gdpr_event(
                    action=AuditAction.GDPR_SHOP_REDACT,
                    shop_domain=shop_domain,
                    webhook_id=webhook_id,
                    success=True
                )
                
                return {
                    "success": True,
                    "message": f"Store {shop_domain} and all associated data permanently deleted",
                    "shop_domain": shop_domain
                }
                
            except HTTPException:
                raise
            except Exception as e:
                logger.error(f"Error in delete_shop_data: {e}", exc_info=True)
                await audit_service.log_gdpr_event(
                    action=AuditAction.GDPR_SHOP_REDACT,
                    shop_domain=request.get("shop_domain", ""),
                    webhook_id=request.get("webhook_id"),
                    success=False,
                    error_message=str(e)
                )
                raise HTTPException(
                    status_code=500, 
                    detail=f"Failed to delete store data: {str(e)}"
                )

        @api_router.post("/gdpr/record-failure")
        async def record_gdpr_failure(
            request: dict,
            api_key_valid: bool = Depends(verify_api_key)
        ):
            """
            Record a failed GDPR operation for automatic retry.
            
            Called by the frontend when a GDPR webhook handler fails,
            so the operation can be retried by the GDPRRetryService.
            """
            try:
                shop_domain = request.get("shop_domain", "")
                action_type = request.get("action_type", "")
                customer_id = request.get("customer_id")
                customer_email = request.get("customer_email")
                webhook_id = request.get("webhook_id")
                error_message = request.get("error_message", "")

                if not shop_domain or not action_type:
                    raise HTTPException(status_code=400, detail="shop_domain and action_type are required")

                from app.db import engine as db_engine
                from sqlalchemy import text as sql_text
                from sqlalchemy.orm import Session
                from datetime import datetime, timezone, timedelta

                with Session(db_engine) as session:
                    retry_delays = [30, 120, 600, 1800, 3600]
                    retry_after = datetime.now(timezone.utc) + timedelta(seconds=retry_delays[0])

                    session.execute(
                        sql_text("""
                            INSERT INTO pending_gdpr_operations 
                            (shop_domain, action_type, customer_id, customer_email, webhook_id,
                             payload, status, attempts, max_attempts, retry_after, last_error)
                            VALUES (:shop_domain, :action_type, :customer_id, :customer_email, :webhook_id,
                                    :payload, 'pending', 0, 5, :retry_after, :last_error)
                        """),
                        {
                            "shop_domain": shop_domain,
                            "action_type": action_type,
                            "customer_id": customer_id,
                            "customer_email": customer_email,
                            "webhook_id": webhook_id,
                            "payload": "{}",
                            "retry_after": retry_after,
                            "last_error": error_message[:1000] if error_message else None
                        }
                    )
                    session.commit()

                return {"success": True, "message": "GDPR failure recorded for retry"}

            except HTTPException:
                raise
            except Exception as e:
                logger.error(f"Error recording GDPR failure: {e}", exc_info=True)
                raise HTTPException(status_code=500, detail=f"Failed to record GDPR failure: {str(e)}")

        @api_router.get("/gdpr/data-exports")
        async def list_gdpr_data_exports(
            shop_domain: Optional[str] = None,
            status: Optional[str] = None,
            api_key_valid: bool = Depends(verify_api_key)
        ):
            """
            List pending GDPR data export requests for merchant access.
            
            Merchants can use this endpoint to retrieve customer data
            that was requested via the customers/data_request webhook,
            so they can fulfill the GDPR request within 30 days.
            """
            try:
                from app.db import engine as db_engine3
                from sqlalchemy import text as sql_text3
                from sqlalchemy.orm import Session

                conditions = []
                params = {}
                
                if shop_domain:
                    conditions.append("shop_domain = :shop_domain")
                    params["shop_domain"] = shop_domain
                
                if status:
                    conditions.append("status = :status")
                    params["status"] = status
                else:
                    conditions.append("status = 'pending'")

                where_clause = " AND ".join(conditions)
                
                with Session(db_engine3) as session:
                    result = session.execute(
                        sql_text3(f"""
                            SELECT id, shop_domain, customer_id, customer_email, 
                                   webhook_id, status, created_at, expires_at
                            FROM gdpr_data_exports
                            WHERE {where_clause}
                            ORDER BY created_at DESC
                            LIMIT 100
                        """),
                        params
                    )
                    
                    exports = []
                    for row in result.fetchall():
                        exports.append({
                            "id": str(row[0]),
                            "shop_domain": row[1],
                            "customer_id": row[2],
                            "customer_email": row[3],
                            "webhook_id": row[4],
                            "status": row[5],
                            "created_at": row[6].isoformat() if row[6] else None,
                            "expires_at": row[7].isoformat() if row[7] else None
                        })
                    
                    return {"exports": exports, "count": len(exports)}
                    
            except Exception as e:
                logger.error(f"Error listing GDPR data exports: {e}", exc_info=True)
                raise HTTPException(status_code=500, detail=f"Failed to list data exports: {str(e)}")

        @api_router.get("/gdpr/data-exports/{export_id}")
        async def get_gdpr_data_export(
            export_id: str,
            api_key_valid: bool = Depends(verify_api_key)
        ):
            """
            Retrieve a specific GDPR data export by ID.
            
            Returns the full customer data export for the merchant
            to fulfill the GDPR data request.
            """
            try:
                from app.db import engine as db_engine4
                from sqlalchemy import text as sql_text4
                from sqlalchemy.orm import Session
                import json as json_mod4
                
                with Session(db_engine4) as session:
                    result = session.execute(
                        sql_text4("""
                            SELECT id, shop_domain, customer_id, customer_email,
                                   webhook_id, export_data, status, created_at, expires_at
                            FROM gdpr_data_exports
                            WHERE id = :export_id
                        """),
                        {"export_id": export_id}
                    )
                    
                    row = result.fetchone()
                    if not row:
                        raise HTTPException(status_code=404, detail="Data export not found")
                    
                    export_data = row[5]
                    if isinstance(export_data, str):
                        export_data = json_mod4.loads(export_data)
                    
                    return {
                        "id": str(row[0]),
                        "shop_domain": row[1],
                        "customer_id": row[2],
                        "customer_email": row[3],
                        "webhook_id": row[4],
                        "data": export_data,
                        "status": row[6],
                        "created_at": row[7].isoformat() if row[7] else None,
                        "expires_at": row[8].isoformat() if row[8] else None
                    }
                    
            except HTTPException:
                raise
            except Exception as e:
                logger.error(f"Error getting GDPR data export: {e}", exc_info=True)
                raise HTTPException(status_code=500, detail=f"Failed to get data export: {str(e)}")

        @api_router.post("/gdpr/data-exports/{export_id}/mark-delivered")
        async def mark_gdpr_data_export_delivered(
            export_id: str,
            api_key_valid: bool = Depends(verify_api_key)
        ):
            """Mark a GDPR data export as delivered to the merchant."""
            try:
                from app.db import engine as db_engine5
                from sqlalchemy import text as sql_text5
                from sqlalchemy.orm import Session
                from datetime import datetime as dt5, timezone as tz5
                
                with Session(db_engine5) as session:
                    result = session.execute(
                        sql_text5("""
                            UPDATE gdpr_data_exports
                            SET status = 'delivered', delivered_at = :now
                            WHERE id = :export_id AND status = 'pending'
                            RETURNING id
                        """),
                        {"export_id": export_id, "now": dt5.now(tz5.utc)}
                    )
                    
                    if not result.fetchone():
                        raise HTTPException(status_code=404, detail="Pending data export not found")
                    
                    session.commit()
                    
                return {"success": True, "message": "Data export marked as delivered"}
                
            except HTTPException:
                raise
            except Exception as e:
                logger.error(f"Error marking data export as delivered: {e}", exc_info=True)
                raise HTTPException(status_code=500, detail=f"Failed to mark as delivered: {str(e)}")
    
    # Create all endpoint groups
    create_system_endpoints()
    create_tenant_endpoints()
    create_store_endpoints()
    create_customer_endpoints()
    create_event_endpoints()
    create_shops_endpoints()
    create_ai_engine_endpoints()
    create_analytics_endpoints()
    create_messages_endpoints()
    create_billing_endpoints()
    create_api_documentation_endpoints()
    create_gdpr_endpoints()

# Create all dynamic endpoints
create_dynamic_endpoints()
