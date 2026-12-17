"""Application configuration loaded from environment variables."""

import os
from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class Settings:
    """Environment-backed application settings."""

    database_url: str
    embedding_provider: str
    embedding_model: str
    embedding_api_key: str
    embedding_dimensions: int
    embedding_batch_size: int
    embedding_timeout_seconds: float
    retrieval_top_k: int
    retrieval_candidate_top_k: int
    retrieval_rrf_k: int
    retrieval_min_similarity: float
    ollama_base_url: str
    llm_provider: str
    llm_model: str
    llm_timeout_seconds: float
    cors_origins: tuple[str, ...]
    max_upload_size_mb: int
    api_key: str
    environment: Literal["development", "production"]
    rate_limit_per_minute: int


def load_settings() -> Settings:
    """Load and validate application settings."""
    database_url = os.getenv("DATABASE_URL", "").strip()
    if not database_url:
        raise ValueError("DATABASE_URL is required")

    max_upload_size_mb = int(os.getenv("MAX_UPLOAD_SIZE_MB", "50"))
    rate_limit_per_minute = int(os.getenv("RATE_LIMIT_PER_MINUTE", "60"))
    environment = os.getenv("ENVIRONMENT", "development").strip().lower()
    embedding_dimensions = int(os.getenv("EMBEDDING_DIMENSIONS", "1536"))
    embedding_batch_size = int(os.getenv("EMBEDDING_BATCH_SIZE", "100"))
    embedding_timeout_seconds = float(os.getenv("EMBEDDING_TIMEOUT_SECONDS", "30"))
    retrieval_top_k = int(os.getenv("RETRIEVAL_TOP_K", "8"))
    retrieval_candidate_top_k = int(
        os.getenv("RETRIEVAL_CANDIDATE_TOP_K", "20")
    )
    retrieval_rrf_k = int(os.getenv("RETRIEVAL_RRF_K", "60"))
    retrieval_min_similarity = float(
        os.getenv("RETRIEVAL_MIN_SIMILARITY", "0.3")
    )
    llm_timeout_seconds = float(os.getenv("LLM_TIMEOUT_SECONDS", "30"))
    if max_upload_size_mb < 1:
        raise ValueError("MAX_UPLOAD_SIZE_MB must be positive")
    if environment not in {"development", "production"}:
        raise ValueError("ENVIRONMENT must be development or production")
    if rate_limit_per_minute < 1:
        raise ValueError("RATE_LIMIT_PER_MINUTE must be positive")
    api_key = os.getenv("API_KEY", "").strip()
    if environment == "production" and not api_key:
        raise ValueError("API_KEY is required when ENVIRONMENT=production")
    if not 1 <= embedding_dimensions <= 2000:
        raise ValueError(
            "EMBEDDING_DIMENSIONS must be between 1 and 2000 for the HNSW index"
        )
    if not 1 <= embedding_batch_size <= 2048:
        raise ValueError("EMBEDDING_BATCH_SIZE must be between 1 and 2048")
    if embedding_timeout_seconds <= 0:
        raise ValueError("EMBEDDING_TIMEOUT_SECONDS must be positive")
    if not 1 <= retrieval_top_k <= 100:
        raise ValueError("RETRIEVAL_TOP_K must be between 1 and 100")
    if not retrieval_top_k <= retrieval_candidate_top_k <= 100:
        raise ValueError(
            "RETRIEVAL_CANDIDATE_TOP_K must be between RETRIEVAL_TOP_K and 100"
        )
    if not 1 <= retrieval_rrf_k <= 1000:
        raise ValueError("RETRIEVAL_RRF_K must be between 1 and 1000")
    if not -1 <= retrieval_min_similarity <= 1:
        raise ValueError("RETRIEVAL_MIN_SIMILARITY must be between -1 and 1")
    if llm_timeout_seconds <= 0:
        raise ValueError("LLM_TIMEOUT_SECONDS must be positive")
    ollama_base_url = os.getenv(
        "OLLAMA_BASE_URL", "http://localhost:11434"
    ).strip().rstrip("/")
    if not ollama_base_url:
        raise ValueError("OLLAMA_BASE_URL cannot be empty")

    embedding_model = os.getenv(
        "EMBEDDING_MODEL", "text-embedding-3-small"
    ).strip()
    if not embedding_model:
        raise ValueError("EMBEDDING_MODEL cannot be empty")

    return Settings(
        database_url=database_url,
        embedding_provider=os.getenv("EMBEDDING_PROVIDER", "openai"),
        embedding_model=embedding_model,
        embedding_api_key=os.getenv("OPENAI_API_KEY", "").strip(),
        embedding_dimensions=embedding_dimensions,
        embedding_batch_size=embedding_batch_size,
        embedding_timeout_seconds=embedding_timeout_seconds,
        retrieval_top_k=retrieval_top_k,
        retrieval_candidate_top_k=retrieval_candidate_top_k,
        retrieval_rrf_k=retrieval_rrf_k,
        retrieval_min_similarity=retrieval_min_similarity,
        ollama_base_url=ollama_base_url,
        llm_provider=os.getenv("LLM_PROVIDER", "ollama"),
        llm_model=os.getenv("LLM_MODEL", "llama3.2:3b").strip(),
        llm_timeout_seconds=llm_timeout_seconds,
        cors_origins=tuple(
            origin.strip()
            for origin in os.getenv("CORS_ORIGINS", "http://localhost:3000").split(",")
            if origin.strip()
        ),
        max_upload_size_mb=max_upload_size_mb,
        api_key=api_key,
        environment=environment,
        rate_limit_per_minute=rate_limit_per_minute,
    )


settings = load_settings()
