# ADR: Local Ollama versus Hosted LLM

## Context

The system needs deterministic local development, retry and timeout handling,
and a deployable path to a hosted provider. Query quality and per-query cost
must be measurable.

## Options

- Ollama on the development host
- OpenAI or Gemini for both embedding and generation
- Ollama for development and a hosted provider for deployment

## Decision

Use Ollama as the implemented development provider and keep the provider boundary
behind interfaces. This makes the system explainable and avoids per-query API
charges during local evaluation.

## Consequences

Local evaluation depends on model availability and hardware. Docker must reach
the Ollama host through `OLLAMA_BASE_URL`. Hosted deployment is not fully
implemented, so the measured cost is $0 for Ollama and not a representative
hosted API estimate.
