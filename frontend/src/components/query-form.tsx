"use client";

import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { ApiError, queryKnowledge } from "@/lib/api";
import type { QueryResponse } from "@/lib/types";

interface QueryFormProps {
  onResult: (result: QueryResponse, question: string) => void;
  disabled?: boolean;
  disabledMessage?: string;
  onOpenLibrary: () => void;
}

const EXAMPLE_QUESTIONS = [
  "How long is the return period?",
  "How many days of annual leave do employees get?",
  "What is the warranty on tents?",
];

export function QueryForm({
  onResult,
  disabled = false,
  disabledMessage = "Your library is empty. Add a document before asking a question.",
  onOpenLibrary,
}: QueryFormProps) {
  const [question, setQuestion] = useState("");
  const [topK, setTopK] = useState(8);
  const [submitting, setSubmitting] = useState(false);
  const [stage, setStage] = useState<"retrieving" | "generating">("retrieving");
  const [elapsedSeconds, setElapsedSeconds] = useState(0);
  const [errorMessage, setErrorMessage] = useState("");
  const activeRequest = useRef<AbortController | null>(null);

  useEffect(() => {
    if (!submitting) {
      return;
    }

    const timer = window.setInterval(
      () => setElapsedSeconds((elapsed) => elapsed + 1),
      1000,
    );
    return () => window.clearInterval(timer);
  }, [submitting]);

  function onQuestionKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
      event.preventDefault();
      void submitQuestion();
    }
  }

  async function submitQuestion(event?: FormEvent) {
    event?.preventDefault();
    const trimmedQuestion = question.trim();
    if (!trimmedQuestion) {
      const message = "Enter a question before submitting.";
      setErrorMessage(message);
      return;
    }

    const controller = new AbortController();
    activeRequest.current = controller;
    setSubmitting(true);
    setStage("retrieving");
    setElapsedSeconds(0);
    setErrorMessage("");
    const generationTimer = window.setTimeout(
      () => setStage("generating"),
      1500,
    );
    try {
      const result = await queryKnowledge({
        question: trimmedQuestion,
        top_k: topK,
      }, controller.signal);
      onResult(result, trimmedQuestion);
      setQuestion("");
    } catch (error) {
      if (!controller.signal.aborted) {
        const message = queryErrorMessage(error);
        setErrorMessage(message);
      }
    } finally {
      window.clearTimeout(generationTimer);
      activeRequest.current = null;
      setSubmitting(false);
    }
  }

  function cancelRequest() {
    activeRequest.current?.abort();
  }

  function chooseExample(example: string) {
    setQuestion(example);
    setErrorMessage("");
  }

  function queryErrorMessage(error: unknown) {
    if (!(error instanceof ApiError)) {
      return "We couldn't reach the knowledge base. Check your connection and try again.";
    }

    switch (error.status) {
      case 401:
        return "The API key isn't configured correctly. Check the service settings.";
      case 408:
        return "The request took too long. Try again.";
      case 422:
        return "That question couldn't be processed. Try rephrasing it.";
      case 429:
        return "Too many requests right now. Wait a moment, then try again.";
      case 502:
      case 503:
        return "The chat model isn't available. Is Ollama running?";
      case 0:
        return "We couldn't reach the knowledge base. Check that the service is running.";
      default:
        return "Something went wrong while answering. Please try again.";
    }
  }

  return (
    <section className="panel query-panel" aria-labelledby="question-heading">
      <div className="query-header">
        <h2 id="question-heading" className="query-title">
          Ask a question
        </h2>
        <p className="query-description">
          Get an answer grounded in the documents in your library.
        </p>
      </div>

      <form onSubmit={submitQuestion}>
        <label htmlFor="question-input" className="field-label">
          Your question
        </label>
        <textarea
          id="question-input"
          value={question}
          onChange={(event) => setQuestion(event.target.value)}
          onKeyDown={onQuestionKeyDown}
          rows={4}
          disabled={submitting || disabled}
          placeholder="Ask about a policy, warranty, meeting, or document..."
          className="text-input"
        />

        <details className="advanced-controls">
          <summary>Advanced</summary>
          <label htmlFor="top-k" className="passage-control">
            <span>Passages: {topK}</span>
            <select
              id="top-k"
              value={topK}
              onChange={(event) => setTopK(Number(event.target.value))}
              disabled={submitting || disabled}
              className="select-input"
              aria-label="Passages"
            >
              {[3, 5, 8, 10].map((value) => (
                <option key={value} value={value}>
                  {value}
                </option>
              ))}
            </select>
          </label>
        </details>

        <div className="query-actions">
          <button
            type="submit"
            disabled={submitting || disabled || !question.trim()}
            className="button button-primary"
          >
            Ask question
          </button>
          <span className="keyboard-hint">Ctrl / ⌘ + Enter</span>
        </div>
      </form>

      {disabled ? (
        <div className="empty-library-notice">
          <p>{disabledMessage}</p>
          <button type="button" className="text-link" onClick={onOpenLibrary}>
            Open your library
          </button>
        </div>
      ) : null}

      {submitting ? (
        <section
          className="query-loading"
          role="status"
          aria-live="polite"
          aria-label="Answer in progress"
        >
          <div className="skeleton-lines" aria-hidden="true">
            <span />
            <span />
            <span />
          </div>
          <div className="loading-status">
            <span className="loading-indicator" aria-hidden="true" />
            <span>
              {stage === "retrieving"
                ? "Retrieving passages"
                : "Generating answer"}
            </span>
            <span className="mono elapsed-time">{elapsedSeconds}s</span>
          </div>
          <button type="button" className="button cancel-button" onClick={cancelRequest}>
            Cancel
          </button>
        </section>
      ) : null}

      {errorMessage ? (
        <div role="alert" className="query-error">
          <p>{errorMessage}</p>
          <button
            type="button"
            className="button retry-button"
            disabled={disabled}
            onClick={() => void submitQuestion()}
          >
            Retry
          </button>
        </div>
      ) : null}

      <div className="example-list" aria-label="Example questions">
        {EXAMPLE_QUESTIONS.map((example) => (
          <button
            key={example}
            type="button"
            disabled={submitting || disabled}
            onClick={() => chooseExample(example)}
            className="example-link"
          >
            {example}
          </button>
        ))}
      </div>
    </section>
  );
}
