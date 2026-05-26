"""
Unit Tests: Token Refresh Robustness & Default Email Preferences

Covers:
- ShopifyTokenService.ensure_token_for_scheduling_window() — proactive token refresh
- token_refresh_scheduler.py — ACCESS_TOKEN_REFRESH_AHEAD_MINUTES = 120
- DatabaseService.create_default_email_preferences() — default preferences on customer creation

Run: python -m pytest tests/unit/test_token_refresh_and_email_preferences.py -v
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime, timedelta, timezone
from uuid import uuid4


# =============================================================================
# Test Group 1: ShopifyTokenService.ensure_token_for_scheduling_window
# =============================================================================


@pytest.mark.asyncio
async def test_ensure_token_not_expired_returns_current():
    from app.services.shopify_token_service import ShopifyTokenService

    mock_store = MagicMock()
    mock_store.id = uuid4()
    mock_store.access_token = "current_valid_token"
    mock_store.shopify_access_token_expires_at = datetime.now(timezone.utc) + timedelta(hours=5)

    with patch.object(ShopifyTokenService, "_get_store", return_value=mock_store):
        result = await ShopifyTokenService.ensure_token_for_scheduling_window(mock_store.id, window_hours=2)

    assert result == "current_valid_token"


@pytest.mark.asyncio
async def test_ensure_token_expiring_within_window_triggers_refresh():
    from app.services.shopify_token_service import ShopifyTokenService

    mock_store = MagicMock()
    mock_store.id = uuid4()
    mock_store.access_token = "expiring_token"
    mock_store.shopify_access_token_expires_at = datetime.now(timezone.utc) + timedelta(minutes=90)

    with patch.object(ShopifyTokenService, "_get_store", return_value=mock_store):
        with patch.object(ShopifyTokenService, "get_valid_access_token", new_callable=AsyncMock, return_value="refreshed_token") as mock_refresh:
            result = await ShopifyTokenService.ensure_token_for_scheduling_window(mock_store.id, window_hours=2)

    mock_refresh.assert_called_once_with(mock_store.id)
    assert result == "refreshed_token"


@pytest.mark.asyncio
async def test_ensure_token_expired_triggers_refresh():
    from app.services.shopify_token_service import ShopifyTokenService

    mock_store = MagicMock()
    mock_store.id = uuid4()
    mock_store.access_token = "expired_token"
    mock_store.shopify_access_token_expires_at = datetime.now(timezone.utc) - timedelta(minutes=10)

    with patch.object(ShopifyTokenService, "_get_store", return_value=mock_store):
        with patch.object(ShopifyTokenService, "get_valid_access_token", new_callable=AsyncMock, return_value="refreshed_token") as mock_refresh:
            result = await ShopifyTokenService.ensure_token_for_scheduling_window(mock_store.id, window_hours=2)

    mock_refresh.assert_called_once_with(mock_store.id)
    assert result == "refreshed_token"


@pytest.mark.asyncio
async def test_ensure_token_no_expiry_returns_current():
    from app.services.shopify_token_service import ShopifyTokenService

    mock_store = MagicMock()
    mock_store.id = uuid4()
    mock_store.access_token = "legacy_token"
    mock_store.shopify_access_token_expires_at = None

    with patch.object(ShopifyTokenService, "_get_store", return_value=mock_store):
        result = await ShopifyTokenService.ensure_token_for_scheduling_window(mock_store.id, window_hours=2)

    assert result == "legacy_token"


@pytest.mark.asyncio
async def test_ensure_token_store_not_found_raises():
    from app.services.shopify_token_service import ShopifyTokenService

    with patch.object(ShopifyTokenService, "_get_store", return_value=None):
        with pytest.raises(ValueError, match="Store .* not found"):
            await ShopifyTokenService.ensure_token_for_scheduling_window(uuid4(), window_hours=2)


def test_refresh_ahead_minutes_is_120():
    from app.services.token_refresh_scheduler import ACCESS_TOKEN_REFRESH_AHEAD_MINUTES

    assert ACCESS_TOKEN_REFRESH_AHEAD_MINUTES == 120, (
        f"Expected ACCESS_TOKEN_REFRESH_AHEAD_MINUTES=120, got {ACCESS_TOKEN_REFRESH_AHEAD_MINUTES}"
    )


# =============================================================================
# Test Group 2: DatabaseService.create_default_email_preferences
# =============================================================================


@pytest.mark.asyncio
async def test_create_default_email_preferences_inserts_record():
    from app.services.database_service import DatabaseService

    customer_id = uuid4()
    store_id = uuid4()

    mock_session = MagicMock()
    mock_result = MagicMock()
    mock_session.execute.return_value = mock_result
    mock_session.commit = MagicMock()

    mock_engine = MagicMock()
    mock_session_ctx = MagicMock()
    mock_session_ctx.__enter__ = MagicMock(return_value=mock_session)
    mock_session_ctx.__exit__ = MagicMock(return_value=False)

    with patch.object(DatabaseService, "get_engine", return_value=mock_engine):
        with patch("app.services.database_service.Session", return_value=mock_session_ctx):
            await DatabaseService.create_default_email_preferences(customer_id, store_id)

    mock_session.execute.assert_called_once()
    call_args = mock_session.execute.call_args
    sql_text = str(call_args[0][0])
    assert "INSERT INTO email_preferences" in sql_text
    assert "ON CONFLICT" in sql_text
    assert "DO NOTHING" in sql_text

    params = call_args[0][1] if len(call_args[0]) > 1 else call_args[1]
    assert params["customer_id"] == str(customer_id)
    assert params["store_id"] == str(store_id)


@pytest.mark.asyncio
async def test_create_customer_calls_create_default_email_preferences():
    from app.services.database_service import DatabaseService
    from app.models.customer import CustomerCreate

    customer_id = uuid4()
    store_id = uuid4()

    mock_customer = MagicMock()
    mock_customer.id = customer_id
    mock_customer.store_id = store_id

    with patch.object(DatabaseService, "create_default_email_preferences", new_callable=AsyncMock) as mock_prefs:
        with patch("app.services.database_service.run_in_threadpool", new_callable=AsyncMock, return_value=mock_customer):
            result = await DatabaseService.create_customer(
                CustomerCreate(
                    store_id=store_id,
                    external_customer_id="ext-123",
                    email="test@example.com",
                    first_name="Test",
                    last_name="User",
                )
            )

        mock_prefs.assert_called_once_with(customer_id, store_id)
        assert result == mock_customer


@pytest.mark.asyncio
async def test_create_customer_preferences_failure_doesnt_block():
    from app.services.database_service import DatabaseService
    from app.models.customer import CustomerCreate

    customer_id = uuid4()
    store_id = uuid4()

    mock_customer = MagicMock()
    mock_customer.id = customer_id
    mock_customer.store_id = store_id

    with patch.object(DatabaseService, "create_default_email_preferences", new_callable=AsyncMock, side_effect=Exception("DB error")):
        with patch("app.services.database_service.run_in_threadpool", new_callable=AsyncMock, return_value=mock_customer):
            result = await DatabaseService.create_customer(
                CustomerCreate(
                    store_id=store_id,
                    external_customer_id="ext-123",
                    email="test@example.com",
                    first_name="Test",
                    last_name="User",
                )
            )

        assert result == mock_customer
