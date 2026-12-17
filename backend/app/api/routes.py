"""Document upload and management API routes."""

import hashlib
import logging
import tempfile
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from pydantic import BaseModel

from app.config import settings
from app.db.documents import DocumentRecord, DocumentRepository
from app.ingestion.chunker import Chunk, chunk_records
from app.ingestion.cleaner import clean_records
from app.ingestion.embedder import (
    EmbeddingProvider,
    create_embedding_provider,
    embed_documents,
)
from app.ingestion.parsers import parse_document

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


class LowTextExtractionError(ValueError):
    """Raised when a document has insufficient extracted text to ingest."""


def get_document_repository() -> DocumentRepository:
    """Create the PostgreSQL repository for one API request."""
    return DocumentRepository(settings.database_url)


@lru_cache(maxsize=1)
def get_embedding_provider() -> EmbeddingProvider:
    """Return the configured, process-wide embedding provider."""
    return create_embedding_provider(settings)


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


@router.post(
    "/documents",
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


@router.get(
    "/documents",
    response_model=list[DocumentResponse],
    summary="List ingested documents",
)
def list_documents(
    repository: DocumentRepository = Depends(get_document_repository),
) -> list[DocumentRecord]:
    """List document statuses with filenames and chunk counts."""
    return repository.list_documents()


@router.delete(
    "/documents/{document_id}",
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
