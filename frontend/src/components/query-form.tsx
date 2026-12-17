"use client";

import { useState, type FormEvent } from "react";
import { ApiError, queryKnowledge } from "@/lib/api";
import type { QueryResponse } from "@/lib/types";

interface QueryFormProps {
  onResult: (result: QueryResponse) => void;
  onError: (message: string) => void;
  disabled?: boolean;
}

const EXAMPLE_QUESTIONS = [
  "How long is the return period?",
  "How many days of annual leave do employees get?",
  "What is the warranty on tents?",
];

export function QueryForm({
  onResult,
  onError,
  disabled = false,
}: QueryFormProps) {
  const [question, setQuestion] = useState("");
  const [topK, setTopK] = useState(8);
  const [submitting, setSubmitting] = useState(false);

  async function submitQuestion(event?: FormEvent) {
    event?.preventDefault();
    const trimmedQuestion = question.trim();
    if (!trimmedQuestion) {
      onError("Enter a question before submitting.");
      return;
    }

    setSubmitting(true);
    onError("");
    try {
      const result = await queryKnowledge({
        question: trimmedQuestion,
        top_k: topK,
      });
      onResult(result);
    } catch (error) {
      onError(
        error instanceof ApiError
          ? error.message
          : "Unable to ask the knowledge base.",
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="mb-4">
        <p className="text-xs font-bold uppercase tracking-[0.18em] text-blue-700">
          Ask the knowledge base
        </p>
        <h2 className="mt-1 text-lg font-semibold text-slate-950">
          Question
        </h2>
      </div>

      <form className="space-y-4" onSubmit={submitQuestion}>
        <label className="block">
          <span className="mb-2 block text-sm font-semibold text-slate-700">
            Your question
          </span>
          <textarea
            value={question}
            onChange={(event) => setQuestion(event.target.value)}
            rows={4}
            disabled={submitting || disabled}
            placeholder="Ask about a policy, warranty, meeting, or document..."
            className="w-full resize-y rounded-xl border border-slate-300 px-4 py-3 text-sm text-slate-950 outline-none placeholder:text-slate-400 focus:border-blue-600 focus:ring-4 focus:ring-blue-100 disabled:cursor-not-allowed disabled:bg-slate-50"
          />
        </label>

        <label className="flex items-center justify-between gap-4 text-sm text-slate-600">
          <span className="font-semibold">Retrieved passages</span>
          <select
            value={topK}
            onChange={(event) => setTopK(Number(event.target.value))}
            disabled={submitting || disabled}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-slate-900 outline-none focus:border-blue-600"
          >
            {[3, 5, 8, 10].map((value) => (
              <option key={value} value={value}>
                {value}
              </option>
            ))}
          </select>
        </label>

        <button
          type="submit"
          disabled={submitting || disabled || !question.trim()}
          className="min-h-11 w-full rounded-xl bg-blue-700 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-blue-800 disabled:cursor-not-allowed disabled:opacity-50"
        >
          {submitting ? "Searching..." : "Ask question"}
        </button>
        <p className="sr-only" aria-live="polite">
          {submitting ? "Searching the knowledge base" : ""}
        </p>
      </form>

      <div className="mt-4">
        <p className="mb-2 text-xs font-semibold uppercase tracking-[0.16em] text-slate-400">
          Examples
        </p>
        <div className="flex flex-wrap gap-2">
          {EXAMPLE_QUESTIONS.map((example) => (
            <button
              key={example}
              type="button"
              disabled={submitting || disabled}
              onClick={() => setQuestion(example)}
              className="rounded-full border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-600 hover:border-blue-300 hover:text-blue-700 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {example}
            </button>
          ))}
        </div>
      </div>
    </section>
  );
}
