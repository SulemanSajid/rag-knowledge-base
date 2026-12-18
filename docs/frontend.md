# Frontend Implementation Guide

## Goal

Build a focused Next.js TypeScript interface for the complete RAG product:

- Upload and manage documents
- Ask natural-language questions
- Display cited answers
- Show explicit refusal states
- Display ingestion, API, and provider errors
- Work in local Docker Compose and in a future public deployment

The frontend is a thin API client. It must not implement retrieval, prompt,
embedding, parsing, or citation logic. Those remain in the FastAPI backend.

## Tech

- Next.js App Router
- TypeScript
- Tailwind CSS
- React
- Native `fetch`
- Vitest or React Testing Library for component tests
- Playwright for end-to-end tests

Do not add LangChain or a second RAG abstraction to the frontend.

## Local Setup

From the repository root:

```powershell
docker compose up --build -d
```

The backend is available at `http://localhost:8000`. The frontend should be
available at `http://localhost:3000`.

Create `frontend/.env.local`:

```env
NEXT_PUBLIC_API_URL=/api/backend
BACKEND_API_URL=http://backend:8000
BACKEND_API_KEY=
```

For direct local Next.js development outside Docker, use:

```env
NEXT_PUBLIC_API_URL=/api/backend
BACKEND_API_URL=http://localhost:8000
BACKEND_API_KEY=
```

Never expose `BACKEND_API_KEY` through a `NEXT_PUBLIC_*` variable. The Next.js
server proxy forwards the key as `X-API-Key` in server-side requests.

## Proposed Structure

```text
frontend/
  src/
    app/
      layout.tsx
      page.tsx
      globals.css
      api/
        backend/
          [path]/
            route.ts
      documents/
        page.tsx
      query/
        page.tsx
    components/
      app-header.tsx
      app-shell.tsx
      document-upload.tsx
      document-list.tsx
      document-status.tsx
      query-form.tsx
      answer-panel.tsx
      citation-card.tsx
      refusal-panel.tsx
      loading-state.tsx
      error-panel.tsx
    lib/
      api.ts
      types.ts
      format.ts
    hooks/
      use-documents.ts
      use-query.ts
  public/
  Dockerfile
  package.json
  playwright.config.ts
```

For the first complete version, a single dashboard route is acceptable:

```text
/                 Dashboard with upload, document list, and query
/documents        Dedicated document-management view
/query            Dedicated question-and-answer view
```

## API Proxy

Create a Next.js server route that accepts local frontend requests and forwards
them to FastAPI.

The proxy should:

- Support `/api/backend/documents` and `/api/backend/query`
- Read `BACKEND_API_URL` from a server environment variable
- Add `X-API-Key` only when `BACKEND_API_KEY` is configured
- Forward request bodies and `multipart/form-data`
- Return FastAPI status codes and JSON bodies unchanged when practical
- Set a server-side timeout
- Add no API key or private configuration to browser JavaScript

The browser should call only `/api/backend/...`; it should never receive direct
FastAPI credentials.

## Backend Types

Keep the frontend response types in `src/lib/types.ts`.

### Document

```typescript
export type DocumentStatus = "processing" | "ready" | "failed";

export interface KnowledgeDocument {
  id: string;
  filename: string;
  file_type: string;
  status: DocumentStatus;
  error_message: string | null;
  page_count: number | null;
  chunk_count: number;
}
```

### Citation

```typescript
export interface QueryCitation {
  number: number;
  document: string;
  page: number | null;
  section: string | null;
  snippet: string;
}
```

### Query

```typescript
export interface QueryRequest {
  question: string;
  top_k?: number;
}

export interface QueryTimings {
  embed_ms: number;
  retrieve_ms: number;
  llm_ms: number;
  total_ms: number;
}

export interface QueryResponse {
  answer: string;
  refused: boolean;
  citations: QueryCitation[];
  citation_valid: boolean;
  invalid_citations: number[];
  timings: QueryTimings;
}
```

## API Module

Create small functions in `src/lib/api.ts`:

```text
listDocuments(): Promise<KnowledgeDocument[]>
uploadDocument(file: File): Promise<KnowledgeDocument>
deleteDocument(id: string): Promise<void>
queryKnowledge(question: string, topK?: number): Promise<QueryResponse>
getHealth(): Promise<HealthResponse>
getMetrics(): Promise<MetricsResponse>
```

Every request should:

- Use an `AbortController`
- Produce a typed application error
- Preserve FastAPI status codes
- Show response `detail` strings when available
- Avoid logging file contents or questions containing secrets

## Feature Requirements

### Document Upload

Accept only:

- `.pdf`
- `.docx`
- `.txt`
- `.csv`
- `.eml`

The UI should enforce:

- File extension allowlist
- Maximum 50 MB default, configurable with backend settings
- One-file-at-a-time upload for the MVP
- Upload progress or a clear submitting state
- Duplicate upload recognition

After upload:

- Show `processing` while a document is ingesting
- Show `ready` with page/chunk counts
- Show `failed` with `error_message`
- Refresh the document list

Duplicate uploads should look successful but explain that the existing document
was returned.

### Document List

Display:

- Filename
- File type
- Status
- Page count
- Chunk count
- Delete action

Provide:

- Empty state before documents exist
- Loading skeleton
- Failed-document state
- Delete confirmation
- A successful removal toast or inline status

### Query

The query form should:

- Require a non-empty question
- Submit with Enter or a button
- Support an optional top-k control
- Disable repeat submission while pending
- Cancel or ignore stale requests when a new request starts
- Preserve the latest answer in the page state

Do not show arbitrary model output as HTML. Render plain text or safe React
elements only.

### Answer

For a successful answer:

- Render the answer in readable paragraphs
- Highlight or format numbered citations
- Render a citation list with:
  - Citation number
  - Filename
  - Page or `Unknown`
  - Section or `Unknown`
  - Snippet
- Show whether citation validation passed
- Optionally show total, embed, retrieve, and LLM timings

For a refusal:

- Show a visually distinct refusal panel
- Use the backend's exact answer as the canonical text
- Do not render the refusal as a normal answer
- Do not invent citations

For invalid citations:

- Show the invalid citation numbers
- Preserve the cleaned answer text
- Mark validation as failed

### Error Handling

Map common statuses:

| Status | UI behavior |
| --- | --- |
| 401 | API-key configuration error |
| 413 | File too large |
| 415 | Unsupported file type |
| 422 | Invalid question or low-text document |
| 429 | Rate limit; show retry guidance |
| 500 | Ingestion/provider failure |
| 502 | Ollama temporarily unavailable |
| 503 | Backend or database unavailable |

The UI must never expose raw provider secrets or full stack traces.

## Recommended Pages

### `/`

A compact workspace with a responsive library column and question area:

- A 300px desktop library with drag-and-drop upload and a compact document list
- A question form and latest grounded answer in the main column
- A mobile library drawer with keyboard dismissal and focus management
- A bottom status bar showing backend, database, and embedding availability

The interface uses light and dark design tokens, IBM Plex Sans for UI text, and
IBM Plex Mono for counts and timings. Keep status text visible alongside status
indicators, filenames truncated with their full value available as a tooltip,
and focus rings visible. The page continues to use the existing `/documents`,
`/query`, and `/health` API calls.

### `/documents`

A document-management page with:

- Upload form
- Status filter
- Document table/cards
- Delete confirmation

### `/query`

A focused search/answer experience with:

- Conversation history with inline citation buttons and evidence cards
- A textarea with Ctrl/Cmd+Enter submission, an Advanced passage-count control,
  and plain-text example links
- A live retrieval/generation status, elapsed time, and request cancellation
- A visual timing strip and a calm refusal state
- Error-category messages with retry actions

The current `/query` response includes cited snippets and pipeline timings, but
does not return similarity scores, the refusal threshold, uncited retrieved
passages, or token counts. The interface labels those details as unavailable
instead of inferring or fabricating them; adding those values requires a
separate API-contract change.

## Visual Requirements

Use a calm, document-oriented interface:

- Neutral background
- Clear information hierarchy
- Accessible form labels
- Keyboard navigation
- Visible focus states
- Distinct statuses for ready, processing, failed, and refusal
- Responsive layout for desktop and mobile
- Loading skeletons instead of layout shifts
- No complex animation in the MVP

## Docker

Add this service to `docker-compose.yml`:

```yaml
frontend:
  build:
    context: ./frontend
  environment:
    NEXT_PUBLIC_API_URL: /api/backend
    BACKEND_API_URL: http://backend:8000
    BACKEND_API_KEY: ${API_KEY:-}
  ports:
    - "3000:3000"
  depends_on:
    - backend
```

The frontend Dockerfile should:

- Install dependencies
- Build the Next.js application
- Run the production server
- Use a non-root node process
- Avoid including `BACKEND_API_KEY` as a build-time value

## Testing

### Component Tests

Test:

- Empty document state
- Upload success
- Upload unsupported type
- Upload server failure
- Ready/processing/failed document statuses
- Question submission
- Cited answer rendering
- Refusal rendering
- Invalid citations
- 401/429/502/503 error states

### API Tests

Mock the Next.js backend proxy and verify:

- `FormData` upload forwarding
- DELETE forwarding
- Query JSON forwarding
- `X-API-Key` header forwarding
- Status and error-body preservation

### End-to-End Tests

Minimum Playwright coverage:

1. Start Docker Compose
2. Upload `faq_customer_support.txt`
3. Confirm the document becomes ready
4. Ask `When is phone support available?`
5. Confirm an answer and citation appear
6. Ask an unanswerable question
7. Confirm the canonical refusal appears
8. Delete the document

Keep end-to-end tests against a real test database or a fully isolated fixture
database.

## Security

- Never return raw backend API keys in browser responses
- Never place `BACKEND_API_KEY` in `NEXT_PUBLIC_*`
- Validate file types in both frontend and backend
- Keep backend CORS limited to trusted browser origins
- Render model output as text
- Avoid storing questions or answers in browser local storage
- Add server-side proxy timeouts
- Add a no-index deployment setting if the product is private

## Accessibility

- Use real `<button>`, `<form>`, and `<label>` elements
- Add `aria-live` for loading and refusal updates
- Add accessible names to icon-only actions
- Preserve keyboard focus after dialog or deletion actions
- Use sufficient contrast for status colors
- Do not rely on color alone for status or validation

## Acceptance Criteria

The frontend is complete when:

- [ ] Docker Compose starts PostgreSQL, backend, and frontend
- [ ] A supported file can be uploaded and deleted
- [ ] Document status and chunk count are visible
- [ ] A question returns an answer and source citations
- [ ] The canonical refusal is visibly distinct
- [ ] Invalid citations are visible
- [ ] Loading, empty, and error states work
- [ ] API credentials remain server-side
- [ ] Component and Playwright tests pass
- [ ] Desktop and mobile layouts are usable
- [ ] UI screenshots are added to the README
