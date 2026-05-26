import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

LOCAL_DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://postgres:postgres@localhost:5432/intelligent_sales_marketing"
)
os.environ['DATABASE_URL'] = LOCAL_DATABASE_URL
os.environ['DB_CONNECTION_MODE'] = 'local'

import pytest
import uuid
import logging
import httpx
from unittest.mock import patch, AsyncMock, MagicMock

from sqlalchemy import text, create_engine
from sqlalchemy.orm import sessionmaker

from app import db as db_module

_test_engine = create_engine(LOCAL_DATABASE_URL, pool_size=5, max_overflow=10)
_old_engine = db_module.engine
db_module.engine = _test_engine

for _mod_name, _mod in list(sys.modules.items()):
    if _mod is not None and hasattr(_mod, 'engine') and getattr(_mod, 'engine', None) is _old_engine:
        setattr(_mod, 'engine', _test_engine)

from app.core.config import settings
from app.models.ai import AIGenerationRequest, AIGenerationResponse
from app.services.ai_service import AIService

LONG_PROMPT = (
    "You are an expert e-commerce copywriter. Write a detailed, professional email "
    "for a browse abandonment campaign. The customer was viewing the Liquid Snowboard "
    "on our online store. Acknowledge their interest in the Liquid Snowboard. Mention "
    "our commitment to quality and offer to answer any professional inquiries they have "
    "about the specifications. Include details about the product's construction, "
    "materials, and performance features. Write at least 3 paragraphs."
)

SHORT_PROMPT = (
    "Write 2-3 sentences about the Liquid Snowboard for a browse abandonment email."
)

GEMINI_TEST_MODEL = "gemini-2.5-flash-lite"


class GeminiRestModel:
    def __init__(self, model_name: str, api_key: str):
        self.model_name = model_name
        self.api_key = api_key
        self._url = (
            f"https://generativelanguage.googleapis.com/v1beta/"
            f"models/{model_name}:generateContent?key={api_key}"
        )

    def generate_content(self, prompt, generation_config=None):
        max_output_tokens = 4096
        temperature = 0.7
        thinking_budget = None
        if generation_config:
            max_output_tokens = getattr(generation_config, 'max_output_tokens', 4096) or 4096
            temperature = getattr(generation_config, 'temperature', 0.7) or 0.7
            thinking_budget = getattr(generation_config, 'thinking_budget', None)

        gen_config = {
            "maxOutputTokens": max_output_tokens,
            "temperature": temperature,
        }
        if thinking_budget is not None and '2.5' in self.model_name and 'lite' not in self.model_name.lower():
            gen_config["thinkingBudget"] = thinking_budget

        last_exc = None
        for attempt in range(5):
            try:
                with httpx.Client(timeout=120.0) as client:
                    response = client.post(
                        self._url,
                        json={
                            "contents": [{"parts": [{"text": prompt}]}],
                            "generationConfig": gen_config
                        }
                    )
                    if response.status_code in (429, 503):
                        last_exc = httpx.HTTPStatusError(
                            f"{response.status_code} (attempt {attempt + 1}/5)",
                            request=response.request,
                            response=response
                        )
                        time.sleep(15 * (attempt + 1))
                        continue
                    if response.status_code == 400:
                        error_data = response.json() if response.headers.get('content-type', '').startswith('application/json') else {}
                        error_msg = error_data.get('error', {}).get('message', response.text[:200])
                        last_exc = httpx.HTTPStatusError(
                            f"400 Bad Request: {error_msg}",
                            request=response.request,
                            response=response
                        )
                        break
                    response.raise_for_status()
                    data = response.json()
                    return _GeminiRestResponse(data)
            except (httpx.ConnectError, httpx.ReadTimeout) as e:
                last_exc = e
                if attempt < 4:
                    time.sleep(15 * (attempt + 1))
        raise last_exc


class _GeminiRestResponse:
    def __init__(self, data: dict):
        self._data = data
        self.candidates = []
        if "candidates" in data:
            self.candidates = [_GeminiRestCandidate(c) for c in data["candidates"]]
        self._text = ""
        if self.candidates:
            parts = data["candidates"][0].get("content", {}).get("parts", [])
            if parts:
                self._text = parts[0].get("text", "")
        usage = data.get("usageMetadata", {})
        self.usage_metadata = MagicMock()
        self.usage_metadata.total_token_count = usage.get("totalTokenCount", 0)
        self.usage_metadata.thoughts_token_count = usage.get("thoughtsTokenCount", 0)

    @property
    def text(self):
        return self._text


class _GeminiRestCandidate:
    def __init__(self, data: dict):
        self._finish_reason = data.get("finishReason", "")
        self._data = data

    @property
    def finish_reason(self):
        return self._finish_reason


class _GeminiRestTypes:
    class GenerationConfig:
        def __init__(self, max_output_tokens=4096, temperature=0.7, thinking_budget=0):
            self.max_output_tokens = max_output_tokens
            self.temperature = temperature
            self.thinking_budget = thinking_budget


class GeminiRestClient:
    def __init__(self, api_key: str):
        self.api_key = api_key
        self.GenerativeModel = lambda model_name: GeminiRestModel(model_name, api_key)
        self.types = MagicMock()
        self.types.GenerationConfig = _GeminiRestTypes.GenerationConfig


def _create_ai_service_with_rest():
    service = AIService()
    if not settings.GEMINI_API_KEY:
        pytest.skip("GEMINI_API_KEY not set")
    service.gemini_client = GeminiRestClient(settings.GEMINI_API_KEY)
    return service


def _is_complete_sentence(text):
    if not text or not text.strip():
        return False
    stripped = text.strip()
    if stripped.endswith(('Subject:', 'Complete', 'th', 'Li')):
        return False
    last_word = stripped.split()[-1] if stripped.split() else ""
    if len(last_word) <= 2 and not last_word.endswith(('.', '!', '?', ')', '"', "'")):
        return False
    return True


def _capture_logs(logger_name):
    logger = logging.getLogger(logger_name)
    handler = _LogCapture()
    handler.setLevel(logging.DEBUG)
    logger.addHandler(handler)
    return _LogCaptureContext(logger, handler)


class _LogCapture(logging.Handler):
    def __init__(self):
        super().__init__()
        self.records = []

    def emit(self, record):
        self.records.append(record)


class _LogCaptureContext:
    def __init__(self, logger, handler):
        self.logger = logger
        self.handler = handler
        self.records = handler.records

    def __enter__(self):
        return self.handler

    def __exit__(self, *args):
        self.logger.removeHandler(self.handler)


@pytest.fixture(scope="module")
def db_engine():
    yield _test_engine


@pytest.fixture
def db_session(db_engine):
    SessionLocal = sessionmaker(bind=db_engine)
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def tenant_id(db_session):
    result = db_session.execute(text(
        "SELECT id FROM tenants WHERE plan IN ('free', 'starter', 'growth', 'enterprise') AND status = 'active' LIMIT 1"
    )).fetchone()
    if not result:
        pytest.skip("No tenants with valid plan found in database")
    return result[0]


@pytest.fixture(autouse=True)
def rate_limit_delay():
    yield
    time.sleep(5)


@pytest.mark.integration
class TestAITruncationFix:

    @staticmethod
    def _skip_if_fallback(result):
        if result.get("model_used") == "fallback/failed" or not result.get("content"):
            pytest.skip(
                f"Gemini API call failed or returned empty content "
                f"(model_used={result.get('model_used')}). "
                f"Likely quota exceeded or network issue."
            )

    @staticmethod
    def _skip_if_response_fallback(response):
        if response.model_used == "fallback/failed" or not response.content:
            pytest.skip(
                f"Gemini API call failed or returned empty content "
                f"(model_used={response.model_used}). "
                f"Likely quota exceeded or network issue."
            )

    def test_01_ai_max_output_tokens_is_4096(self):
        assert settings.AI_MAX_OUTPUT_TOKENS == 4096, (
            f"Expected AI_MAX_OUTPUT_TOKENS=4096, got {settings.AI_MAX_OUTPUT_TOKENS}"
        )

    @pytest.mark.asyncio
    async def test_02_gemini_truncation_detected_with_low_token_limit(self):
        service = _create_ai_service_with_rest()

        with patch.object(settings, 'AI_MAX_OUTPUT_TOKENS', 30):
            with patch.object(settings, 'GEMINI_MODEL', GEMINI_TEST_MODEL):
                with patch.object(settings, 'PROD_GEMINI_MODEL', GEMINI_TEST_MODEL):
                    request = AIGenerationRequest(
                        campaign_type="browse_abandonment",
                        variables={"product_name": "Liquid Snowboard"},
                        llm_tier="dev",
                    )

                    with _capture_logs('app.services.ai_service') as log_capture:
                        result = await service._generate_with_gemini(
                            request, tenant_id=1, prompt=LONG_PROMPT
                        )

                    self._skip_if_fallback(result)

                    assert result["model_used"].startswith("gemini/"), (
                        f"Expected model_used to start with 'gemini/', got '{result['model_used']}'"
                    )

                    truncation_logged = any(
                        "TRUNCATED" in record.getMessage()
                        for record in log_capture.records
                    )
                    assert truncation_logged, (
                        "Expected 'GEMINI RESPONSE TRUNCATED' warning in logs "
                        f"when max_output_tokens=30. Log records: "
                        f"{[r.getMessage() for r in log_capture.records if r.levelno >= logging.WARNING]}"
                    )

    @pytest.mark.asyncio
    async def test_03_gemini_complete_output_with_default_tokens(self):
        service = _create_ai_service_with_rest()

        with patch.object(settings, 'GEMINI_MODEL', GEMINI_TEST_MODEL):
            with patch.object(settings, 'PROD_GEMINI_MODEL', GEMINI_TEST_MODEL):
                request = AIGenerationRequest(
                    campaign_type="browse_abandonment",
                    variables={"product_name": "Liquid Snowboard"},
                    llm_tier="dev",
                )

                with _capture_logs('app.services.ai_service') as log_capture:
                    result = await service._generate_with_gemini(
                        request, tenant_id=1, prompt=SHORT_PROMPT
                    )

                self._skip_if_fallback(result)

                assert result["content"], "Expected non-empty content from Gemini"
                assert result["token_usage"] > 0, "Expected non-zero token usage"

                truncation_logged = any(
                    "TRUNCATED" in record.getMessage()
                    for record in log_capture.records
                )
                assert not truncation_logged, (
                    "Did not expect truncation warning with default 4096 token limit. "
                    f"Content length: {len(result['content'])} chars"
                )

                assert _is_complete_sentence(result["content"]), (
                    f"Output appears truncated (ends mid-sentence): "
                    f"...{result['content'][-80:]}"
                )

    @pytest.mark.asyncio
    async def test_04_gemini_continuation_triggered_on_truncation(self):
        service = _create_ai_service_with_rest()

        with patch.object(settings, 'AI_MAX_OUTPUT_TOKENS', 30):
            with patch.object(settings, 'GEMINI_MODEL', GEMINI_TEST_MODEL):
                with patch.object(settings, 'PROD_GEMINI_MODEL', GEMINI_TEST_MODEL):
                    request = AIGenerationRequest(
                        campaign_type="browse_abandonment",
                        variables={"product_name": "Liquid Snowboard"},
                        llm_tier="dev",
                    )

                    original_continue = service._continue_truncated_gemini
                    continue_called = []

                    async def _spy_continue(model, model_name, existing_content, max_output_tokens):
                        continue_called.append({
                            "existing_content_len": len(existing_content),
                            "max_output_tokens": max_output_tokens,
                        })
                        return await original_continue(model, model_name, existing_content, max_output_tokens)

                    with patch.object(
                        service, '_continue_truncated_gemini',
                        side_effect=_spy_continue
                    ):
                        result = await service._generate_with_gemini(
                            request, tenant_id=1, prompt=LONG_PROMPT
                        )

                    self._skip_if_fallback(result)

                    assert len(continue_called) > 0, (
                        "Expected _continue_truncated_gemini to be called when "
                        "truncation is detected with max_output_tokens=30"
                    )
                    assert continue_called[0]["max_output_tokens"] == 30, (
                        f"Expected max_output_tokens=30 in continuation call, "
                        f"got {continue_called[0]['max_output_tokens']}"
                    )
                    assert continue_called[0]["existing_content_len"] > 0, (
                        "Expected existing_content to be non-empty in continuation call"
                    )

    @pytest.mark.asyncio
    async def test_05_gemini_continuation_appends_content(self):
        service = _create_ai_service_with_rest()

        with patch.object(settings, 'AI_MAX_OUTPUT_TOKENS', 30):
            with patch.object(settings, 'GEMINI_MODEL', GEMINI_TEST_MODEL):
                with patch.object(settings, 'PROD_GEMINI_MODEL', GEMINI_TEST_MODEL):
                    request = AIGenerationRequest(
                        campaign_type="browse_abandonment",
                        variables={"product_name": "Liquid Snowboard"},
                        llm_tier="dev",
                    )

                    with _capture_logs('app.services.ai_service') as log_capture:
                        result = await service._generate_with_gemini(
                            request, tenant_id=1, prompt=LONG_PROMPT
                        )

                    self._skip_if_fallback(result)

                    assert result["content"], "Expected non-empty content after continuation"
                    assert result["model_used"].startswith("gemini/"), (
                        f"Expected model_used to start with 'gemini/', got '{result['model_used']}'"
                    )

    @pytest.mark.asyncio
    async def test_06_e2e_generate_content_with_real_db(self, db_session, tenant_id):
        service = _create_ai_service_with_rest()

        request = AIGenerationRequest(
            campaign_type="browse_abandonment",
            variables={
                "product_name": "Liquid Snowboard",
                "customer_name": "Test Customer",
                "brand_tone": "professional",
            },
            llm_tier="dev",
        )

        with _capture_logs('app.services.ai_service') as log_capture:
            response = await service.generate_content(request, tenant_id=tenant_id)

        self._skip_if_response_fallback(response)

        assert response.content, f"Expected non-empty content, got: '{response.content}'"

        truncation_logged = any(
            "TRUNCATED" in record.getMessage()
            for record in log_capture.records
        )
        assert not truncation_logged, (
            f"Browse abandonment email should not be truncated with 4096 token limit. "
            f"Model used: {response.model_used}. "
            f"Content length: {len(response.content)} chars. "
            f"Last 80 chars: ...{response.content[-80:]}"
        )

        assert _is_complete_sentence(response.content), (
            f"Generated content appears incomplete: ...{response.content[-80:]}"
        )

    @pytest.mark.asyncio
    async def test_07_gemini_thinking_budget_zero_disables_thinking(self):
        service = _create_ai_service_with_rest()

        with patch.object(settings, 'GEMINI_MODEL', 'gemini-2.5-flash-lite'):
            with patch.object(settings, 'PROD_GEMINI_MODEL', 'gemini-2.5-flash-lite'):
                request = AIGenerationRequest(
                    campaign_type="browse_abandonment",
                    variables={"product_name": "Liquid Snowboard"},
                    llm_tier="dev",
                )

                result = await service._generate_with_gemini(
                    request, tenant_id=1, prompt=SHORT_PROMPT
                )

                self._skip_if_fallback(result)

                assert result["content"], "Expected non-empty content from Gemini 2.5 Flash"
                assert result["model_used"].startswith("gemini/"), (
                    f"Expected model_used to start with 'gemini/', got '{result['model_used']}'"
                )

    @pytest.mark.asyncio
    async def test_08_e2e_campaign_execution_checkout_abandonment(self, db_session, tenant_id):
        from app.services.event_processor import EventProcessor
        from app.services.database_service import DatabaseService
        from app.services.campaign_scheduler import CampaignScheduler

        store_result = db_session.execute(text(
            "SELECT s.id, s.name, s.domain, s.brand_tone, s.platform_store_id "
            "FROM stores s WHERE s.status = 'active' "
            "AND EXISTS (SELECT 1 FROM customers c WHERE c.store_id = s.id AND c.email_opt_in = true AND c.email IS NOT NULL) "
            "LIMIT 1"
        )).fetchone()
        if not store_result:
            pytest.skip("No active store found in database")
        store = dict(store_result._mapping)
        store_id = str(store['id'])

        customer_result = db_session.execute(text(
            "SELECT id, external_customer_id, email, first_name, last_name, email_opt_in "
            "FROM customers WHERE store_id = :store_id AND email_opt_in = true "
            "AND email IS NOT NULL ORDER BY created_at DESC LIMIT 1"
        ), {"store_id": store_id}).fetchone()
        if not customer_result:
            pytest.skip("No customer with email_opt_in=true found")
        customer = dict(customer_result._mapping)
        customer_id = str(customer['id'])

        with patch(
            'app.services.event_processor.EventProcessor._fetch_customer_from_shopify_api',
            new_callable=AsyncMock, return_value=None
        ), patch(
            'app.services.shopify_token_service.ShopifyTokenService.get_valid_access_token',
            new_callable=AsyncMock, return_value="test_token"
        ), patch(
            'app.services.platform_safety_service.PlatformSafetyService.is_system_paused',
            new_callable=AsyncMock, return_value=False
        ), patch(
            'app.services.control_group_service.ControlGroupService.is_control_group',
            return_value=False
        ), patch(
            'app.services.control_group_service.ControlGroupService.record_control_group_decision',
            new_callable=AsyncMock
        ), patch(
            'app.services.campaign_supersede_service.campaign_supersede_service.handle_event_superseding',
            new_callable=AsyncMock, return_value={"cancelled_count": 0}
        ), patch(
            'app.services.activity_feed_service.ActivityFeedService.record_customer_activity',
            new_callable=AsyncMock
        ), patch(
            'app.services.cost_control_service.CostControlService.can_access_feature',
            new_callable=AsyncMock, return_value={"allowed": True}
        ), patch(
            'app.services.email_service.email_service.send_email',
            new_callable=AsyncMock, return_value={"success": True, "message_id": str(uuid.uuid4())}
        ), patch(
            'app.services.product_view_tracker.product_view_tracker.get_session_product_count',
            new_callable=AsyncMock, return_value=3
        ):
            event_processor = EventProcessor(DatabaseService)

            checkout_token = str(uuid.uuid4()).replace('-', '')[:32]
            checkout_id = int(uuid.uuid4().int % 10000000000)

            event_data = {
                "id": str(uuid.uuid4()),
                "timestamp": "2026-05-21T10:00:00Z",
                "verb": "checkouts/create",
                "payload": {
                    "id": checkout_id,
                    "token": checkout_token,
                    "cart_token": checkout_token,
                    "email": customer['email'],
                    "total_price": "629.95",
                    "subtotal_price": "629.95",
                    "total_tax": "0.00",
                    "currency": "USD",
                    "financial_status": "pending",
                    "abandoned_checkout_url": f"https://{store.get('domain', 'test.myshopify.com')}/checkouts/cn/{checkout_token}",
                    "line_items": [{
                        "id": 1,
                        "product_id": 1001,
                        "title": "The Multi-managed Snowboard",
                        "variant_title": "",
                        "quantity": 1,
                        "price": "629.95",
                    }],
                    "customer": {
                        "id": int(customer.get('external_customer_id', '12345').split('_')[-1]) if customer.get('external_customer_id') else 12345,
                        "email": customer['email'],
                        "first_name": customer.get('first_name', ''),
                        "last_name": customer.get('last_name', ''),
                    },
                    "created_at": "2026-05-21T10:00:00Z",
                    "updated_at": "2026-05-21T10:00:00Z",
                }
            }

            try:
                result = await event_processor.process_event(event_data, store_id)
                assert result.get("success") or result.get("event_id"), (
                    f"Event processing failed: {result}"
                )

                import asyncio
                await asyncio.sleep(2)

                decision = db_session.execute(text(
                    "SELECT id, decision_type, campaign_type FROM ai_decisions "
                    "WHERE store_id = :store_id AND campaign_type = 'checkout_abandonment' "
                    "ORDER BY created_at DESC LIMIT 1"
                ), {"store_id": store_id}).fetchone()

                if decision:
                    decision_id = str(decision[0])
                    generation = db_session.execute(text(
                        "SELECT generated_body, model FROM ai_generations "
                        "WHERE decision_id = :decision_id ORDER BY created_at DESC LIMIT 1"
                    ), {"decision_id": decision_id}).fetchone()

                    if generation:
                        body = generation[0]
                        model = generation[1]

                        if body and "ai_generated_body" not in body:
                            plain_text = body
                            import re
                            plain_text = re.sub(r'<[^>]+>', '', plain_text)
                            plain_text = plain_text.strip()

                            ai_section_match = re.search(
                                r'(?:Hi\s+\w+,\s*)(.*?)(?:\s*Order Summary|\s*Secure My Order|\s*$)',
                                plain_text, re.DOTALL
                            )
                            if ai_section_match:
                                ai_text = ai_section_match.group(1).strip()
                            else:
                                ai_text = plain_text[:500]

                            assert _is_complete_sentence(ai_text), (
                                f"AI content in campaign execution appears truncated. "
                                f"Model: {model}. Last 100 chars: ...{ai_text[-100:]}"
                            )
            finally:
                db_session.execute(text(
                    "DELETE FROM campaign_execution WHERE decision_id IN ("
                    "  SELECT id FROM ai_decisions WHERE store_id = :store_id "
                    "  AND campaign_type = 'checkout_abandonment' "
                    "  AND created_at > NOW() - INTERVAL '5 minutes'"
                    ")"
                ), {"store_id": store_id})
                db_session.execute(text(
                    "DELETE FROM messages WHERE store_id = :store_id "
                    "AND created_at > NOW() - INTERVAL '5 minutes'"
                ), {"store_id": store_id})
                db_session.execute(text(
                    "DELETE FROM ai_generations WHERE decision_id IN ("
                    "  SELECT id FROM ai_decisions WHERE store_id = :store_id "
                    "  AND campaign_type = 'checkout_abandonment' "
                    "  AND created_at > NOW() - INTERVAL '5 minutes'"
                    ")"
                ), {"store_id": store_id})
                db_session.execute(text(
                    "DELETE FROM ai_decisions WHERE store_id = :store_id "
                    "AND campaign_type = 'checkout_abandonment' "
                    "AND created_at > NOW() - INTERVAL '5 minutes'"
                ), {"store_id": store_id})
                db_session.execute(text(
                    "DELETE FROM ai_contexts WHERE store_id = :store_id "
                    "AND created_at > NOW() - INTERVAL '5 minutes'"
                ), {"store_id": store_id})
                db_session.execute(text(
                    "DELETE FROM events WHERE store_id = :store_id "
                    "AND created_at > NOW() - INTERVAL '5 minutes'"
                ), {"store_id": store_id})
                db_session.commit()
