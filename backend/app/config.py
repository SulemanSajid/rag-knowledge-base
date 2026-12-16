"""Application configuration loaded from environment variables."""

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    """Environment-backed application settings."""

    database_url: str
    embedding_provider: str
    llm_provider: str
    cors_origins: tuple[str, ...]
    max_upload_size_mb: int


def load_settings() -> Settings:
    """Load and validate application settings."""
    database_url = os.getenv("DATABASE_URL", "").strip()
    if not database_url:
        raise ValueError("DATABASE_URL is required")

    max_upload_size_mb = int(os.getenv("MAX_UPLOAD_SIZE_MB", "50"))

    return Settings(
        database_url=database_url,
        embedding_provider=os.getenv("EMBEDDING_PROVIDER", "openai"),
        llm_provider=os.getenv("LLM_PROVIDER", "openai"),
        cors_origins=tuple(
            origin.strip()
            for origin in os.getenv("CORS_ORIGINS", "http://localhost:3000").split(",")
            if origin.strip()
        ),
        max_upload_size_mb=max_upload_size_mb,
    )


settings = load_settings()
