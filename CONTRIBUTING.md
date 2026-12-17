# Contributing

## Development Setup

```powershell
Copy-Item .env.example .env
docker compose up --build -d
```

The backend virtual environment is under `.venv`. Run tests from the repository
root with:

```powershell
& ".\.venv\Scripts\python.exe" -m pytest -q
```

Keep Python code typed and add pytest coverage for behavior changes. Add
secrets only to `.env`, never source files or `.env.example`.

## Changes

- Prefer small isolated changes.
- Log latency for pipeline stages.
- Add retries and timeouts for external calls.
- Run the smallest relevant tests first, then the full suite.
