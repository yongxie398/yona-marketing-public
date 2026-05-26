import pytest
import sys
import os
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))

from starlette.exceptions import HTTPException as StarletteHTTPException
from fastapi.responses import JSONResponse

from app.main import http_exception_handler


def _make_request(method="GET", path="/api/v1/nonexistent", client_host="10.0.0.1"):
    request = MagicMock()
    request.method = method
    request.url = MagicMock()
    request.url.path = path
    if client_host is not None:
        request.client = MagicMock()
        request.client.host = client_host
    else:
        request.client = None
    return request


@pytest.mark.asyncio
async def test_404_logs_method_path_and_client_host():
    request = _make_request(method="GET", path="/api/v1/nonexistent", client_host="10.0.0.1")
    exc = StarletteHTTPException(status_code=404, detail="Not Found")

    with patch("app.main.logger") as mock_logger:
        response = await http_exception_handler(request, exc)

    mock_logger.info.assert_called_once_with(
        "HTTP error 404: Not Found - GET /api/v1/nonexistent from 10.0.0.1"
    )
    assert isinstance(response, JSONResponse)
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_404_logs_unknown_when_no_client():
    request = _make_request(method="POST", path="/api/v1/missing", client_host=None)
    exc = StarletteHTTPException(status_code=404, detail="Not Found")

    with patch("app.main.logger") as mock_logger:
        response = await http_exception_handler(request, exc)

    mock_logger.info.assert_called_once_with(
        "HTTP error 404: Not Found - POST /api/v1/missing from unknown"
    )
    assert isinstance(response, JSONResponse)
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_non_404_logs_method_and_path():
    request = _make_request(method="DELETE", path="/api/v1/stores/123", client_host="10.0.0.1")
    exc = StarletteHTTPException(status_code=403, detail="Forbidden")

    with patch("app.main.logger") as mock_logger:
        response = await http_exception_handler(request, exc)

    mock_logger.info.assert_called_once_with(
        "HTTP error 403: Forbidden - DELETE /api/v1/stores/123"
    )
    assert isinstance(response, JSONResponse)
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_500_logs_method_and_path():
    request = _make_request(method="GET", path="/api/v1/internal", client_host="10.0.0.1")
    exc = StarletteHTTPException(status_code=500, detail="Internal Server Error")

    with patch("app.main.logger") as mock_logger:
        response = await http_exception_handler(request, exc)

    mock_logger.info.assert_called_once_with(
        "HTTP error 500: Internal Server Error - GET /api/v1/internal"
    )
    assert isinstance(response, JSONResponse)
    assert response.status_code == 500


@pytest.mark.asyncio
async def test_response_contains_detail_and_message():
    request = _make_request(method="GET", path="/api/v1/test", client_host="10.0.0.1")
    exc = StarletteHTTPException(status_code=404, detail="Not Found")

    with patch("app.main.logger"):
        response = await http_exception_handler(request, exc)

    assert response.status_code == 404
    body = response.body.decode() if isinstance(response.body, bytes) else response.body
    import json
    data = json.loads(body)
    assert data["detail"] == "Not Found"
    assert data["message"] == "Not Found"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
