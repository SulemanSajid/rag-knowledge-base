"use client";

import { useRef, useState, type ChangeEvent, type FormEvent } from "react";
import { uploadDocument } from "@/lib/api";
import type { KnowledgeDocument } from "@/lib/types";

const ACCEPTED_EXTENSIONS = [".pdf", ".docx", ".txt", ".csv", ".eml"];

interface DocumentUploadProps {
  onUploaded: (document: KnowledgeDocument) => void;
}

export function DocumentUpload({ onUploaded }: DocumentUploadProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [uploading, setUploading] = useState(false);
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

  function handleChange(event: ChangeEvent<HTMLInputElement>) {
    setError("");
    setSuccess("");
    if (!event.target.files?.length) {
      return;
    }
    const validationError = validateFile(event.target.files[0]);
    if (validationError) {
      setError(validationError);
      event.target.value = "";
    }
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setSuccess("");

    const file = inputRef.current?.files?.[0];
    if (!file) {
      setError("Select a document to upload.");
      return;
    }

    const validationError = validateFile(file);
    if (validationError) {
      setError(validationError);
      return;
    }

    setUploading(true);
    try {
      const document = await uploadDocument(file);
      onUploaded(document);
      setSuccess(
        document.status === "ready"
          ? `${document.filename} was indexed successfully.`
          : `${document.filename} was received with status ${document.status}.`,
      );
      if (inputRef.current) {
        inputRef.current.value = "";
      }
    } catch (uploadError) {
      setError(
        uploadError instanceof Error
          ? uploadError.message
          : "Unable to upload the document.",
      );
    } finally {
      setUploading(false);
    }
  }

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="mb-4">
        <h2 className="text-lg font-semibold text-slate-950">Upload document</h2>
        <p className="mt-1 text-sm text-slate-500">
          PDF, DOCX, TXT, CSV, or EML up to 50 MB
        </p>
      </div>

      <form className="space-y-4" onSubmit={handleSubmit}>
        <label className="block">
          <span className="sr-only">Choose a document</span>
          <input
            ref={inputRef}
            type="file"
            accept={ACCEPTED_EXTENSIONS.join(",")}
            onChange={handleChange}
            disabled={uploading}
            className="block w-full cursor-pointer rounded-xl border border-dashed border-slate-300 bg-slate-50 px-4 py-3 text-sm text-slate-600 file:mr-4 file:rounded-lg file:border-0 file:bg-slate-900 file:px-4 file:py-2 file:text-sm file:font-semibold file:text-white hover:border-slate-400 disabled:cursor-not-allowed disabled:opacity-60"
          />
        </label>

        {error ? (
          <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">
            {error}
          </p>
        ) : null}
        {success ? (
          <p role="status" className="rounded-lg bg-emerald-50 px-3 py-2 text-sm text-emerald-700">
            {success}
          </p>
        ) : null}

        <button
          type="submit"
          disabled={uploading}
          className="inline-flex min-h-11 w-full items-center justify-center rounded-xl bg-slate-950 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-60"
        >
          {uploading ? "Uploading..." : "Upload and index"}
        </button>
      </form>
    </section>
  );
}
