"""Document upload and management API routes."""

import hashlib
import logging
import tempfile
from collections.abc import Callable
from secrets import compare_digest
from functools import lru_cache
from pathlib import Path
from time import perf_counter
from typing import Literal
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, File, Header, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field

from app.config import settings
from app.db.documents import DocumentRecord, DocumentRepository
from app.db.queries import QueryRepository
from app.generation.citation_check import (
    check_sentence_support,
    normalize_refusal,
    validate_citations,
)
from app.generation.llm import (
    ChatMessage,
    ChatResult,
    LLMProvider,
    create_llm_provider,
)
from app.generation.prompts import REFUSAL_ANSWER, build_query_messages
from app.ingestion.chunker import Chunk, chunk_records
from app.ingestion.cleaner import clean_records
from app.ingestion.embedder import (
    EmbeddingProvider,
    create_embedding_provider,
    embed_documents,
    embed_query,
)
from app.ingestion.parsers import parse_document
from app.retrieval.fusion import reciprocal_rank_fusion
from app.retrieval.keyword import search_chunks_keyword
from app.retrieval.vector import RetrievedChunk, search_chunks

logger = logging.getLogger("rag.documents")
router = APIRouter()
SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt", ".csv", ".eml"}
UPLOAD_READ_SIZE = 64 * 1024


class DocumentResponse(BaseModel):
    """Public document status and ingestion summary."""

    id: UUID
    filename: str
    file_type: str
    status: Literal["processing", "ready", "failed"]
    error_message: str | None
    page_count: int | None
    chunk_count: int

    model_config = {
        "json_schema_extra": {
            "example": {
                "id": "123e4567-e89b-12d3-a456-426614174000",
                "filename": "policy.pdf",
                "file_type": "pdf",
                "status": "ready",
                "error_message": None,
                "page_count": 4,
                "chunk_count": 12,
            }
        }
    }


class QueryRequest(BaseModel):
    """Question and optional result limit for a retrieval query."""

    question: str = Field(min_length=1)
    top_k: int | None = Field(default=None, ge=1, le=100)

    model_config = {
        "json_schema_extra": {
            "example": {
                "question": "How long is the return period?",
                "top_k": 8,
            }
        }
    }


class QueryCitation(BaseModel):
    """A numbered source passage cited in an answer."""

    number: int
    document: str
    page: int | None
    section: str | None
    snippet: str


class QueryTimings(BaseModel):
    """Elapsed milliseconds for each query pipeline stage."""

    embed_ms: float
    retrieve_ms: float
    llm_ms: float
    total_ms: float


class QuerySentenceSupport(BaseModel):
    """Support-check result for one citation-bearing answer sentence."""

    sentence_index: int
    sentence: str
    citation_numbers: list[int]
    supported: bool
    missing_facts: list[str]


class QueryResponse(BaseModel):
    """Grounded answer, citation validation, and stage timings."""

    answer: str
    refused: bool
    citations: list[QueryCitation]
    citation_valid: bool
    invalid_citations: list[int]
    sentence_support: list[QuerySentenceSupport]
    timings: QueryTimings

    model_config = {
        "json_schema_extra": {
            "example": {
                "answer": "The refund window is 30 days from delivery. [1]",
                "refused": False,
                "citations": [
                    {
                        "number": 1,
                        "document": "policy.pdf",
                        "page": 4,
                        "section": "Returns",
                        "snippet": "Refunds may be requested within 30 days...",
                    }
                ],
                "citation_valid": True,
                "invalid_citations": [],
                "sentence_support": [
                    {
                        "sentence_index": 0,
                        "sentence": "The refund window is 30 days from delivery. [1]",
                        "citation_numbers": [1],
                        "supported": True,
                        "missing_facts": [],
                    }
                ],
                "timings": {
                    "embed_ms": 120,
                    "retrieve_ms": 45,
                    "llm_ms": 1400,
                    "total_ms": 1900,
                },
            }
        }
    }


class MetricsResponse(BaseModel):
    """Basic document, query, and refusal counters."""

    documents_total: int
    documents_ready: int
    documents_failed: int
    queries_total: int
    queries_refused: int


class LowTextExtractionError(ValueError):
    """Raised when a document has insufficient extracted text to ingest."""


def get_document_repository() -> DocumentRepository:
    """Create the PostgreSQL repository for one API request."""
    return DocumentRepository(settings.database_url)


def get_query_repository() -> QueryRepository:
    """Create the PostgreSQL repository for retrieval and query history."""
    return QueryRepository(settings.database_url)


def require_api_key(
    api_key: str | None = Header(default=None, alias="X-API-Key"),
) -> None:
    """Require the configured API key when API authentication is enabled."""
    if not settings.api_key:
        return
    if api_key is None or not compare_digest(api_key, settings.api_key):
        raise HTTPException(
            status_code=401,
            detail="Invalid or missing API key",
        )


@lru_cache(maxsize=1)
def get_embedding_provider() -> EmbeddingProvider:
    """Return the configured, process-wide embedding provider."""
    return create_embedding_provider(settings)


@lru_cache(maxsize=1)
def get_llm_provider() -> LLMProvider:
    """Return the configured, process-wide chat provider."""
    return create_llm_provider(settings)


def get_embedding_provider_factory() -> Callable[[], EmbeddingProvider]:
    """Provide lazy embedding-client construction for new ingestions only."""
    return get_embedding_provider


def _embedding_text(chunk: Chunk) -> str:
    """Prefix each chunk's content with its section title for embedding."""
    if chunk.section_title:
        return f"{chunk.section_title}\n\n{chunk.content}"
    return chunk.content


def _existing_document_response(
    document: DocumentRecord,
    response: Response,
) -> DocumentRecord:
    """Use HTTP 200 when idempotency returns a previously stored document."""
    response.status_code = 200
    return document


def _elapsed_ms(started_at: float) -> float:
    """Return elapsed time in milliseconds."""
    return round((perf_counter() - started_at) * 1000, 3)


def _query_citations(
    passages: list[RetrievedChunk],
    cited_numbers: list[int],
) -> list[QueryCitation]:
    """Create response citations for valid, referenced passages."""
    citations: list[QueryCitation] = []
    for number in cited_numbers:
        passage = passages[number - 1]
        snippet = " ".join(passage["content"].split())
        if len(snippet) > 240:
            snippet = f"{snippet[:237].rsplit(' ', maxsplit=1)[0]}..."
        citations.append(
            QueryCitation(
                number=number,
                document=passage["document"],
                page=passage["page"],
                section=passage["section"],
                snippet=snippet,
            )
        )
    return citations


@router.post(
    "/documents",
    dependencies=[Depends(require_api_key)],
    response_model=DocumentResponse,
    status_code=201,
    summary="Upload and ingest a document",
)
def upload_document(
    response: Response,
    file: UploadFile = File(...),
    repository: DocumentRepository = Depends(get_document_repository),
    embedding_provider_factory: Callable[
        [], EmbeddingProvider
    ] = Depends(get_embedding_provider_factory),
) -> DocumentRecord | DocumentResponse:
    """Parse, clean, chunk, embed, and transactionally store a supported file."""
    filename = (file.filename or "").replace("\\", "/").rsplit("/", maxsplit=1)[-1]
    if not filename:
        raise HTTPException(status_code=400, detail="A filename is required")
    extension = Path(filename).suffix.lower()
    if extension not in SUPPORTED_EXTENSIONS:
        allowed = ", ".join(sorted(SUPPORTED_EXTENSIONS))
        raise HTTPException(
            status_code=415,
            detail=f"Unsupported file type {extension or '<none>'}; allowed: {allowed}",
        )

    temporary_path: Path | None = None
    try:
        digest = hashlib.sha256()
        size_bytes = 0
        limit_bytes = settings.max_upload_size_mb * 1024 * 1024
        with tempfile.NamedTemporaryFile(
            mode="wb",
            suffix=extension,
            prefix="rag-upload-",
            delete=False,
        ) as temporary_file:
            temporary_path = Path(temporary_file.name)
            while content := file.file.read(UPLOAD_READ_SIZE):
                size_bytes += len(content)
                if size_bytes > limit_bytes:
                    raise HTTPException(
                        status_code=413,
                        detail=(
                            f"File exceeds the {settings.max_upload_size_mb} MB "
                            "upload limit"
                        ),
                    )
                digest.update(content)
                temporary_file.write(content)

        content_hash = digest.hexdigest()
        existing = repository.find_by_hash(content_hash)
        if existing is not None:
            return _existing_document_response(existing, response)

        document_id = repository.create_processing(
            filename=filename,
            file_type=extension.removeprefix("."),
            content_hash=content_hash,
        )
        if document_id is None:
            raced_document = repository.find_by_hash(content_hash)
            if raced_document is None:
                raise RuntimeError(
                    "Document hash conflict occurred but no existing document was found"
                )
            return _existing_document_response(raced_document, response)

        try:
            records = parse_document(temporary_path)
            cleaned = clean_records(records, source_file=filename)
            if cleaned.flagged:
                raise LowTextExtractionError(
                    cleaned.warning
                    or f"Little or no text extracted from {filename}"
                )

            chunks = chunk_records(cleaned.records, document_id)
            embedding_inputs = [_embedding_text(chunk) for chunk in chunks]
            embedder = embedding_provider_factory()
            embeddings = embed_documents(embedder, embedding_inputs)
            page_count = sum(
                record["page_number"] is not None for record in records
            ) or None
            repository.save_chunks_and_mark_ready(
                document_id=document_id,
                chunks=chunks,
                embeddings=embeddings,
                embedding_model=embedder.model,
                page_count=page_count,
            )
        except LowTextExtractionError as exc:
            repository.mark_failed(document_id, str(exc))
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except Exception as exc:
            error_message = f"Document ingestion failed: {exc}"
            repository.mark_failed(document_id, error_message)
            logger.exception(
                "Document ingestion failed",
                extra={"document_id": str(document_id)},
            )
            raise HTTPException(
                status_code=500,
                detail=error_message,
            ) from exc

        return DocumentResponse(
            id=document_id,
            filename=filename,
            file_type=extension.removeprefix("."),
            status="ready",
            error_message=None,
            page_count=page_count,
            chunk_count=len(chunks),
        )
    finally:
        file.file.close()
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


@router.post(
    "/query",
    dependencies=[Depends(require_api_key)],
    response_model=QueryResponse,
    summary="Retrieve documents and answer a question",
)
def query_documents(
    request: QueryRequest,
    embedding_provider: EmbeddingProvider = Depends(get_embedding_provider),
    llm_provider: LLMProvider = Depends(get_llm_provider),
    repository: QueryRepository = Depends(get_query_repository),
) -> QueryResponse:
    """Retrieve relevant passages, answer with citations, and log the query."""
    question = request.question.strip()
    if not question:
        raise HTTPException(status_code=422, detail="A question is required")

    started_at = perf_counter()
    embed_ms = 0.0
    retrieve_ms = 0.0
    llm_ms = 0.0
    passages: list[RetrievedChunk] = []
    vector_passages: list[RetrievedChunk] = []
    answer: str | None = None
    refused = False
    citation_valid = True
    invalid_citations: list[int] = []
    sentence_support: list[QuerySentenceSupport] = []
    citations: list[QueryCitation] = []
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    upstream_error: httpx.HTTPError | ValueError | None = None

    try:
        stage_started_at = perf_counter()
        try:
            query_embedding = embed_query(embedding_provider, question)
        finally:
            embed_ms = _elapsed_ms(stage_started_at)

        stage_started_at = perf_counter()
        try:
            candidate_top_k = (
                request.top_k
                if request.top_k is not None
                else settings.retrieval_top_k
            )
            candidate_top_k = max(
                candidate_top_k,
                settings.retrieval_candidate_top_k,
            )
            vector_passages = search_chunks(
                repository,
                query_embedding,
                embedding_provider.model,
                candidate_top_k,
            )
            keyword_passages = search_chunks_keyword(
                repository,
                question,
                embedding_provider.model,
                candidate_top_k,
            )
            passages = reciprocal_rank_fusion(
                vector_passages,
                keyword_passages,
                rrf_k=settings.retrieval_rrf_k,
                top_k=(
                    request.top_k
                    if request.top_k is not None
                    else settings.retrieval_top_k
                ),
            )
        finally:
            retrieve_ms = _elapsed_ms(stage_started_at)

        top_score = (
            vector_passages[0]["similarity"] if vector_passages else None
        )
        if (
            top_score is None
            or top_score < settings.retrieval_min_similarity
        ):
            answer = REFUSAL_ANSWER
            refused = True
        else:
            messages: list[ChatMessage] = build_query_messages(question, passages)
            stage_started_at = perf_counter()
            try:
                result: ChatResult = llm_provider.chat_with_usage(messages)
            finally:
                llm_ms = _elapsed_ms(stage_started_at)

            answer, cited_numbers, invalid_citations = validate_citations(
                result.content,
                passages,
            )
            answer = normalize_refusal(answer)
            refused = answer == REFUSAL_ANSWER
            if refused:
                cited_numbers = []
            citation_valid = not invalid_citations and (
                bool(cited_numbers) or refused
            )
            sentence_support = [
                QuerySentenceSupport(**support)
                for support in check_sentence_support(answer, passages)
            ]
            citations = _query_citations(passages, cited_numbers)
            prompt_tokens = result.prompt_tokens
            completion_tokens = result.completion_tokens
    except (httpx.HTTPError, ValueError) as exc:
        upstream_error = exc
        logger.exception(
            "Query provider failed",
            extra={"model": llm_provider.model},
        )

    total_ms = _elapsed_ms(started_at)
    top_score = (
        vector_passages[0]["similarity"] if vector_passages else None
    )
    repository.log_query(
        question=question,
        answer=answer,
        refused=refused,
        retrieved_chunk_ids=[passage["id"] for passage in passages],
        top_score=top_score,
        embed_ms=round(embed_ms),
        retrieve_ms=round(retrieve_ms),
        llm_ms=round(llm_ms),
        total_ms=round(total_ms),
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        model=llm_provider.model,
        error=(
            f"{type(upstream_error).__name__}: {upstream_error}"
            if upstream_error is not None
            else None
        ),
        unverified_sentence_count=sum(
            not sentence.supported for sentence in sentence_support
        ),
    )
    if upstream_error is not None:
        raise HTTPException(
            status_code=503,
            detail="Ollama is temporarily unavailable. Please try again.",
        ) from upstream_error

    if answer is None:
        raise RuntimeError("Query completed without an answer or provider error")
    return QueryResponse(
        answer=answer,
        refused=refused,
        citations=citations,
        citation_valid=citation_valid,
        invalid_citations=invalid_citations,
        sentence_support=sentence_support,
        timings=QueryTimings(
            embed_ms=embed_ms,
            retrieve_ms=retrieve_ms,
            llm_ms=llm_ms,
            total_ms=total_ms,
        ),
    )


@router.get(
    "/documents",
    dependencies=[Depends(require_api_key)],
    response_model=list[DocumentResponse],
    summary="List ingested documents",
)
def list_documents(
    repository: DocumentRepository = Depends(get_document_repository),
) -> list[DocumentRecord]:
    """List document statuses with filenames and chunk counts."""
    return repository.list_documents()


@router.get(
    "/metrics",
    dependencies=[Depends(require_api_key)],
    response_model=MetricsResponse,
    summary="Get basic operational counters",
)
def get_metrics(
    repository: QueryRepository = Depends(get_query_repository),
) -> MetricsResponse:
    """Return document and query counters for monitoring."""
    return MetricsResponse(**repository.get_metrics())


@router.delete(
    "/documents/{document_id}",
    dependencies=[Depends(require_api_key)],
    status_code=204,
    summary="Delete a document",
)
def delete_document(
    document_id: UUID,
    repository: DocumentRepository = Depends(get_document_repository),
) -> Response:
    """Delete a document and rely on the database cascade for its chunks."""
    if not repository.delete(document_id):
        raise HTTPException(status_code=404, detail="Document not found")
    return Response(status_code=204)
