"""Tests for the FastAPI health endpoint."""

import os
from unittest.mock import patch

import psycopg
from fastapi.testclient import TestClient

os.environ.setdefault(
    "DATABASE_URL",
    "postgresql://ragkb:test-password@localhost:5432/ragkb",
)

from app.main import app

client = TestClient(app)


@patch("app.main.check_database_connection")
def test_health_when_database_is_available(mock_check_database_connection) -> None:
    """The health endpoint reports healthy when the database responds."""
    mock_check_database_connection.return_value = None

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "healthy", "database": "connected"}


@patch("app.main.check_database_connection")
def test_health_when_database_is_unavailable(mock_check_database_connection) -> None:
    """The health endpoint reports unavailable when the database check fails."""
    mock_check_database_connection.side_effect = psycopg.OperationalError(
        "database unavailable"
    )

    response = client.get("/health")

    assert response.status_code == 503
