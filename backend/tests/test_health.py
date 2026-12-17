"""Tests for the FastAPI health endpoint."""

from collections.abc import Iterator
from dataclasses import replace
import json
import os
from unittest.mock import MagicMock, patch

import psycopg
import pytest
from fastapi.testclient import TestClient
from starlette.requests import Request
from starlette.responses import JSONResponse

os.environ.setdefault(
    "DATABASE_URL",
    "postgresql://ragkb:test-password@localhost:5432/ragkb",
)

from app.main import app
from app.config import settings as application_settings
from app.main import RateLimitMiddleware

@pytest.fixture
def test_client() -> Iterator[TestClient]:
    """Start the app with startup migrations mocked for isolated health tests."""
    with patch("app.main.run_migrations"), TestClient(app) as test_client:
        yield test_client


@patch("app.main.check_database_connection")
def test_health_when_database_is_available(
    mock_check_database_connection: MagicMock, test_client: TestClient
) -> None:
    """The health endpoint reports healthy when the database responds."""
    mock_check_database_connection.return_value = None

    response = test_client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "healthy", "database": "connected"}


@patch("app.main.check_database_connection")
def test_health_when_database_is_unavailable(
    mock_check_database_connection: MagicMock, test_client: TestClient
) -> None:
    """The health endpoint reports unavailable when the database check fails."""
    mock_check_database_connection.side_effect = psycopg.OperationalError(
        "database unavailable"
    )

    response = test_client.get("/health")

    assert response.status_code == 503


@pytest.mark.asyncio
async def test_query_rate_limit_returns_too_many_requests(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The write/query limiter rejects requests after the configured budget."""
    monkeypatch.setattr(
        "app.main.settings",
        replace(application_settings, rate_limit_per_minute=1),
    )
    middleware = RateLimitMiddleware(app)
    scope = {
        "type": "http",
        "method": "POST",
        "path": "/query",
        "headers": [(b"x-api-key", b"isolated-rate-limit-test")],
        "client": ("127.0.0.1", 12345),
        "scheme": "http",
        "server": ("testserver", 80),
        "query_string": b"",
    }
    request = Request(scope)

    async def call_next(_: Request) -> JSONResponse:
        return JSONResponse({"status": "ok"})

    first = await middleware.dispatch(request, call_next)
    second = await middleware.dispatch(request, call_next)

    assert first.status_code == 200
    assert second.status_code == 429
    assert json.loads(second.body)["detail"] == "Rate limit exceeded"
