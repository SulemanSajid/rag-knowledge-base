"use client";

import { useState } from "react";
import { ApiError, deleteDocument } from "@/lib/api";
import type { KnowledgeDocument } from "@/lib/types";

interface DocumentListProps {
  documents: KnowledgeDocument[];
  loading: boolean;
  onDeleted: (documentId: string) => void;
  onRefresh: () => void;
}

const STATUS_LABELS: Record<KnowledgeDocument["status"], string> = {
  ready: "Ready",
  processing: "Processing",
  failed: "Failed",
};

export function DocumentList({
  documents,
  loading,
  onDeleted,
  onRefresh,
}: DocumentListProps) {
  const [deletingId, setDeletingId] = useState("");
  const [error, setError] = useState("");

  async function handleDelete(document: KnowledgeDocument) {
    if (!window.confirm(`Delete "${document.filename}" and all its chunks?`)) {
      return;
    }

    setDeletingId(document.id);
    setError("");
    try {
      await deleteDocument(document.id);
      onDeleted(document.id);
    } catch (deleteError) {
      setError(
        deleteError instanceof ApiError && deleteError.status === 0
          ? "Couldn't reach the document service. Try again."
          : "Unable to delete the document. Please try again.",
      );
    } finally {
      setDeletingId("");
    }
  }

  return (
    <section className="panel" aria-labelledby="documents-heading">
      <div className="panel-heading">
        <div>
          <h2 id="documents-heading" className="panel-title">
            Documents
          </h2>
          <p className="panel-description">
            {documents.length} {documents.length === 1 ? "document" : "documents"}
          </p>
        </div>
        <button
          type="button"
          onClick={onRefresh}
          disabled={loading}
          className="button"
        >
          Refresh
        </button>
      </div>

      {error ? (
        <p role="alert" className="message message-error document-list-error">
          {error}
        </p>
      ) : null}

      {loading ? (
        <p className="empty-list" role="status" aria-live="polite">
          Loading documents…
        </p>
      ) : documents.length === 0 ? (
        <p className="empty-list">
          No documents yet. Upload a supported file to start building the library.
        </p>
      ) : (
        <ul className="document-list">
          {documents.map((document) => (
            <li key={document.id} className="document-row">
              <div className="document-copy">
                <p className="filename" title={document.filename}>
                  {document.filename}
                </p>
                <p className="document-meta">
                  {document.file_type.toUpperCase()}
                  {" · "}
                  <span className="mono">{document.chunk_count}</span> chunks
                  {document.page_count !== null ? (
                    <>
                      {" · "}
                      <span className="mono">{document.page_count}</span> pages
                    </>
                  ) : null}
                </p>
                {document.error_message ? (
                  <p className="document-error">{document.error_message}</p>
                ) : null}
              </div>

              <div className="document-controls">
                <span
                  className={`document-status document-status-${document.status}`}
                  data-status={document.status}
                >
                  <span
                    className={`status-dot status-dot-${document.status}`}
                    aria-hidden="true"
                  />
                  {STATUS_LABELS[document.status]}
                </span>
                <button
                  type="button"
                  onClick={() => handleDelete(document)}
                  disabled={deletingId === document.id}
                  className="button button-danger"
                  aria-label={`Delete ${document.filename}`}
                >
                  {deletingId === document.id ? "Deleting…" : "Delete"}
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
