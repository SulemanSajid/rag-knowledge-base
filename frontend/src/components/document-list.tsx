"use client";

import { useState } from "react";
import { deleteDocument } from "@/lib/api";
import type { KnowledgeDocument } from "@/lib/types";

interface DocumentListProps {
  documents: KnowledgeDocument[];
  loading: boolean;
  onDeleted: (documentId: string) => void;
  onRefresh: () => void;
}

const STATUS_STYLES: Record<KnowledgeDocument["status"], string> = {
  ready: "bg-emerald-50 text-emerald-700 ring-emerald-600/20",
  processing: "bg-amber-50 text-amber-700 ring-amber-600/20",
  failed: "bg-red-50 text-red-700 ring-red-600/20",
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
        deleteError instanceof Error
          ? deleteError.message
          : "Unable to delete the document.",
      );
    } finally {
      setDeletingId("");
    }
  }

  return (
    <section className="rounded-2xl border border-slate-200 bg-white shadow-sm">
      <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
        <div>
          <h2 className="text-lg font-semibold text-slate-950">Documents</h2>
          <p className="mt-1 text-sm text-slate-500">
            {documents.length} {documents.length === 1 ? "document" : "documents"}
          </p>
        </div>
        <button
          type="button"
          onClick={onRefresh}
          disabled={loading}
          className="min-h-10 rounded-lg border border-slate-200 px-3 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-60"
        >
          Refresh
        </button>
      </div>

      {error ? (
        <p role="alert" className="mx-5 mt-4 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">
          {error}
        </p>
      ) : null}

      {loading ? (
        <div className="space-y-3 p-5" aria-label="Loading documents">
          {[1, 2, 3].map((item) => (
            <div
              key={item}
              className="h-16 animate-pulse rounded-xl bg-slate-100"
            />
          ))}
        </div>
      ) : documents.length === 0 ? (
        <div className="px-5 py-12 text-center">
          <p className="font-medium text-slate-800">No documents uploaded</p>
          <p className="mt-1 text-sm text-slate-500">
            Upload a supported file to start building the knowledge base.
          </p>
        </div>
      ) : (
        <ul className="divide-y divide-slate-100">
          {documents.map((document) => (
            <li
              key={document.id}
              className="flex flex-col gap-3 px-5 py-4 sm:flex-row sm:items-center sm:justify-between"
            >
              <div className="min-w-0">
                <p className="truncate font-semibold text-slate-900">
                  {document.filename}
                </p>
                <p className="mt-1 text-sm text-slate-500">
                  {document.file_type.toUpperCase()}
                  {" · "}
                  {document.chunk_count} chunks
                  {document.page_count !== null
                    ? ` · ${document.page_count} pages`
                    : ""}
                </p>
                {document.error_message ? (
                  <p className="mt-2 text-sm text-red-700">
                    {document.error_message}
                  </p>
                ) : null}
              </div>

              <div className="flex shrink-0 items-center gap-2">
                <span
                  className={`rounded-full px-2.5 py-1 text-xs font-semibold ring-1 ring-inset ${STATUS_STYLES[document.status]}`}
                >
                  {document.status}
                </span>
                <button
                  type="button"
                  onClick={() => handleDelete(document)}
                  disabled={deletingId === document.id}
                  className="min-h-9 rounded-lg border border-red-200 px-3 py-1.5 text-sm font-semibold text-red-700 hover:bg-red-50 disabled:cursor-not-allowed disabled:opacity-60"
                >
                  {deletingId === document.id ? "Deleting..." : "Delete"}
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
