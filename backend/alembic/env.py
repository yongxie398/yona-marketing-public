from logging.config import fileConfig
import os
import sys
from urllib.parse import quote_plus

# Add the app directory to the path
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from sqlalchemy import engine_from_config, create_engine
from sqlalchemy import pool

from alembic import context

# Load environment variables from .env file
from dotenv import load_dotenv
load_dotenv()

# Import models for autogenerate support
from app.db import Base
from app.models.store_sqlalchemy import Store
from app.models.tenant_sqlalchemy import Tenant
from app.models.billing import (
    Plan, Subscription, 
    Invoice, BillingEvent, StoreBillingSummary,
    RefundRequest, RefundPolicy, CancellationRequest
)
from app.models.store_billing_quota import StoreBillingQuota
from app.models.analytics import RevenueAttributionSQL
from app.models.email_preference import EmailPreference, UnsubscribeLog

# this is the Alembic Config object, which provides
# access to the values within the .ini file in use.
config = context.config

# Dynamically set the database URL from environment variables
def get_database_url():
    """Get database URL from environment variables."""
    db_mode = os.getenv("DB_CONNECTION_MODE", "local")
    
    if db_mode == "supabase-pooler":
        user = os.getenv("SUPABASE_DB_USER")
        password = os.getenv("SUPABASE_DB_PASSWORD")
        host = os.getenv("SUPABASE_DB_HOST")
        port = os.getenv("SUPABASE_DB_PORT", "6543")
        dbname = os.getenv("SUPABASE_DB_NAME", "postgres")
        return f"postgresql+psycopg2://{quote_plus(user)}:{quote_plus(password)}@{host}:{port}/{dbname}?sslmode=require"
    elif db_mode == "supabase-direct":
        user = os.getenv("SUPABASE_DB_USER")
        password = os.getenv("SUPABASE_DB_PASSWORD")
        host = os.getenv("SUPABASE_DB_HOST")
        port = os.getenv("SUPABASE_DB_PORT", "5432")
        dbname = os.getenv("SUPABASE_DB_NAME", "postgres")
        return f"postgresql+psycopg2://{quote_plus(user)}:{quote_plus(password)}@{host}:{port}/{dbname}?sslmode=require"
    else:
        # Local development
        return os.getenv("DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/intelligent_sales_marketing")

# Override the sqlalchemy.url in the config
config.set_main_option("sqlalchemy.url", get_database_url())

# Interpret the config file for Python logging.
# This line sets up loggers basically.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# add your model's MetaData object here
# for 'autogenerate' support
target_metadata = Base.metadata

# other values from the config, defined by the needs of env.py,
# can be acquired:
# my_important_option = config.get_main_option("my_important_option")
# ... etc.


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode.

    This configures the context with just a URL
    and not an Engine, though an Engine is acceptable
    here as well.  By skipping the Engine creation
    we don't even need a DBAPI to be available.

    Calls to context.execute() here emit the given string to the
    script output.

    """
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode.

    In this scenario we need to create an Engine
    and associate a connection with the context.

    """
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection, target_metadata=target_metadata
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
