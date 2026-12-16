"""FastAPI application entry point."""

from fastapi import FastAPI, status
from fastapi.responses import JSONResponse
import psycopg

from app.config import settings
from app.db import check_database_connection

app = FastAPI(
    title="Production RAG Knowledge Base",
    version="0.1.0",
)


@app.get("/health")
def health() -> JSONResponse:
    """Report API and database readiness."""
    try:
        check_database_connection(settings.database_url)
    except (psycopg.Error, ValueError):
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"status": "unhealthy", "database": "disconnected"},
        )

    return JSONResponse(
        status_code=status.HTTP_200_OK,
        content={"status": "healthy", "database": "connected"},
    )
