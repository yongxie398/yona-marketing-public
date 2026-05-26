from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import field_validator, model_validator, ValidationInfo, computed_field
from typing import List, Union, Optional
from pathlib import Path
from urllib.parse import quote_plus
import sys
import re

if sys.version_info >= (3, 11):
    from typing import Self
else:
    from typing_extensions import Self

class Settings(BaseSettings):
    PROJECT_NAME: str = "Yona Marketing"
    API_V1_STR: str = "/api/v1"
    SECRET_KEY: str
    BACKEND_CORS_ORIGINS: str = "http://localhost:3000,http://localhost:3001"
    
    # Database Configuration
    # Option 1: Direct DATABASE_URL (local PostgreSQL or Supabase direct connection)
    DATABASE_URL: str = "postgresql://postgres:postgres@localhost:5432/intelligent_sales_marketing"
    
    # Option 2: Supabase Connection Pooler (recommended for production)
    # Use these variables for Supabase connection pooler
    SUPABASE_DB_USER: str = ""
    SUPABASE_DB_PASSWORD: str = ""
    SUPABASE_DB_HOST: str = ""
    SUPABASE_DB_PORT: str = "6543"  # Transaction pooler port
    SUPABASE_DB_NAME: str = "postgres"
    
    # Option 3: Supabase URL and Key (for Supabase client libraries)
    SUPABASE_URL: str = ""
    SUPABASE_KEY: str = ""
    
    # Legacy flag for Supabase usage (deprecated, use DB_CONNECTION_MODE instead)
    USE_SUPABASE: bool = False
    
    # Connection mode: "local", "supabase-direct", "supabase-pooler"
    DB_CONNECTION_MODE: str = "local"
    
    # Multi-LLM Configuration
    # Development/Testing LLM (cost-effective)
    DEV_LLM_PROVIDER: str = "ollama-cloud"  # or "huggingface", "llama.cpp", "ollama-cloud"
    DEV_LLM_MODEL: str = "llama3"     # or "mistral", "phi"
    
    # Production LLM (quality-focused)
    PROD_LLM_PROVIDER: str = "gemini"
    PROD_LLM_MODEL: str = "gpt-4o"
    OPENAI_API_KEY: str = ""
    
    # Ollama Cloud Configuration
    OLLAMA_CLOUD_API_KEY: Optional[str] = None
    OLLAMA_CLOUD_BASE_URL: str = "https://ollama.com/api/"

    # Gemini Configuration
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.5-flash-lite"
    PROD_GEMINI_MODEL: str = "gemini-2.5-flash-lite"
    
    # Commenting out Anthropic API key as requested
    # ANTHROPIC_API_KEY: Optional[str] = None
    CLAUDE_MODEL: str = "claude-3-haiku-20240307"
    
    # SendGrid Configuration
    SENDGRID_API_KEY: Optional[str] = None
    
    # Resend Configuration
    RESEND_API_KEY: Optional[str] = None
    
    # AWS SES Configuration
    AWS_ACCESS_KEY_ID: Optional[str] = None
    AWS_SECRET_ACCESS_KEY: Optional[str] = None
    AWS_REGION: str = "us-east-1"  # Default region
    EMAIL_PROVIDER: str = "ses"  # Options: "resend", "sendgrid", "ses", "ses-lambda"
    
    # Lambda Email Service Configuration
    LAMBDA_EMAIL_ENDPOINT: Optional[str] = None  # Full URL of the Lambda function
    
    # Twilio Configuration
    TWILIO_ACCOUNT_SID: Optional[str] = None
    TWILIO_AUTH_TOKEN: Optional[str] = None
    TWILIO_PHONE_NUMBER: Optional[str] = None
    
    # Model selection strategy
    DEFAULT_LLM_TIER: str = "dev"
    AI_MAX_OUTPUT_TOKENS: int = 4096
    
    # Email Configuration
    DEFAULT_FROM_EMAIL: str = ""
    
    # Support Email Configuration
    SUPPORT_EMAIL: str = "support@yonamark.com"
    BILLING_EMAIL: str = "billing@yonamark.com"
    TECH_EMAIL: str = "tech@yonamark.com"
    ADMIN_EMAIL: str = "admin@yonamark.com"
    
    # Company Information (for CAN-SPAM compliance)
    COMPANY_NAME: str = "YonaMark"
    COMPANY_ADDRESS: str = "No. 6, Wanhui 2nd Street, Huangpu District, Guangzhou"
    
    # Help Center URL
    HELP_CENTER_URL: str = "/help"
    
    # JWT
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    ALGORITHM: str = "HS256"
    
    # API keys for external integrations (Shopify app, etc.)
    # Must be set via environment variable
    AI_SERVICE_API_KEY: str
    
    # Admin API Key for accessing admin-only endpoints (billing retry stats, etc.)
    # Generate a secure key and set in .env file
    ADMIN_API_KEY: Optional[str] = None
    
    # Redis Configuration
    REDIS_CLOUD_HOST: Optional[str] = ""
    REDIS_CLOUD_PORT: Optional[int] = 13583
    REDIS_CLOUD_USERNAME: Optional[str] = ""
    REDIS_CLOUD_PASSWORD: Optional[str] = ""
    REDIS_URL: str = ""
    REDIS_PASSWORD: Optional[str] = ""

    # Redis Feature Toggles
    # Set to True to use Redis for caching (falls back to in-memory if Redis unavailable)
    CACHE_USE_REDIS: bool = False
    # Set to True to use Redis for rate limiting (falls back to in-memory if Redis unavailable)
    RATE_LIMIT_USE_REDIS: bool = False
    
    # Environment detection - override with ENVIRONMENT=production in production
    ENVIRONMENT: str = "development"
    
    # Base URL - Public URL for the backend API
    # Used for tracking links, billing callbacks, and other external-facing URLs
    # In production: https://api.yonamark.com
    # In development with Cloudflare: https://shopify-dev-api.yonamark.com
    BASE_URL: str = "http://localhost:8000"
    
    # Frontend URL - Public URL for the frontend app
    # Used for redirects back to the app after OAuth/billing
    # In production: https://app.yonamark.com
    # In development with Cloudflare: https://revenue-dev.yonamark.com
    FRONTEND_URL: str = "http://localhost:3001"
    
    # Tracking Token Configuration
    # IMPORTANT: TRACKING_TOKEN_SECRET must be set in .env file and kept consistent
    # across server restarts, otherwise tracking links in sent emails will become invalid
    TRACKING_TOKEN_SECRET: str = ""  # Must be set in .env file
    TRACKING_TOKEN_EXPIRATION_DAYS: int = 7
    
    # Campaign Scheduler Configuration
    # How often to check for scheduled campaigns (in seconds)
    CAMPAIGN_SCHEDULER_INTERVAL: int = 60
    
    # Standalone Scheduler Mode
    # Set to True to disable embedded scheduler in main API server
    # When True, run scheduler separately: python scheduler_runner.py
    SCHEDULER_STANDALONE_MODE: bool = False
    
    # Subscription Sync Scheduler Configuration
    # How often to sync subscription state with Shopify (in seconds)
    # This ensures scheduled plan changes are applied even if webhooks fail
    DEFAULT_FREQUENCY_CAPS_DAILY: int = 1
    DEFAULT_FREQUENCY_CAPS_WEEKLY: int = 3

    SUBSCRIPTION_SYNC_INTERVAL: int = 300

    POST_PURCHASE_DELAY_DAYS: int = 0
    POST_PURCHASE_DELAY_HOURS: int = 0
    POST_PURCHASE_DELAY_MINUTES: int = 5

    CART_ABANDONMENT_DELAY_DAYS: int = 0
    CART_ABANDONMENT_DELAY_HOURS: int = 0
    CART_ABANDONMENT_DELAY_MINUTES: int = 5

    CHECKOUT_ABANDONMENT_DELAY_DAYS: int = 0
    CHECKOUT_ABANDONMENT_DELAY_HOURS: int = 0
    CHECKOUT_ABANDONMENT_DELAY_MINUTES: int = 5

    BROWSE_ABANDONMENT_DELAY_DAYS: int = 0
    BROWSE_ABANDONMENT_DELAY_HOURS: int = 0
    BROWSE_ABANDONMENT_DELAY_MINUTES: int = 5

    RE_ENGAGEMENT_DELAY_DAYS: int = 0
    RE_ENGAGEMENT_DELAY_HOURS: int = 0
    RE_ENGAGEMENT_DELAY_MINUTES: int = 5

    CAMPAIGN_OPTIMAL_HOUR_ALIGNMENT_ENABLED: bool = True

    # Re-engagement Trigger Service Configuration
    # How often to check for inactive customers (in hours)
    RE_ENGAGEMENT_CHECK_INTERVAL_HOURS: int = 24
    # Days of inactivity before triggering re-engagement campaign
    # V1.2: Changed from 30 to 45 — more aligned with industry best practice (45-90 days)
    RE_ENGAGEMENT_INACTIVITY_DAYS: int = 45
    # Maximum customers to process per re-engagement check run
    RE_ENGAGEMENT_BATCH_SIZE: int = 100

    # Campaign Threshold Configuration
    # Cooldown period after customer receives too many emails (in days)
    COOLDOWN_PERIOD_DAYS: int = 7
    # Minimum days between re-engagement emails for the same customer
    RE_ENGAGEMENT_SUPPRESSION_DAYS: int = 30
    # Minimum cart value (in dollars) to trigger cart/checkout abandonment
    CART_VALUE_MINIMUM: int = 10
    # Minimum product views to trigger browse abandonment
    PRODUCT_VIEW_MINIMUM: int = 2

    CAMPAIGN_DEDUP_CHECKOUT_ABANDONMENT_WINDOW_HOURS: int = 6
    CAMPAIGN_DEDUP_CART_ABANDONMENT_WINDOW_HOURS: int = 0
    CAMPAIGN_DEDUP_BROWSE_ABANDONMENT_WINDOW_HOURS: int = 0
    CAMPAIGN_DEDUP_POST_PURCHASE_WINDOW_HOURS: int = 0
    
    # Shopify Billing Configuration
    # BILLING_TEST_MODE=true: Force test mode for all billing (default in development)
    # BILLING_TEST_MODE=false: Use Shopify's partnerDevelopment flag to determine test mode
    BILLING_TEST_MODE: bool = True
    
    BILLING_CYCLE_RESET_ENABLED: bool = True
    
    # Shopify App Handle - used for constructing redirect URLs
    # This must match the app handle in Shopify Partner Dashboard
    SHOPIFY_APP_HANDLE: str = "yona-revenue-agent"
    
    # Shopify App Client ID - used for session token validation
    # Found in Shopify Partner Dashboard under App Setup > App credentials
    SHOPIFY_APP_CLIENT_ID: Optional[str] = None
    
    # Shopify App Secret - used for HS256 session token validation
    # Found in Shopify Partner Dashboard under App Setup > App credentials
    SHOPIFY_APP_SECRET: Optional[str] = None

    # Shopify API Key - same as SHOPIFY_APP_CLIENT_ID but matches the Next.js env var name
    # This ensures the backend uses the same credentials as the OAuth callback
    SHOPIFY_API_KEY: Optional[str] = None

    # Shopify API Secret - same as SHOPIFY_APP_SECRET but matches the Next.js env var name
    # This ensures the backend uses the same credentials as the OAuth callback
    SHOPIFY_API_SECRET: Optional[str] = None
    
    # Shopify Webhook Secret - used for verifying webhook signatures
    # Found in Shopify Partner Dashboard under App Setup > App credentials
    # This is different from SHOPIFY_APP_SECRET
    SHOPIFY_WEBHOOK_SECRET: Optional[str] = None
    
    # Shopify Partner API Configuration
    # Partner API token from Shopify Partner Dashboard
    SHOPIFY_PARTNER_API_TOKEN: Optional[str] = None
    # Partner Organization ID (found in Partner Dashboard URL)
    SHOPIFY_PARTNER_ORG_ID: Optional[str] = None
    # Partner App ID (GID format: gid://partners/App/12345678)
    SHOPIFY_PARTNER_APP_ID: Optional[str] = None
    # Partner API version
    SHOPIFY_PARTNER_API_VERSION: str = "2026-04"
    
    # Deprecated: Use BASE_URL instead
    # These properties are kept for backward compatibility
    @property
    def TRACKING_BASE_URL(self) -> str:
        """Deprecated: Use BASE_URL instead"""
        return self.BASE_URL

    @property
    def BILLING_CALLBACK_URL(self) -> str:
        """Deprecated: Use BASE_URL instead"""
        return self.BASE_URL

    @property
    def HELP_CENTER_FULL_URL(self) -> str:
        """Full URL to Help Center - combines FRONTEND_URL with HELP_CENTER_URL"""
        if self.HELP_CENTER_URL.startswith("http"):
            return self.HELP_CENTER_URL
        return f"{self.FRONTEND_URL.rstrip('/')}/{self.HELP_CENTER_URL.lstrip('/')}"
    
    @computed_field
    @property
    def cors_origins(self) -> List[str]:
        if not self.BACKEND_CORS_ORIGINS:
            return []
        try:
            import json
            parsed = json.loads(self.BACKEND_CORS_ORIGINS)
            if isinstance(parsed, list):
                return [str(item).strip() for item in parsed if str(item).strip()]
        except (json.JSONDecodeError, ValueError):
            pass
        return [origin.strip() for origin in self.BACKEND_CORS_ORIGINS.split(',') if origin.strip()]
    
    model_config = SettingsConfigDict(
        case_sensitive=True,
        env_file=Path(__file__).parent.parent.parent / ".env"  # Path to .env file
    )

    @model_validator(mode='after')
    def set_database_url(self) -> Self:
        """Set DATABASE_URL based on DB_CONNECTION_MODE after all fields are loaded"""
        import logging
        logger = logging.getLogger(__name__)

        if self.DB_CONNECTION_MODE == 'supabase-pooler':
            if all([self.SUPABASE_DB_USER, self.SUPABASE_DB_PASSWORD, self.SUPABASE_DB_HOST]):
                self.DATABASE_URL = f"postgresql+psycopg2://{quote_plus(self.SUPABASE_DB_USER)}:{quote_plus(self.SUPABASE_DB_PASSWORD)}@{self.SUPABASE_DB_HOST}:{self.SUPABASE_DB_PORT}/{self.SUPABASE_DB_NAME}?sslmode=require"
        elif self.DB_CONNECTION_MODE == 'supabase-direct':
            if all([self.SUPABASE_DB_USER, self.SUPABASE_DB_PASSWORD, self.SUPABASE_DB_HOST]):
                self.DATABASE_URL = f"postgresql+psycopg2://{quote_plus(self.SUPABASE_DB_USER)}:{quote_plus(self.SUPABASE_DB_PASSWORD)}@{self.SUPABASE_DB_HOST}:{self.SUPABASE_DB_PORT}/{self.SUPABASE_DB_NAME}?sslmode=require"

        masked_url = self.DATABASE_URL
        try:
            if '://' in masked_url:
                scheme, rest = masked_url.split('://', 1)
                if '@' in rest:
                    auth_part, host_part = rest.split('@', 1)
                    if ':' in auth_part:
                        user, password = auth_part.split(':', 1)
                        if len(password) > 4:
                            masked_password = password[:2] + '***' + password[-2:]
                        else:
                            masked_password = '***'
                        masked_url = f"{scheme}://{user}:{masked_password}@{host_part}"
        except Exception:
            pass

        logger.info(f"[DB CONFIG] DB_CONNECTION_MODE={self.DB_CONNECTION_MODE}")
        logger.info(f"[DB CONFIG] SUPABASE_DB_USER={self.SUPABASE_DB_USER}")
        logger.info(f"[DB CONFIG] DATABASE_URL={masked_url}")

        return self

    @model_validator(mode='after')
    def validate_production_llm_keys(self) -> Self:
        """Validate LLM API keys are set in production environment"""
        if self.ENVIRONMENT == 'production':
            if not self.GEMINI_API_KEY:
                raise ValueError('GEMINI_API_KEY must be set in production (Gemini is the default prod provider)')
            if self.PROD_LLM_PROVIDER == 'openai' and not self.OPENAI_API_KEY:
                raise ValueError('OPENAI_API_KEY must be set when PROD_LLM_PROVIDER is "openai" in production')
            if self.PROD_LLM_PROVIDER == 'gemini' and not self.OPENAI_API_KEY:
                print("WARNING: OPENAI_API_KEY is not set. OpenAI will not be available as a fallback provider in production.")
        return self

    @field_validator('TRACKING_TOKEN_SECRET')
    @classmethod
    def tracking_token_secret_validator(cls, v: str, info: ValidationInfo) -> str:
        """Validate TRACKING_TOKEN_SECRET and generate if not set (with warning)"""
        if not v:
            # Generate a new secret for this session
            # WARNING: This will invalidate all existing tracking links!
            import secrets
            new_secret = secrets.token_urlsafe(32)
            print("WARNING: TRACKING_TOKEN_SECRET not set in .env file!")
            print("WARNING: A new random secret has been generated for this session.")
            print("WARNING: All existing tracking links in sent emails will be INVALID!")
            print(f"WARNING: Add this to your .env file to fix: TRACKING_TOKEN_SECRET={new_secret}")
            return new_secret
        return v
    
    @field_validator('SECRET_KEY')
    @classmethod
    def secret_key_validator(cls, v: str, info: ValidationInfo) -> str:
        """Validate SECRET_KEY must be at least 32 characters in all environments"""
        if len(v) < 32:
            raise ValueError('SECRET_KEY must be at least 32 characters long')
        return v
    
    @field_validator('AI_SERVICE_API_KEY')
    @classmethod
    def ai_service_api_key_validator(cls, v: str, info: ValidationInfo) -> str:
        """Validate AI_SERVICE_API_KEY must be set and at least 32 characters"""
        if not v:
            raise ValueError('AI_SERVICE_API_KEY must be set')
        if len(v) < 32:
            raise ValueError('AI_SERVICE_API_KEY must be at least 32 characters long')
        return v
    
    @field_validator('DATABASE_URL')
    @classmethod
    def database_url_validator(cls, v: str, info: ValidationInfo) -> str:
        """Validate database configuration and build Supabase URL if needed"""
        mode = info.data.get('DB_CONNECTION_MODE', 'local')
        
        if mode == 'supabase-pooler':
            user = info.data.get('SUPABASE_DB_USER', '')
            password = info.data.get('SUPABASE_DB_PASSWORD', '')
            host = info.data.get('SUPABASE_DB_HOST', '')
            port = info.data.get('SUPABASE_DB_PORT', '6543')
            dbname = info.data.get('SUPABASE_DB_NAME', 'postgres')
            
            if not all([user, password, host]):
                raise ValueError('SUPABASE_DB_USER, SUPABASE_DB_PASSWORD, and SUPABASE_DB_HOST must be set when DB_CONNECTION_MODE is "supabase-pooler"')
            
            return f"postgresql+psycopg2://{quote_plus(user)}:{quote_plus(password)}@{host}:{port}/{dbname}?sslmode=require"
        
        elif mode == 'supabase-direct':
            user = info.data.get('SUPABASE_DB_USER', '')
            password = info.data.get('SUPABASE_DB_PASSWORD', '')
            host = info.data.get('SUPABASE_DB_HOST', '')
            port = info.data.get('SUPABASE_DB_PORT', '5432')
            dbname = info.data.get('SUPABASE_DB_NAME', 'postgres')
            
            if not all([user, password, host]):
                raise ValueError('SUPABASE_DB_USER, SUPABASE_DB_PASSWORD, and SUPABASE_DB_HOST must be set when DB_CONNECTION_MODE is "supabase-direct"')
            
            return f"postgresql+psycopg2://{quote_plus(user)}:{quote_plus(password)}@{host}:{port}/{dbname}?sslmode=require"
        
        # For local mode, just validate URL is present
        if not v:
            raise ValueError('DATABASE_URL must be set')
            
        return v
    
    @field_validator('OPENAI_API_KEY')
    @classmethod
    def openai_api_key_validator(cls, v: str, info: ValidationInfo) -> str:
        """Validate OpenAI API key for production"""
        if info.data.get('PROD_LLM_PROVIDER') == 'openai' and not v:
            print("WARNING: OPENAI_API_KEY is not set but PROD_LLM_PROVIDER is 'openai'. OpenAI will not be available.")
        return v
    
    @field_validator('OLLAMA_CLOUD_API_KEY')
    @classmethod
    def ollama_cloud_api_key_validator(cls, v: Optional[str], info: ValidationInfo) -> Optional[str]:
        if info.data.get('DEV_LLM_PROVIDER') == 'ollama-cloud' and not v:
            if info.data.get('ENVIRONMENT') != 'production':
                print("WARNING: OLLAMA_CLOUD_API_KEY is not set. Ollama Cloud features will not work.")
                print("WARNING: Set OLLAMA_CLOUD_API_KEY or change DEV_LLM_PROVIDER to disable this warning.")
        return v

    @field_validator('GEMINI_API_KEY')
    @classmethod
    def gemini_api_key_validator(cls, v: str, info: ValidationInfo) -> str:
        if info.data.get('PROD_LLM_PROVIDER') == 'gemini' and not v:
            print("WARNING: GEMINI_API_KEY is not set. Gemini features will not work.")
        if info.data.get('DEV_LLM_PROVIDER') == 'gemini' and not v:
            print("WARNING: GEMINI_API_KEY is not set. Set GEMINI_API_KEY or change DEV_LLM_PROVIDER to disable this warning.")
        return v
    
    @field_validator('DEFAULT_FROM_EMAIL')
    @classmethod
    def default_from_email_validator(cls, v: str, info: ValidationInfo) -> str:
        """Validate default from email for production"""
        if info.data.get('ENVIRONMENT') == 'production' and not v:
            raise ValueError('DEFAULT_FROM_EMAIL must be set in production')
        return v
    
    @field_validator('BILLING_TEST_MODE')
    @classmethod
    def billing_test_mode_validator(cls, v: bool, info: ValidationInfo) -> bool:
        """Warn when BILLING_TEST_MODE is True in production"""
        if info.data.get('ENVIRONMENT') == 'production' and v:
            print("WARNING: BILLING_TEST_MODE is True in production! Merchants will NOT be charged.")
            print("WARNING: Set BILLING_TEST_MODE=false in production to enable real billing.")
        return v

    @field_validator('SHOPIFY_APP_SECRET')
    @classmethod
    def shopify_app_secret_validator(cls, v: Optional[str], info: ValidationInfo) -> Optional[str]:
        """Validate SHOPIFY_APP_SECRET is set in production"""
        if info.data.get('ENVIRONMENT') == 'production' and not v:
            raise ValueError('SHOPIFY_APP_SECRET must be set in production for session token validation')
        return v

    @field_validator('SHOPIFY_WEBHOOK_SECRET')
    @classmethod
    def shopify_webhook_secret_validator(cls, v: Optional[str], info: ValidationInfo) -> Optional[str]:
        """Validate SHOPIFY_WEBHOOK_SECRET is set in production"""
        if not v:
            app_secret = info.data.get('SHOPIFY_APP_SECRET')
            if app_secret:
                import logging
                logging.getLogger(__name__).info("SHOPIFY_WEBHOOK_SECRET not set, falling back to SHOPIFY_APP_SECRET")
                return app_secret
            if info.data.get('ENVIRONMENT') == 'production':
                raise ValueError('SHOPIFY_WEBHOOK_SECRET must be set in production for webhook verification')
        return v

    @field_validator('SHOPIFY_APP_CLIENT_ID')
    @classmethod
    def shopify_app_client_id_validator(cls, v: Optional[str], info: ValidationInfo) -> Optional[str]:
        """Validate SHOPIFY_APP_CLIENT_ID is set in production"""
        if info.data.get('ENVIRONMENT') == 'production' and not v:
            raise ValueError('SHOPIFY_APP_CLIENT_ID must be set in production for session token validation')
        return v

    @field_validator('BASE_URL')
    @classmethod
    def base_url_validator(cls, v: str, info: ValidationInfo) -> str:
        """Validate BASE_URL is not localhost or dev URL in production"""
        if info.data.get('ENVIRONMENT') == 'production' and ('localhost' in v or '127.0.0.1' in v):
            raise ValueError('BASE_URL must not be localhost in production. Set to your public API URL (e.g., https://revenue-api.yonamark.com)')
        if info.data.get('ENVIRONMENT') == 'production' and '-dev' in v:
            raise ValueError('BASE_URL must not contain "-dev" in production. Current value: {}. Set to your production API URL (e.g., https://revenue-api.yonamark.com)'.format(v))
        return v

    @field_validator('FRONTEND_URL')
    @classmethod
    def frontend_url_validator(cls, v: str, info: ValidationInfo) -> str:
        """Validate FRONTEND_URL is not localhost or dev URL in production"""
        if info.data.get('ENVIRONMENT') == 'production' and ('localhost' in v or '127.0.0.1' in v):
            raise ValueError('FRONTEND_URL must not be localhost in production. Set to your public frontend URL (e.g., https://app.yonamark.com)')
        if info.data.get('ENVIRONMENT') == 'production' and '-dev' in v:
            raise ValueError('FRONTEND_URL must not contain "-dev" in production. Current value: {}. Set to your production frontend URL (e.g., https://revenue.yonamark.com)'.format(v))
        return v

    @field_validator('DEFAULT_LLM_TIER')
    @classmethod
    def default_llm_tier_validator(cls, v: str, info: ValidationInfo) -> str:
        """Warn when DEFAULT_LLM_TIER is dev in production"""
        if info.data.get('ENVIRONMENT') == 'production' and v == 'dev':
            print("WARNING: DEFAULT_LLM_TIER is 'dev' in production. Consider using 'prod' for better AI quality.")
        return v

settings = Settings()