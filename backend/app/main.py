"""FastAPI application entry point."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, status
from fastapi.responses import JSONResponse
import psycopg

from app.config import settings
from app.api.routes import router as document_router
from app.db import check_database_connection
from app.db.migrations import run_migrations


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Apply database migrations before serving requests."""
    run_migrations(
        settings.database_url,
        embedding_dimensions=settings.embedding_dimensions,
        embedding_model=settings.embedding_model,
    )
    yield

app = FastAPI(
    title="Production RAG Knowledge Base",
    version="0.1.0",
    lifespan=lifespan,
)
app.include_router(document_router)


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
