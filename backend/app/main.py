"""FastAPI application entry point."""

from collections.abc import AsyncIterator
from collections.abc import Awaitable, Callable
from contextlib import asynccontextmanager
from collections import defaultdict, deque
from time import monotonic

from fastapi import FastAPI, status
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response
import psycopg

from app.config import settings
from app.api.routes import router as document_router
from app.db import check_database_connection
from app.db.migrations import run_migrations


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Apply an in-process fixed-window rate limit to write and query routes."""

    def __init__(self, app: FastAPI) -> None:
        super().__init__(app)
        self._requests: dict[str, deque[float]] = defaultdict(deque)

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        """Return 429 before protected high-cost routes exceed the limit."""
        limited_routes = (
            request.method == "POST"
            and request.url.path in {"/query", "/documents"}
        )
        if not limited_routes:
            return await call_next(request)

        now = monotonic()
        api_key = request.headers.get("x-api-key")
        client = (
            f"api-key:{api_key}"
            if settings.api_key and api_key == settings.api_key
            else (
                request.client.host
                if request.client is not None
                else "unknown"
            )
        )
        timestamps = self._requests[client]
        while timestamps and now - timestamps[0] >= 60:
            timestamps.popleft()
        if len(timestamps) >= settings.rate_limit_per_minute:
            return JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                content={
                    "detail": "Rate limit exceeded",
                    "retry_after_seconds": 60,
                },
            )
        timestamps.append(now)
        return await call_next(request)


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
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_origins),
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["X-API-Key", "Content-Type"],
)
app.add_middleware(RateLimitMiddleware)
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
