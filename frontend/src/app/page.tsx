"use client";

import { useCallback, useEffect, useRef, useState } from "react";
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

type IndicatorState = "healthy" | "unhealthy" | "unknown";

function StatusIndicator({
  label,
  state,
  value,
}: {
  label: string;
  state: IndicatorState;
  value: string;
}) {
  return (
    <div className="status-item">
      <span className={`status-dot status-dot-${state}`} aria-hidden="true" />
      <span className="status-label">
        {label}: <span className="status-value">{value}</span>
      </span>
    </div>
  );
}

function documentRequestError(error: unknown) {
  if (!(error instanceof ApiError)) {
    return "Unable to load documents. Check your connection and try again.";
  }

  if (error.status === 401) {
    return "The API key isn't configured correctly. Check the service settings.";
  }
  if (error.status === 503) {
    return "The document service is unavailable. Try again shortly.";
  }
  if (error.status === 0) {
    return "We couldn't reach the document service. Check that it's running.";
  }
  return "Unable to load documents. Please try again.";
}

export default function Home() {
  const [documents, setDocuments] = useState<KnowledgeDocument[]>([]);
  const [loadingDocuments, setLoadingDocuments] = useState(true);
  const [uploadInProgress, setUploadInProgress] = useState(false);
  const [documentError, setDocumentError] = useState("");
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [conversation, setConversation] = useState<
    { id: string; question: string; result: QueryResponse }[]
  >([]);
  const [embeddingAvailable, setEmbeddingAvailable] = useState(false);
  const [libraryOpen, setLibraryOpen] = useState(false);
  const libraryRef = useRef<HTMLElement>(null);
  const libraryToggleRef = useRef<HTMLButtonElement>(null);
  const conversationEndRef = useRef<HTMLDivElement>(null);
  const nextEntryId = useRef(0);

  const refreshDocuments = useCallback(async () => {
    setLoadingDocuments(true);
    setDocumentError("");
    try {
      const currentDocuments = await listDocuments();
      setDocuments(currentDocuments);
      if (currentDocuments.some((document) => document.status === "ready")) {
        setEmbeddingAvailable(true);
      }
    } catch (error) {
      setDocumentError(documentRequestError(error));
    } finally {
      setLoadingDocuments(false);
    }
  }, []);

  useEffect(() => {
    void listDocuments()
      .then((currentDocuments) => {
        setDocuments(currentDocuments);
        setEmbeddingAvailable(
          currentDocuments.some((document) => document.status === "ready"),
        );
      })
      .catch((error) => setDocumentError(documentRequestError(error)))
      .finally(() => setLoadingDocuments(false));
    void getHealth()
      .then(setHealth)
      .catch(() => setHealth({ status: "unhealthy", database: "disconnected" }));
  }, []);

  useEffect(() => {
    if (!libraryOpen) {
      return;
    }

    const libraryToggle = libraryToggleRef.current;
    const focusableElements = libraryRef.current?.querySelectorAll<HTMLElement>(
      "button:not(:disabled), input:not(:disabled), select:not(:disabled), textarea:not(:disabled), a[href], [tabindex]:not([tabindex='-1'])",
    );
    const firstElement = focusableElements?.[0];
    const lastElement = focusableElements?.[focusableElements.length - 1];
    firstElement?.focus();

    function handleDrawerKeys(event: KeyboardEvent) {
      if (event.key === "Escape") {
        setLibraryOpen(false);
      } else if (event.key === "Tab" && firstElement && lastElement) {
        if (event.shiftKey && document.activeElement === firstElement) {
          event.preventDefault();
          lastElement.focus();
        } else if (!event.shiftKey && document.activeElement === lastElement) {
          event.preventDefault();
          firstElement.focus();
        }
      }
    }

    window.addEventListener("keydown", handleDrawerKeys);
    return () => {
      window.removeEventListener("keydown", handleDrawerKeys);
      libraryToggle?.focus();
    };
  }, [libraryOpen]);

  useEffect(() => {
    conversationEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [conversation]);

  function handleUploaded(document: KnowledgeDocument) {
    setDocuments((current) => {
      const existing = current.some((item) => item.id === document.id);
      return existing
        ? current.map((item) => (item.id === document.id ? document : item))
        : [document, ...current];
    });
    if (document.status === "ready") {
      setEmbeddingAvailable(true);
    }
  }

  function handleDeleted(documentId: string) {
    setDocuments((current) =>
      current.filter((document) => document.id !== documentId),
    );
  }

  const readyCount = documents.filter(
    (document) => document.status === "ready",
  ).length;
  const backendState: IndicatorState =
    health === null
      ? "unknown"
      : health.status === "healthy"
        ? "healthy"
        : "unhealthy";
  const databaseState: IndicatorState =
    health === null
      ? "unknown"
      : health.database === "connected"
        ? "healthy"
        : "unhealthy";
  let queryDisabledMessage =
    "No documents are ready yet. Check the failed upload details in your library.";
  if (uploadInProgress) {
    queryDisabledMessage =
      "A document is uploading and being processed. You can ask once it is ready.";
  } else if (loadingDocuments) {
    queryDisabledMessage =
      "Checking your library. You can ask once a document is ready.";
  } else if (documentError) {
    queryDisabledMessage =
      "We couldn't check your library. Retry the document list before asking.";
  } else if (documents.length === 0) {
    queryDisabledMessage =
      "Your library is empty. Add a document before asking a question.";
  } else if (documents.some((document) => document.status === "processing")) {
    queryDisabledMessage =
      "Your documents are still processing. You can ask a question once at least one is ready.";
  }

  return (
    <div className="site-frame">
      <header className="site-header">
        <div className="header-inner">
          <div className="brand-block">
            <h1 className="brand-title">Knowledge base</h1>
            <p className="brand-subtitle">A library for grounded answers</p>
          </div>
          <button
            ref={libraryToggleRef}
            type="button"
            className="library-toggle"
            aria-controls="library-panel"
            aria-expanded={libraryOpen}
            onClick={() => setLibraryOpen(true)}
          >
            Library ({documents.length})
          </button>
        </div>
      </header>

      <main id="main-content" className="workspace">
        <button
          type="button"
          className={`drawer-backdrop${libraryOpen ? " is-open" : ""}`}
          aria-label="Close document library"
          tabIndex={libraryOpen ? 0 : -1}
          onClick={() => setLibraryOpen(false)}
        />
        <aside
          ref={libraryRef}
          id="library-panel"
          className={`library-column${libraryOpen ? " is-open" : ""}`}
          aria-label="Document library"
          aria-modal={libraryOpen ? true : undefined}
          role={libraryOpen ? "dialog" : "complementary"}
        >
          <button
            type="button"
            className="button close-drawer"
            onClick={() => setLibraryOpen(false)}
          >
            Close library
          </button>
          {documentError ? (
            <div role="alert" className="upload-error">
              <p>{documentError}</p>
              <button
                type="button"
                className="button retry-button"
                onClick={() => void refreshDocuments()}
              >
                Retry
              </button>
            </div>
          ) : null}
          <DocumentUpload
            onUploaded={handleUploaded}
            onUploadingChange={setUploadInProgress}
          />
          <DocumentList
            documents={documents}
            loading={loadingDocuments}
            onDeleted={handleDeleted}
            onRefresh={() => void refreshDocuments()}
          />
        </aside>

        <section className="main-column" aria-label="Ask the knowledge base">
          <QueryForm
            onResult={(result, question) => {
              const entry = {
                id: `query-${++nextEntryId.current}`,
                question,
                result,
              };
              setConversation((current) => [...current, entry]);
              setEmbeddingAvailable(true);
            }}
            disabled={readyCount === 0}
            disabledMessage={queryDisabledMessage}
            onOpenLibrary={() => {
              setLibraryOpen(true);
              libraryToggleRef.current?.focus();
            }}
          />
          {conversation.length > 0 ? (
            <section className="conversation" aria-label="Conversation history">
              {conversation.map((entry) => (
                <AnswerPanel
                  key={entry.id}
                  result={entry.result}
                  question={entry.question}
                  entryId={entry.id}
                />
              ))}
              <div ref={conversationEndRef} />
            </section>
          ) : null}
        </section>
      </main>

      <footer className="status-bar" aria-label="Service status">
        <StatusIndicator
          label="Backend"
          state={backendState}
          value={
            health === null
              ? "Checking"
              : health.status === "healthy"
                ? "Online"
                : "Offline"
          }
        />
        <StatusIndicator
          label="Database"
          state={databaseState}
          value={
            health === null
              ? "Checking"
              : health.database === "connected"
                ? "Connected"
                : "Unavailable"
          }
        />
        <StatusIndicator
          label="Embedding model"
          state={embeddingAvailable ? "healthy" : "unknown"}
          value={embeddingAvailable ? "Verified" : "Not checked"}
        />
      </footer>
    </div>
  );
}
