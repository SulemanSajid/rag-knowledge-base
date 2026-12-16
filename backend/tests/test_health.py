"""Tests for the FastAPI health endpoint."""

from collections.abc import Iterator
import os
from unittest.mock import MagicMock, patch

import psycopg
import pytest
from fastapi.testclient import TestClient

os.environ.setdefault(
    "DATABASE_URL",
    "postgresql://ragkb:test-password@localhost:5432/ragkb",
)

from app.main import app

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
