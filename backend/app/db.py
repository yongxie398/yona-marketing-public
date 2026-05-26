from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker, declarative_base
from sqlalchemy.pool import NullPool, QueuePool
from sqlalchemy.exc import DisconnectionError, OperationalError
from app.core.config import settings
import logging

logger = logging.getLogger(__name__)

def _log_pool_status(pool):
    try:
        logger.info(
            f"[DB POOL] status: size={pool.size()}, "
            f"checked_in={pool.checkedin()}, "
            f"checked_out={pool.checkedout()}, "
            f"overflow={pool.overflow()}, "
            f"invalidated={pool.invalidated if hasattr(pool, 'invalidated') else 'N/A'}"
        )
    except Exception:
        pass

def _on_connect(dbapi_conn, connection_record):
    connection_record.info['connected_at'] = __import__('time').time()

def _on_checkout(dbapi_conn, connection_record, connection_proxy):
    if hasattr(connection_record, 'info') and 'connected_at' in connection_record.info:
        age = __import__('time').time() - connection_record.info['connected_at']
        if age > 600:
            logger.warning(f"[DB POOL] Checkout connection aged {age:.0f}s (max 600s), recycling")

def _on_checkin(dbapi_conn, connection_record):
    pass

if settings.DB_CONNECTION_MODE == "supabase-pooler":
    engine = create_engine(
        settings.DATABASE_URL,
        echo=False,
        poolclass=QueuePool,
        pool_size=5,
        max_overflow=10,
        pool_pre_ping=True,
        pool_recycle=300,
        pool_timeout=30,
        pool_reset_on_return="rollback",
        connect_args={
            "sslmode": "require",
            "connect_timeout": 10,
        }
    )
    event.listen(engine, "connect", _on_connect)
    event.listen(engine, "checkout", _on_checkout)
    event.listen(engine, "checkin", _on_checkin)
    logger.info(f"Database engine configured for supabase-pooler: pool_size=5, max_overflow=10, pool_recycle=300s")
elif settings.DB_CONNECTION_MODE == "supabase-direct":
    engine = create_engine(
        settings.DATABASE_URL,
        echo=False,
        poolclass=QueuePool,
        pool_size=10,
        max_overflow=20,
        pool_pre_ping=True,
        pool_recycle=600,
        pool_timeout=30,
        pool_reset_on_return="rollback",
        connect_args={
            "sslmode": "require",
            "connect_timeout": 10,
            "options": "-c statement_timeout=30000 -c lc_messages=en_US.UTF-8"
        }
    )
    event.listen(engine, "connect", _on_connect)
    event.listen(engine, "checkout", _on_checkout)
    logger.info(f"Database engine configured for supabase-direct: pool_size=10, max_overflow=20, pool_recycle=600s")
else:
    engine = create_engine(
        settings.DATABASE_URL,
        echo=settings.ENVIRONMENT == "development",
        pool_size=10,
        max_overflow=20,
        pool_timeout=30,
        pool_recycle=3600,
        pool_pre_ping=True,
        connect_args={
            "options": "-c lc_messages=en_US.UTF-8"
        }
    )
    logger.info(f"Database engine configured for local development: pool_size=10, max_overflow=20, echo={settings.ENVIRONMENT == 'development'}")

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    except OperationalError as e:
        logger.error(f"[DB POOL] OperationalError in get_db: {e}")
        if "password authentication failed" in str(e):
            logger.error("[DB POOL] Auth failure - disposing entire pool to force reconnection")
            engine.dispose()
        raise
    except DisconnectionError as e:
        logger.error(f"[DB POOL] DisconnectionError in get_db: {e}")
        engine.dispose()
        raise
    finally:
        db.close()

def log_pool_status():
    _log_pool_status(engine.pool)

def dispose_pool():
    logger.warning("[DB POOL] Disposing entire connection pool")
    engine.dispose()
    logger.info("[DB POOL] Pool disposed - new connections will be created on demand")
