from functools import wraps
from typing import Callable, TypeVar
from sqlalchemy.exc import OperationalError
import logging
import time
import random

logger = logging.getLogger(__name__)

T = TypeVar('T')


def retry_on_lock_timeout(
    max_retries: int = 3,
    base_delay: float = 0.1,
    max_delay: float = 2.0,
    exponential_base: float = 2.0
) -> Callable[[Callable[..., T]], Callable[..., T]]:
    """Decorator to retry function on PostgreSQL lock timeout.
    
    Uses exponential backoff with jitter to avoid thundering herd.
    
    Args:
        max_retries: Maximum number of retry attempts
        base_delay: Initial delay between retries in seconds
        max_delay: Maximum delay between retries in seconds
        exponential_base: Base for exponential backoff calculation
    
    Returns:
        Decorated function that retries on lock timeout
    """
    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        @wraps(func)
        def wrapper(*args, **kwargs) -> T:
            last_exception = None
            
            for attempt in range(max_retries + 1):
                try:
                    return func(*args, **kwargs)
                except OperationalError as e:
                    last_exception = e
                    error_str = str(e).lower()
                    
                    is_lock_timeout = (
                        'querycanceled' in error_str or
                        'canceling statement due to statement timeout' in error_str or
                        'could not obtain lock' in error_str
                    )
                    
                    if not is_lock_timeout or attempt >= max_retries:
                        raise
                    
                    delay = min(base_delay * (exponential_base ** attempt), max_delay)
                    jitter = random.uniform(0, delay * 0.1)
                    total_delay = delay + jitter
                    
                    logger.warning(
                        f"Lock timeout in {func.__name__} (attempt {attempt + 1}/{max_retries + 1}), "
                        f"retrying in {total_delay:.3f}s: {e}"
                    )
                    time.sleep(total_delay)
            
            raise last_exception
        
        return wrapper
    return decorator
