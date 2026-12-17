"""Provider interface and Ollama chat client for answer generation."""

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal, Protocol, TypedDict

import httpx
from tenacity import (
    retry,
    retry_if_exception,
    stop_after_attempt,
    wait_random_exponential,
)

from app.config import Settings
from app.logging import log_stage_latency

logger = logging.getLogger("rag.llm")


@dataclass(frozen=True)
class ChatResult:
    """Ollama response content and token usage when provided by the API."""

    content: str
    prompt_tokens: int | None
    completion_tokens: int | None


class ChatMessage(TypedDict):
    """Chat message accepted by supported language model providers."""

    role: Literal["system", "user", "assistant"]
    content: str


class LLMProvider(Protocol):
    """Interface for language models that generate chat completions."""

    model: str

    def chat(self, messages: Sequence[ChatMessage]) -> str:
        """Return the assistant response for the supplied chat messages."""

    def chat_with_usage(self, messages: Sequence[ChatMessage]) -> ChatResult:
        """Return the response and token usage reported by the provider."""


def _is_retryable_chat_error(error: BaseException) -> bool:
    """Retry transient Ollama network failures and retryable HTTP responses."""
    if isinstance(error, httpx.TransportError):
        return True
    return isinstance(error, httpx.HTTPStatusError) and (
        error.response.status_code in {408, 429}
        or error.response.status_code >= 500
    )


class OllamaChatClient:
    """Call Ollama's non-streaming chat API with deterministic sampling."""

    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        timeout_seconds: float = 30,
        client: httpx.Client | None = None,
    ) -> None:
        if not base_url.strip():
            raise ValueError("OLLAMA_BASE_URL cannot be empty")
        if not model.strip():
            raise ValueError("LLM_MODEL cannot be empty")
        if timeout_seconds <= 0:
            raise ValueError("LLM timeout must be positive")

        self.model = model.strip()
        self._url = f"{base_url.rstrip('/')}/api/chat"
        self._client = client or httpx.Client(timeout=timeout_seconds)

    @retry(
        retry=retry_if_exception(_is_retryable_chat_error),
        wait=wait_random_exponential(multiplier=1, min=1, max=20),
        stop=stop_after_attempt(5),
        reraise=True,
    )
    def _request_chat(self, messages: Sequence[ChatMessage]) -> ChatResult:
        """Request one response and validate Ollama's JSON payload."""
        response = self._client.post(
            self._url,
            json={
                "model": self.model,
                "messages": list(messages),
                "options": {"temperature": 0},
                "stream": False,
            },
        )
        response.raise_for_status()
        payload = response.json()
        message = payload.get("message") if isinstance(payload, dict) else None
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str):
            raise ValueError("Ollama /api/chat response is missing message.content")
        prompt_tokens = payload.get("prompt_eval_count")
        completion_tokens = payload.get("eval_count")
        return ChatResult(
            content=content,
            prompt_tokens=prompt_tokens if isinstance(prompt_tokens, int) else None,
            completion_tokens=(
                completion_tokens if isinstance(completion_tokens, int) else None
            ),
        )

    @log_stage_latency
    def chat_with_usage(self, messages: Sequence[ChatMessage]) -> ChatResult:
        """Generate a response with reported token counts and stage logging."""
        logger.info(
            "LLM request prepared",
            extra={"model": self.model, "message_count": len(messages)},
        )
        return self._request_chat(messages)

    def chat(self, messages: Sequence[ChatMessage]) -> str:
        """Generate a deterministic chat response."""
        return self.chat_with_usage(messages).content

    def close(self) -> None:
        """Close the underlying HTTP client."""
        self._client.close()


def create_llm_provider(settings: Settings) -> LLMProvider:
    """Construct the supported LLM provider from environment-backed settings."""
    if settings.llm_provider.casefold() != "ollama":
        raise ValueError(
            "Only the Ollama chat provider is implemented in this phase; "
            "set LLM_PROVIDER=ollama"
        )
    return OllamaChatClient(
        base_url=settings.ollama_base_url,
        model=settings.llm_model,
        timeout_seconds=settings.llm_timeout_seconds,
    )
