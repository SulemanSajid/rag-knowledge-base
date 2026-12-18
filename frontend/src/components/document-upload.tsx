"use client";

import {
  useRef,
  useState,
  type ChangeEvent,
  type DragEvent,
  type FormEvent,
} from "react";
import { ApiError, uploadDocument } from "@/lib/api";
import type { KnowledgeDocument } from "@/lib/types";

const ACCEPTED_EXTENSIONS = [".pdf", ".docx", ".txt", ".csv", ".eml"];

interface DocumentUploadProps {
  onUploaded: (document: KnowledgeDocument) => void;
  onUploadingChange?: (uploading: boolean) => void;
}

export function DocumentUpload({
  onUploaded,
  onUploadingChange,
}: DocumentUploadProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  function validateFile(file: File) {
    const extension = file.name.includes(".")
      ? `.${file.name.split(".").pop()?.toLowerCase()}`
      : "";
    if (!ACCEPTED_EXTENSIONS.includes(extension)) {
      return "Choose a PDF, DOCX, TXT, CSV, or EML file.";
    }
    if (file.size > 50 * 1024 * 1024) {
      return "The selected file exceeds the 50 MB upload limit.";
    }
    return "";
  }

  function selectFile(file: File | undefined) {
    setError("");
    setSuccess("");
    if (!file) {
      setSelectedFile(null);
      return;
    }
    const validationError = validateFile(file);
    if (validationError) {
      setSelectedFile(null);
      setError(validationError);
      if (inputRef.current) {
        inputRef.current.value = "";
      }
      return;
    }
    setSelectedFile(file);
  }

  function handleChange(event: ChangeEvent<HTMLInputElement>) {
    selectFile(event.target.files?.[0]);
  }

  function handleDrop(event: DragEvent<HTMLLabelElement>) {
    event.preventDefault();
    setDragging(false);
    selectFile(event.dataTransfer.files[0]);
  }

  async function handleSubmit(event?: FormEvent<HTMLFormElement>) {
    event?.preventDefault();
    setError("");
    setSuccess("");

    if (!selectedFile) {
      setError("Select a document to upload.");
      return;
    }

    setUploading(true);
    onUploadingChange?.(true);
    try {
      const document = await uploadDocument(selectedFile);
      onUploaded(document);
      setSuccess(
        document.status === "ready"
          ? `${document.filename} was indexed successfully.`
          : `${document.filename} was received with status ${document.status}.`,
      );
      setSelectedFile(null);
      if (inputRef.current) {
        inputRef.current.value = "";
      }
    } catch (uploadError) {
      if (uploadError instanceof ApiError) {
        setError(
          uploadError.status === 413
            ? "This file is larger than the upload limit."
            : uploadError.status === 415
              ? "This file type isn't supported."
              : uploadError.status === 422
                ? "We couldn't extract enough text from this file."
                : uploadError.status === 503
                  ? "The document service is unavailable. Try again shortly."
                  : "The document couldn't be processed. Please try again.",
        );
      } else {
        setError("The document couldn't be uploaded. Check your connection.");
      }
    } finally {
      setUploading(false);
      onUploadingChange?.(false);
    }
  }

  return (
    <section className="panel upload-panel" aria-labelledby="upload-heading">
      <div className="upload-heading">
        <h2 id="upload-heading" className="panel-title">
          Add documents
        </h2>
        <p className="panel-description">Up to 50 MB per file</p>
      </div>

      <form onSubmit={handleSubmit}>
        <label
          className="drop-zone"
          data-dragging={dragging}
          onDragEnter={(event) => {
            event.preventDefault();
            setDragging(true);
          }}
          onDragOver={(event) => event.preventDefault()}
          onDragLeave={(event) => {
            event.preventDefault();
            setDragging(false);
          }}
          onDrop={handleDrop}
        >
          <input
            ref={inputRef}
            type="file"
            accept={ACCEPTED_EXTENSIONS.join(",")}
            onChange={handleChange}
            disabled={uploading}
            aria-label="Choose a document to upload"
            aria-describedby="upload-help"
          />
          <span className="drop-title">
            {selectedFile
              ? "Document selected"
              : "Drop PDF, DOCX, TXT, CSV or EML files here"}
          </span>
          <span id="upload-help" className="drop-help">
            {selectedFile ? "Click to choose a different file" : "Or select a file"}
          </span>
          {selectedFile ? (
            <span className="selected-file" title={selectedFile.name}>
              {selectedFile.name}
            </span>
          ) : null}
        </label>

        {error ? (
          <div role="alert" className="upload-error">
            <p>{error}</p>
            {selectedFile ? (
              <button
                type="button"
                className="button retry-button"
                disabled={uploading}
                onClick={() => void handleSubmit()}
              >
                Retry upload
              </button>
            ) : null}
          </div>
        ) : null}
        {success ? (
          <p role="status" className="message message-success">
            {success}
          </p>
        ) : null}

        <div className="upload-actions">
          <button
            type="submit"
            disabled={uploading}
            className="button button-primary"
          >
            {uploading ? "Uploading…" : "Upload and index"}
          </button>
        </div>
        {uploading ? (
          <p className="upload-progress" role="status" aria-live="polite">
            <span className="loading-indicator" aria-hidden="true" />
            Uploading and processing{" "}
            <span className="mono">{selectedFile?.name}</span>
          </p>
        ) : null}
      </form>
    </section>
  );
}
