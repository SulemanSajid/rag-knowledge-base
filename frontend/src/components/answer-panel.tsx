"use client";

import type { QueryResponse } from "@/lib/types";

interface AnswerPanelProps {
  result: QueryResponse;
}

export function AnswerPanel({ result }: AnswerPanelProps) {
  if (result.refused) {
    return (
      <section
        role="status"
        className="rounded-2xl border border-amber-200 bg-amber-50 p-5"
      >
        <p className="text-xs font-bold uppercase tracking-[0.18em] text-amber-700">
          Insufficient evidence
        </p>
        <h2 className="mt-2 text-xl font-bold text-amber-950">
          The system did not find a supported answer
        </h2>
        <p className="mt-3 font-medium text-amber-900">{result.answer}</p>
      </section>
    );
  }

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="text-xs font-bold uppercase tracking-[0.18em] text-blue-700">
            Answer
          </p>
          <h2 className="mt-1 text-xl font-bold text-slate-950">Grounded response</h2>
        </div>
        <span
          className={`rounded-full px-3 py-1 text-xs font-semibold ${
            result.citation_valid
              ? "bg-emerald-50 text-emerald-700"
              : "bg-red-50 text-red-700"
          }`}
        >
          {result.citation_valid ? "Citations valid" : "Citation issues"}
        </span>
      </div>

      <p className="mt-4 whitespace-pre-wrap text-[15px] leading-7 text-slate-800">
        {result.answer}
      </p>

      {result.invalid_citations.length > 0 ? (
        <p className="mt-4 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">
          Removed invalid citation numbers:{" "}
          {result.invalid_citations.join(", ")}
        </p>
      ) : null}

      {result.citations.length > 0 ? (
        <div className="mt-5">
          <h3 className="text-sm font-bold text-slate-900">Sources</h3>
          <ol className="mt-3 space-y-3">
            {result.citations.map((citation) => (
              <li
                key={`${citation.number}-${citation.document}-${citation.page}`}
                className="rounded-xl border border-slate-200 bg-slate-50 p-4"
              >
                <div className="flex items-start gap-3">
                  <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-slate-950 text-xs font-bold text-white">
                    {citation.number}
                  </span>
                  <div className="min-w-0">
                    <p className="font-semibold text-slate-900">
                      {citation.document}
                    </p>
                    <p className="mt-1 text-xs text-slate-500">
                      Page {citation.page ?? "unknown"}
                      {" · "}
                      {citation.section ?? "Unknown section"}
                    </p>
                    <p className="mt-3 text-sm leading-6 text-slate-700">
                      {citation.snippet}
                    </p>
                  </div>
                </div>
              </li>
            ))}
          </ol>
        </div>
      ) : null}

      <div className="mt-5 grid grid-cols-2 gap-2 border-t border-slate-100 pt-4 text-xs text-slate-500 sm:grid-cols-4">
        <p>Embed: {Math.round(result.timings.embed_ms)} ms</p>
        <p>Retrieve: {Math.round(result.timings.retrieve_ms)} ms</p>
        <p>LLM: {Math.round(result.timings.llm_ms)} ms</p>
        <p>Total: {Math.round(result.timings.total_ms)} ms</p>
      </div>
    </section>
  );
}
