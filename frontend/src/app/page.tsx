"use client";

import { useCallback, useEffect, useState } from "react";
import { DocumentList } from "@/components/document-list";
import { DocumentUpload } from "@/components/document-upload";
import { AnswerPanel } from "@/components/answer-panel";
import { QueryForm } from "@/components/query-form";
import { ApiError, getHealth, listDocuments } from "@/lib/api";
import type {
  HealthResponse,
  KnowledgeDocument,
  QueryResponse,
} from "@/lib/types";

export default function Home() {
  const [documents, setDocuments] = useState<KnowledgeDocument[]>([]);
  const [loadingDocuments, setLoadingDocuments] = useState(true);
  const [documentError, setDocumentError] = useState("");
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [queryResult, setQueryResult] = useState<QueryResponse | null>(null);
  const [queryError, setQueryError] = useState("");

  const refreshDocuments = useCallback(async () => {
    setLoadingDocuments(true);
    setDocumentError("");
    try {
      setDocuments(await listDocuments());
    } catch (error) {
      setDocumentError(
        error instanceof ApiError
          ? error.message
          : "Unable to load documents.",
      );
    } finally {
      setLoadingDocuments(false);
    }
  }, []);

  useEffect(() => {
    void listDocuments()
      .then(setDocuments)
      .catch((error) =>
        setDocumentError(
          error instanceof ApiError
            ? error.message
            : "Unable to load documents.",
        ),
      )
      .finally(() => setLoadingDocuments(false));
    void getHealth()
      .then(setHealth)
      .catch(() => setHealth({ status: "unhealthy", database: "disconnected" }));
  }, []);

  function handleUploaded(document: KnowledgeDocument) {
    setDocuments((current) => {
      const existing = current.some((item) => item.id === document.id);
      return existing
        ? current.map((item) => (item.id === document.id ? document : item))
        : [document, ...current];
    });
  }

  function handleDeleted(documentId: string) {
    setDocuments((current) =>
      current.filter((document) => document.id !== documentId),
    );
  }

  const readyCount = documents.filter(
    (document) => document.status === "ready",
  ).length;

  return (
    <main id="main-content" className="min-h-full bg-slate-50">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-5 py-5 sm:px-8">
          <div>
            <p className="text-xs font-bold uppercase tracking-[0.22em] text-blue-700">
              Knowledge Base
            </p>
            <h1 className="mt-1 text-2xl font-bold text-slate-950">
              Document Library
            </h1>
          </div>
          <div
            role="status"
            aria-live="polite"
            className={`flex items-center gap-2 rounded-full px-3 py-1.5 text-xs font-semibold ${
              health?.status === "healthy"
                ? "bg-emerald-50 text-emerald-700"
                : "bg-red-50 text-red-700"
            }`}
          >
            <span
              className={`h-2 w-2 rounded-full ${
                health?.status === "healthy"
                  ? "bg-emerald-500"
                  : "bg-red-500"
              }`}
            />
            {health?.status === "healthy" ? "Backend online" : "Backend offline"}
          </div>
        </div>
      </header>

      <div className="mx-auto max-w-6xl px-5 py-8 sm:px-8">
        {documentError ? (
          <p
            role="alert"
            className="mb-6 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700"
          >
            {documentError}
          </p>
        ) : null}

        <div className="mb-6 grid gap-4 sm:grid-cols-3">
          <div className="rounded-2xl border border-slate-200 bg-white p-4">
            <p className="text-sm text-slate-500">Documents</p>
            <p className="mt-1 text-2xl font-bold text-slate-950">
              {documents.length}
            </p>
          </div>
          <div className="rounded-2xl border border-slate-200 bg-white p-4">
            <p className="text-sm text-slate-500">Ready</p>
            <p className="mt-1 text-2xl font-bold text-slate-950">
              {readyCount}
            </p>
          </div>
          <div className="rounded-2xl border border-slate-200 bg-white p-4">
            <p className="text-sm text-slate-500">Database</p>
            <p className="mt-1 text-2xl font-bold text-slate-950">
              {health?.database === "connected" ? "Connected" : "Unavailable"}
            </p>
          </div>
        </div>

        <div className="grid items-start gap-6 lg:grid-cols-[340px_minmax(0,1fr)]">
          <div className="space-y-6">
            <DocumentUpload onUploaded={handleUploaded} />
            <QueryForm
              onResult={(result) => {
                setQueryError("");
                setQueryResult(result);
              }}
              onError={setQueryError}
              disabled={readyCount === 0}
            />
          </div>
          <div className="space-y-6">
            <DocumentList
              documents={documents}
              loading={loadingDocuments}
              onDeleted={handleDeleted}
              onRefresh={() => void refreshDocuments()}
            />
            {queryError ? (
              <p
                role="alert"
                className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700"
              >
                {queryError}
              </p>
            ) : null}
            {queryResult ? <AnswerPanel result={queryResult} /> : null}
          </div>
        </div>
      </div>
    </main>
  );
}
