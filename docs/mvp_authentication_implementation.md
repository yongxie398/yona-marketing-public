# MVP Authentication Implementation

## I. Core Authentication Service

```python
# backend/app/services/mvp_auth.py
from fastapi import HTTPException, Request
from datetime import datetime, timedelta
import jwt
import hashlib
import hmac
from typing import Optional, Dict
import httpx

class MVPSessionManager:
    def __init__(self, secret_key: str):
        self.secret_key = secret_key
        self.algorithm = "HS256"
    
    def create_session_token(self, account_id: int, shop_domain: str) -> str:
        """Create JWT session token"""
        payload = {
            "account_id": account_id,
            "shop_domain": shop_domain,
            "exp": datetime.utcnow() + timedelta(hours=24),
            "iat": datetime.utcnow()
        }
        return jwt.encode(payload, self.secret_key, algorithm=self.algorithm)
    
    def verify_session_token(self, token: str) -> Dict:
        """Verify and decode session token"""
        try:
            payload = jwt.decode(token, self.secret_key, algorithms=[self.algorithm])
            return payload
        except jwt.ExpiredSignatureError:
            raise HTTPException(status_code=401, detail="Session expired")
        except jwt.JWTError:
            raise HTTPException(status_code=401, detail="Invalid session")

class ShopifyAuthHandler:
    def __init__(self, client_id: str, client_secret: str):
        self.client_id = client_id
        self.client_secret = client_secret
    
    def verify_webhook_hmac(self, payload: bytes, hmac_header: str) -> bool:
        """Verify Shopify webhook signature"""
        expected_hmac = hmac.new(
            self.client_secret.encode('utf-8'),
            payload,
            hashlib.sha256
        ).hexdigest()
        return hmac.compare_digest(expected_hmac, hmac_header)
    
    async def exchange_code_for_token(self, shop: str, code: str) -> str:
        """Exchange authorization code for access token"""
        url = f"https://{shop}/admin/oauth/access_token"
        
        data = {
            "client_id": self.client_id,
            "client_secret": self.client_secret,
            "code": code
        }
        
        async with httpx.AsyncClient() as client:
            response = await client.post(url, data=data)
            response.raise_for_status()
            return response.json()["access_token"]
    
    async def get_shop_info(self, shop: str, access_token: str) -> Dict:
        """Get shop information from Shopify"""
        url = f"https://{shop}/admin/api/2023-10/shop.json"
        headers = {
            "X-Shopify-Access-Token": access_token
        }
        
        async with httpx.AsyncClient() as client:
            response = await client.get(url, headers=headers)
            response.raise_for_status()
            return response.json()["shop"]

# FastAPI Implementation
from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel

router = APIRouter(prefix="/auth")

class InstallRequest(BaseModel):
    shop: str
    code: str
    hmac: str
    timestamp: str

@router.get("/install")
async def shopify_install(
    request: Request,
    shop: str,
    code: str,
    hmac: str,
    timestamp: str
):
    """Handle Shopify app installation"""
    
    # Verify Shopify signature
    auth_handler = ShopifyAuthHandler(
        client_id=settings.SHOPIFY_CLIENT_ID,
        client_secret=settings.SHOPIFY_CLIENT_SECRET
    )
    
    # Reconstruct and verify HMAC
    params = {
        "shop": shop,
        "code": code,
        "timestamp": timestamp
    }
    
    # Sort parameters for consistent hashing
    sorted_params = "&".join([f"{k}={v}" for k, v in sorted(params.items())])
    computed_hmac = hmac.new(
        settings.SHOPIFY_CLIENT_SECRET.encode('utf-8'),
        sorted_params.encode('utf-8'),
        hashlib.sha256
    ).hexdigest()
    
    if not hmac.compare_digest(computed_hmac, hmac):
        raise HTTPException(status_code=401, detail="Invalid HMAC signature")
    
    # Exchange code for access token
    access_token = await auth_handler.exchange_code_for_token(shop, code)
    
    # Get shop information
    shop_info = await auth_handler.get_shop_info(shop, access_token)
    
    # Create or update account
    account = await create_or_update_account(
        email=shop_info['email'],
        shop_domain=shop,
        access_token=access_token
    )
    
    # Create session token
    session_manager = MVPSessionManager(settings.SECRET_KEY)
    session_token = session_manager.create_session_token(
        account_id=account['id'],
        shop_domain=shop
    )
    
    # Set session cookie and redirect
    response = Response(status_code=302)
    response.headers["Location"] = f"{settings.FRONTEND_URL}/dashboard"
    response.set_cookie(
        key="session_token",
        value=session_token,
        httponly=True,
        secure=True,
        samesite="lax",
        max_age=86400  # 24 hours
    )
    
    return response

@router.get("/logout")
async def logout():
    """Logout user"""
    response = Response(status_code=302)
    response.headers["Location"] = f"{settings.FRONTEND_URL}/login"
    response.delete_cookie("session_token")
    return response

# Dependency for protected routes
async def get_current_account(request: Request) -> Dict:
    """Get current account from session"""
    session_token = request.cookies.get("session_token")
    if not session_token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    session_manager = MVPSessionManager(settings.SECRET_KEY)
    try:
        payload = session_manager.verify_session_token(session_token)
        account = await db.fetch_one(
            "SELECT * FROM accounts WHERE id = $1 AND status = 'active'",
            payload['account_id']
        )
        if not account:
            raise HTTPException(status_code=401, detail="Account not found")
        
        # Update last login
        await db.execute(
            "UPDATE accounts SET last_login = NOW() WHERE id = $1",
            account['id']
        )
        
        return {
            "id": account['id'],
            "email": account['email'],
            "shop_domain": account['shop_domain'],
            "plan": account['plan']
        }
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid session")

# Account creation helper
async def create_or_update_account(email: str, shop_domain: str, access_token: str) -> Dict:
    """Create new account or update existing one"""
    
    # Check if account exists
    existing = await db.fetch_one(
        "SELECT * FROM accounts WHERE shop_domain = $1",
        shop_domain
    )
    
    if existing:
        # Update existing account
        await db.execute("""
            UPDATE accounts 
            SET access_token = $1, email = $2, updated_at = NOW() 
            WHERE id = $3
        """, access_token, email, existing['id'])
        
        return await db.fetch_one(
            "SELECT * FROM accounts WHERE id = $1", 
            existing['id']
        )
    else:
        # Create new account
        return await db.fetch_one("""
            INSERT INTO accounts (email, shop_domain, access_token, created_at, updated_at)
            VALUES ($1, $2, $3, NOW(), NOW())
            RETURNING *
        """, email, shop_domain, access_token)
```

## II. Data Sync Implementation

```python
# backend/app/workers/mvp_sync.py
import asyncio
import httpx
from datetime import datetime, timedelta
from typing import List, Dict

class MVPDataSync:
    def __init__(self):
        self.batch_size = 50  # Shopify API batch size
    
    async def sync_account_data(self, account_id: int):
        """Sync all data for an account"""
        account = await db.fetch_one(
            "SELECT * FROM accounts WHERE id = $1", 
            account_id
        )
        
        if not account:
            return
            
        # Sync in order: customers -> products -> orders
        await self.sync_customers(account)
        await self.sync_products(account)
        await self.sync_orders(account, days_back=30)  # Last 30 days for MVP
    
    async def sync_customers(self, account: Dict):
        """Sync customers from Shopify"""
        url = f"https://{account['shop_domain']}/admin/api/2023-10/customers.json"
        headers = {"X-Shopify-Access-Token": account['access_token']}
        
        # Get all customers (paginated)
        since_id = 0
        while True:
            params = {
                "limit": self.batch_size,
                "since_id": since_id,
                "fields": "id,email,first_name,last_name,tags,total_spent,orders_count,last_order_date"
            }
            
            async with httpx.AsyncClient() as client:
                response = await client.get(url, headers=headers, params=params)
                response.raise_for_status()
                data = response.json()
                
                customers = data.get("customers", [])
                if not customers:
                    break
                
                # Process batch
                for customer in customers:
                    await self.upsert_customer(account['id'], customer)
                
                # Update since_id for next batch
                since_id = customers[-1]['id']
                
                # Respect rate limits
                await asyncio.sleep(0.5)
    
    async def upsert_customer(self, account_id: int, shopify_customer: Dict):
        """Insert or update customer record"""
        tags = ",".join(shopify_customer.get("tags", []))
        
        await db.execute("""
            INSERT INTO customers (
                account_id, shopify_customer_id, email, first_name, last_name,
                tags, total_spent, orders_count, last_order_date, created_at, updated_at
            ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, NOW(), NOW())
            ON CONFLICT (account_id, shopify_customer_id) 
            DO UPDATE SET
                email = EXCLUDED.email,
                first_name = EXCLUDED.first_name,
                last_name = EXCLUDED.last_name,
                tags = EXCLUDED.tags,
                total_spent = EXCLUDED.total_spent,
                orders_count = EXCLUDED.orders_count,
                last_order_date = EXCLUDED.last_order_date,
                updated_at = NOW()
        """, 
        account_id,
        str(shopify_customer['id']),
        shopify_customer.get('email'),
        shopify_customer.get('first_name'),
        shopify_customer.get('last_name'),
        tags,
        float(shopify_customer.get('total_spent', 0)),
        shopify_customer.get('orders_count', 0),
        shopify_customer.get('last_order_date')
        )
    
    async def sync_products(self, account: Dict):
        """Sync products from Shopify"""
        url = f"https://{account['shop_domain']}/admin/api/2023-10/products.json"
        headers = {"X-Shopify-Access-Token": account['access_token']}
        
        since_id = 0
        while True:
            params = {
                "limit": self.batch_size,
                "since_id": since_id,
                "fields": "id,title,handle,product_type,vendor,tags,variants,published_at,status"
            }
            
            async with httpx.AsyncClient() as client:
                response = await client.get(url, headers=headers, params=params)
                response.raise_for_status()
                data = response.json()
                
                products = data.get("products", [])
                if not products:
                    break
                
                for product in products:
                    await self.upsert_product(account['id'], product)
                
                since_id = products[-1]['id']
                await asyncio.sleep(0.5)
    
    async def upsert_product(self, account_id: int, shopify_product: Dict):
        """Insert or update product record"""
        # Calculate price range
        variants = shopify_product.get("variants", [])
        prices = [float(v.get("price", 0)) for v in variants if v.get("price")]
        
        price_min = min(prices) if prices else 0
        price_max = max(prices) if prices else 0
        tags = ",".join(shopify_product.get("tags", []))
        
        await db.execute("""
            INSERT INTO products (
                account_id, shopify_product_id, title, handle, product_type,
                vendor, tags, price_min, price_max, status, published_at,
                created_at, updated_at
            ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, NOW(), NOW())
            ON CONFLICT (account_id, shopify_product_id)
            DO UPDATE SET
                title = EXCLUDED.title,
                product_type = EXCLUDED.product_type,
                vendor = EXCLUDED.vendor,
                tags = EXCLUDED.tags,
                price_min = EXCLUDED.price_min,
                price_max = EXCLUDED.price_max,
                status = EXCLUDED.status,
                published_at = EXCLUDED.published_at,
                updated_at = NOW()
        """,
        account_id,
        str(shopify_product['id']),
        shopify_product.get('title'),
        shopify_product.get('handle'),
        shopify_product.get('product_type'),
        shopify_product.get('vendor'),
        tags,
        price_min,
        price_max,
        shopify_product.get('status'),
        shopify_product.get('published_at')
        )
    
    async def sync_orders(self, account: Dict, days_back: int = 30):
        """Sync recent orders from Shopify"""
        url = f"https://{account['shop_domain']}/admin/api/2023-10/orders.json"
        headers = {"X-Shopify-Access-Token": account['access_token']}
        
        # Only sync recent orders for MVP
        created_at_min = (datetime.utcnow() - timedelta(days=days_back)).isoformat()
        
        params = {
            "limit": self.batch_size,
            "created_at_min": created_at_min,
            "status": "any",
            "fields": "id,customer_id,order_number,total_price,subtotal_price,total_tax,total_shipping_price,financial_status,fulfillment_status,currency,created_at,processed_at"
        }
        
        async with httpx.AsyncClient() as client:
            response = await client.get(url, headers=headers, params=params)
            response.raise_for_status()
            data = response.json()
            
            orders = data.get("orders", [])
            for order in orders:
                await self.upsert_order(account['id'], order)
    
    async def upsert_order(self, account_id: int, shopify_order: Dict):
        """Insert or update order record"""
        # Find customer ID
        customer_id = None
        if shopify_order.get('customer_id'):
            customer = await db.fetch_one("""
                SELECT id FROM customers 
                WHERE account_id = $1 AND shopify_customer_id = $2
            """, account_id, str(shopify_order['customer_id']))
            
            if customer:
                customer_id = customer['id']
        
        await db.execute("""
            INSERT INTO orders (
                account_id, shopify_order_id, customer_id, order_number,
                total_price, subtotal_price, tax, shipping, financial_status,
                fulfillment_status, currency, created_at, processed_at, updated_at
            ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, NOW())
            ON CONFLICT (account_id, shopify_order_id)
            DO UPDATE SET
                customer_id = EXCLUDED.customer_id,
                financial_status = EXCLUDED.financial_status,
                fulfillment_status = EXCLUDED.fulfillment_status,
                processed_at = EXCLUDED.processed_at,
                updated_at = NOW()
        """,
        account_id,
        str(shopify_order['id']),
        customer_id,
        shopify_order.get('order_number'),
        float(shopify_order.get('total_price', 0)),
        float(shopify_order.get('subtotal_price', 0)),
        float(shopify_order.get('total_tax', 0)),
        float(shopify_order.get('total_shipping_price', 0)),
        shopify_order.get('financial_status'),
        shopify_order.get('fulfillment_status'),
        shopify_order.get('currency', 'USD'),
        shopify_order.get('created_at'),
        shopify_order.get('processed_at')
        )

# Background sync worker
async def periodic_sync_worker():
    """Run periodic data sync for all active accounts"""
    while True:
        try:
            # Get accounts that need syncing
            accounts = await db.fetch_all("""
                SELECT * FROM accounts 
                WHERE status = 'active' 
                AND (updated_at < NOW() - INTERVAL '1 hour' OR updated_at IS NULL)
                ORDER BY updated_at ASC NULLS FIRST
                LIMIT 10
            """)
            
            sync_service = MVPDataSync()
            
            for account in accounts:
                try:
                    await sync_service.sync_account_data(account['id'])
                    # Update sync timestamp
                    await db.execute(
                        "UPDATE accounts SET updated_at = NOW() WHERE id = $1",
                        account['id']
                    )
                except Exception as e:
                    print(f"Sync failed for account {account['id']}: {e}")
            
            # Wait before next cycle
            await asyncio.sleep(300)  # 5 minutes
            
        except Exception as e:
            print(f"Sync worker error: {e}")
            await asyncio.sleep(60)  # Wait 1 minute on error
```