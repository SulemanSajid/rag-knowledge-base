# Copilot Instructions

- Follow the full specification in `docs/PROJECT_GUIDE.md`; it is the source of truth for the project.
- Use FastAPI, PostgreSQL with pgvector, Next.js with TypeScript, and Docker.
- Implement retrieval and prompt logic in plain Python without LangChain abstractions.
- Keep every pipeline stage as a separate function that logs its own latency.
- Add timeouts and retries with exponential backoff and jitter to all external calls.
- Never hard-code secrets. Read configuration from environment variables and update `.env.example` whenever configuration changes.
- Add type hints and docstrings to new Python code.
- Add pytest tests for new behavior and preserve the existing test suite.
- Make small, focused changes and explain the purpose of each change.
