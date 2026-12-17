"""Provider-backed, batched text embedding clients."""

import logging
from collections.abc import Sequence
from typing import Protocol

import httpx
from openai import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    InternalServerError,
    OpenAI,
    RateLimitError,
)
import tiktoken
from tenacity import (
    retry,
    retry_if_exception,
    stop_after_attempt,
    wait_random_exponential,
)

from app.config import Settings
from app.logging import log_stage_latency

logger = logging.getLogger("rag.embedding")
_ENCODING = tiktoken.get_encoding("cl100k_base")


class EmbeddingProvider(Protocol):
    """Interface implemented by embedding service providers."""

    model: str
    dimensions: int

    def embed_texts(self, texts: Sequence[str]) -> list[list[float]]:
        """Return one embedding vector per input text, in input order."""


def _is_retryable_embedding_error(error: BaseException) -> bool:
    """Retry rate limits, connection failures, timeouts, and server errors."""
    if isinstance(
        error,
        (
            APIConnectionError,
            APITimeoutError,
            InternalServerError,
            RateLimitError,
            httpx.TransportError,
        ),
    ):
        return True
    if isinstance(error, httpx.HTTPStatusError):
        return (
            error.response.status_code in {408, 429}
            or error.response.status_code >= 500
        )
    return isinstance(error, APIStatusError) and (
        error.status_code in {408, 429} or error.status_code >= 500
    )


def _log_embedding_input(texts: Sequence[str]) -> None:
    """Log aggregate token counts without logging document content."""
    token_count = sum(len(_ENCODING.encode(text)) for text in texts)
    logger.info(
        "Embedding input prepared",
        extra={"items": len(texts), "tokens_sent": token_count},
    )


class OpenAIEmbeddingClient:
    """Create embeddings through the OpenAI API."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str = "text-embedding-3-small",
        dimensions: int = 1536,
        batch_size: int = 100,
        timeout_seconds: float = 30,
        client: OpenAI | None = None,
    ) -> None:
        if not model.strip():
            raise ValueError("EMBEDDING_MODEL cannot be empty")
        if dimensions < 1:
            raise ValueError("EMBEDDING_DIMENSIONS must be positive")
        if batch_size < 1:
            raise ValueError("EMBEDDING_BATCH_SIZE must be positive")
        if timeout_seconds <= 0:
            raise ValueError("EMBEDDING_TIMEOUT_SECONDS must be positive")
        if client is None and not api_key.strip():
            raise ValueError("OPENAI_API_KEY is required for OpenAI embeddings")

        self.model = model.strip()
        self.dimensions = dimensions
        self.batch_size = batch_size
        self._client = client or OpenAI(
            api_key=api_key,
            timeout=timeout_seconds,
            max_retries=0,
        )

    @retry(
        retry=retry_if_exception(_is_retryable_embedding_error),
        wait=wait_random_exponential(multiplier=1, min=1, max=20),
        stop=stop_after_attempt(5),
        reraise=True,
    )
    def _request_embeddings(self, texts: list[str]) -> list[list[float]]:
        """Request one batch and validate its vectors."""
        response = self._client.embeddings.create(
            model=self.model,
            input=texts,
            dimensions=self.dimensions,
        )
        data = sorted(response.data, key=lambda item: item.index)
        if len(data) != len(texts):
            raise ValueError(
                f"Embedding service returned {len(data)} vectors for "
                f"{len(texts)} inputs"
            )

        vectors = [list(item.embedding) for item in data]
        _validate_dimensions(vectors, self.dimensions)
        return vectors

    @log_stage_latency
    def embed_texts(self, texts: Sequence[str]) -> list[list[float]]:
        """Embed texts in configured batches and log submitted token counts."""
        inputs = list(texts)
        _log_embedding_input(inputs)
        vectors: list[list[float]] = []
        for offset in range(0, len(inputs), self.batch_size):
            vectors.extend(
                self._request_embeddings(inputs[offset : offset + self.batch_size])
            )
        return vectors

    def close(self) -> None:
        """Close the underlying HTTP client."""
        self._client.close()


class OllamaEmbeddingClient:
    """Create embeddings through Ollama's batched ``/api/embed`` endpoint."""

    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        dimensions: int,
        batch_size: int = 100,
        timeout_seconds: float = 30,
        client: httpx.Client | None = None,
    ) -> None:
        if not base_url.strip():
            raise ValueError("OLLAMA_BASE_URL cannot be empty")
        if not model.strip():
            raise ValueError("EMBEDDING_MODEL cannot be empty")
        if dimensions < 1:
            raise ValueError("EMBEDDING_DIMENSIONS must be positive")
        if batch_size < 1:
            raise ValueError("EMBEDDING_BATCH_SIZE must be positive")
        if timeout_seconds <= 0:
            raise ValueError("EMBEDDING_TIMEOUT_SECONDS must be positive")

        self.model = model.strip()
        self.dimensions = dimensions
        self.batch_size = batch_size
        self._url = f"{base_url.rstrip('/')}/api/embed"
        self._client = client or httpx.Client(timeout=timeout_seconds)

    @retry(
        retry=retry_if_exception(_is_retryable_embedding_error),
        wait=wait_random_exponential(multiplier=1, min=1, max=20),
        stop=stop_after_attempt(5),
        reraise=True,
    )
    def _request_embeddings(self, texts: list[str]) -> list[list[float]]:
        """Request one batch from Ollama and validate its response."""
        response = self._client.post(
            self._url,
            json={"model": self.model, "input": texts},
        )
        response.raise_for_status()
        payload = response.json()
        embeddings = payload.get("embeddings") if isinstance(payload, dict) else None
        if not isinstance(embeddings, list) or len(embeddings) != len(texts):
            raise ValueError(
                "Ollama /api/embed response must contain one embedding per input"
            )
        try:
            vectors = [[float(value) for value in vector] for vector in embeddings]
        except (TypeError, ValueError) as exc:
            raise ValueError("Ollama returned a malformed embedding vector") from exc
        _validate_dimensions(vectors, self.dimensions)
        return vectors

    @log_stage_latency
    def embed_texts(self, texts: Sequence[str]) -> list[list[float]]:
        """Embed texts in configured batches and log submitted token counts."""
        inputs = list(texts)
        _log_embedding_input(inputs)
        vectors: list[list[float]] = []
        for offset in range(0, len(inputs), self.batch_size):
            vectors.extend(
                self._request_embeddings(inputs[offset : offset + self.batch_size])
            )
        return vectors

    def close(self) -> None:
        """Close the underlying HTTP client."""
        self._client.close()


def _validate_dimensions(vectors: Sequence[Sequence[float]], dimensions: int) -> None:
    """Reject vectors that do not match the configured pgvector dimension."""
    for index, vector in enumerate(vectors):
        if len(vector) != dimensions:
            raise ValueError(
                f"Embedding vector {index} has {len(vector)} dimensions; "
                f"EMBEDDING_DIMENSIONS is {dimensions}"
            )


def _is_nomic_embed_text_model(model: str) -> bool:
    """Return whether the model uses Nomic's asymmetric input prefixes."""
    return model.split(":", maxsplit=1)[0].casefold() == "nomic-embed-text"


def embed_documents(
    provider: EmbeddingProvider,
    texts: Sequence[str],
) -> list[list[float]]:
    """Embed document passages, applying Nomic's document prefix when needed."""
    if _is_nomic_embed_text_model(provider.model):
        texts = [f"search_document: {text}" for text in texts]
    return provider.embed_texts(texts)


@log_stage_latency
def embed_query(provider: EmbeddingProvider, query: str) -> list[float]:
    """Embed one query with its model-specific query prefix."""
    text = f"search_query: {query}" if _is_nomic_embed_text_model(provider.model) else query
    vectors = provider.embed_texts([text])
    if len(vectors) != 1:
        raise ValueError("Embedding provider must return exactly one query vector")
    return vectors[0]


def create_embedding_provider(settings: Settings) -> EmbeddingProvider:
    """Construct the environment-configured embedding provider."""
    provider = settings.embedding_provider.casefold()
    common = {
        "model": settings.embedding_model,
        "dimensions": settings.embedding_dimensions,
        "batch_size": settings.embedding_batch_size,
        "timeout_seconds": settings.embedding_timeout_seconds,
    }
    if provider == "openai":
        return OpenAIEmbeddingClient(
            api_key=settings.embedding_api_key,
            **common,
        )
    if provider == "ollama":
        return OllamaEmbeddingClient(
            base_url=settings.ollama_base_url,
            **common,
        )
    raise ValueError(f"Unsupported embedding provider: {settings.embedding_provider}")
