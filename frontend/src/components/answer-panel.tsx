"use client";

import { useState } from "react";
import type { QueryResponse } from "@/lib/types";

interface AnswerPanelProps {
  result: QueryResponse;
  question: string;
  entryId: string;
}

export function AnswerPanel({ result, question, entryId }: AnswerPanelProps) {
  const [highlightedCitation, setHighlightedCitation] = useState<number | null>(
    null,
  );
  const availableCitations = new Map(
    result.citations.map((citation) => [citation.number, citation]),
  );
  const supportBySentence = new Map(
    result.sentence_support.map((support) => [
      support.sentence_index,
      support,
    ]),
  );
  const verifiedSentenceCount = result.sentence_support.filter(
    (support) => support.supported,
  ).length;
  const hasUnverifiedSentences = result.sentence_support.some(
    (support) => !support.supported,
  );
  const allStatementsSupported =
    result.sentence_support.length > 0 && !hasUnverifiedSentences;

  function goToCitation(number: number) {
    const element = document.getElementById(
      `evidence-${entryId}-${number}`,
    );
    if (!element) {
      return;
    }
    setHighlightedCitation(number);
    element.scrollIntoView({ behavior: "smooth", block: "center" });
  }

  function renderAnswer() {
    let sentenceIndex = 0;
    const segments: { sentence: string; separator: string }[] = [];
    const boundaryPattern =
      /(?<=[.!?])\s+(?!\[\d+\])|(?<=\])\s+(?=[A-Z0-9"'“])/g;
    let segmentStart = 0;
    for (const boundary of result.answer.matchAll(boundaryPattern)) {
      const boundaryStart = boundary.index ?? segmentStart;
      segments.push({
        sentence: result.answer.slice(segmentStart, boundaryStart),
        separator: boundary[0],
      });
      segmentStart = boundaryStart + boundary[0].length;
    }
    segments.push({
      sentence: result.answer.slice(segmentStart),
      separator: "",
    });

    return segments.flatMap(({ sentence, separator }) => {
      const currentSentenceIndex = sentenceIndex;
      sentenceIndex += 1;
      const support = supportBySentence.get(currentSentenceIndex);
      const citationParts = sentence.split(/(\[\d+\])/g);
      const renderedSentence = (
        <span
          key={`${currentSentenceIndex}-${sentence}`}
          className={
            support && !support.supported ? "sentence-unverified" : undefined
          }
          title={
            support && !support.supported
              ? `Not found in cited passage: ${support.missing_facts.join(", ")}`
              : undefined
          }
        >
          {citationParts.map((part, citationIndex) => {
            const match = /^\[(\d+)\]$/.exec(part);
            const number = match ? Number(match[1]) : null;
            const citation =
              number === null ? undefined : availableCitations.get(number);
            if (!citation || number === null) {
              return <span key={`${citationIndex}-${part}`}>{part}</span>;
            }
            return (
              <button
                key={`${citationIndex}-${part}`}
                type="button"
                className="inline-citation"
                title={citation.document}
                aria-label={`Go to citation ${number}, ${citation.document}`}
                onClick={() => goToCitation(number)}
              >
                {part}
              </button>
            );
          })}
        </span>
      );
      if (!separator) {
        return [renderedSentence];
      }
      return [
        renderedSentence,
        <span key={`separator-${currentSentenceIndex}`}>{separator}</span>,
      ];
    });
  }

  const timingTotal =
    result.timings.embed_ms +
    result.timings.retrieve_ms +
    result.timings.llm_ms;
  const timingDenominator = Math.max(result.timings.total_ms, timingTotal, 1);
  const embedWidth = (result.timings.embed_ms / timingDenominator) * 100;
  const retrieveWidth = (result.timings.retrieve_ms / timingDenominator) * 100;
  const generateWidth = (result.timings.llm_ms / timingDenominator) * 100;

  if (result.refused) {
    return (
      <section
        className="conversation-entry"
        aria-labelledby={`refusal-heading-${entryId}`}
      >
        <h3 className="conversation-question">{question}</h3>
        <div className="panel answer-panel answer-refusal">
          <h2 id={`refusal-heading-${entryId}`} className="answer-title">
            No supporting passage found
          </h2>
          <p className="refusal-explanation">
            The documents in your library don&apos;t answer this question with
            enough supporting evidence.
          </p>
          <p className="refusal-score mono">
            Top similarity: unavailable · refusal threshold: unavailable
          </p>
          <details className="other-passages">
            <summary>Closest passages not used</summary>
            <p>
              The /query response does not include retrieved passages or their
              similarity scores.
            </p>
          </details>
          <TimingStrip
            result={result}
            embedWidth={embedWidth}
            retrieveWidth={retrieveWidth}
            generateWidth={generateWidth}
          />
        </div>
      </section>
    );
  }

  return (
    <section
      className="conversation-entry"
      aria-labelledby={`answer-heading-${entryId}`}
    >
      <h3 className="conversation-question">{question}</h3>
      <div className="panel answer-panel">
        <div className="answer-header">
          <h2 id={`answer-heading-${entryId}`} className="answer-title">
            Answer
          </h2>
          <p
            className={`answer-status${!result.citation_valid || hasUnverifiedSentences ? " answer-status-invalid" : ""}`}
            role="status"
          >
            {result.citation_valid
              ? "Citation numbers valid"
              : "Citation numbers invalid"}
          </p>
        </div>

        <p
          className={`support-status${hasUnverifiedSentences ? " support-status-unverified" : allStatementsSupported ? " support-status-verified" : ""}`}
          role="status"
        >
          {result.sentence_support.length > 0
            ? `${verifiedSentenceCount} of ${result.sentence_support.length} statements verified`
            : "No cited statements to verify"}
        </p>

        <p className="answer-body">{renderAnswer()}</p>

        {result.invalid_citations.length > 0 ? (
          <p className="message message-error">
            Invalid citation numbers:{" "}
            <span className="mono">{result.invalid_citations.join(", ")}</span>
          </p>
        ) : null}

        <section className="citation-section" aria-labelledby={`evidence-heading-${entryId}`}>
          <h3 id={`evidence-heading-${entryId}`} className="panel-title">
            Evidence
          </h3>
          {result.citations.length > 0 ? (
            <ol className="citation-list">
              {result.citations.map((citation) => (
                <li
                  key={`${citation.number}-${citation.document}-${citation.page}`}
                  id={`evidence-${entryId}-${citation.number}`}
                  className={`citation-card${highlightedCitation === citation.number ? " is-highlighted" : ""}`}
                >
                  <div className="citation-card-heading">
                    <span className="citation-number">
                      [{citation.number}]
                    </span>
                    <div className="citation-copy">
                      <p className="citation-name" title={citation.document}>
                        {citation.document}
                      </p>
                      <p className="citation-meta">
                        Page <span className="mono">{citation.page ?? "unknown"}</span>
                        {" · "}
                        {citation.section ?? "Unknown section"}
                      </p>
                    </div>
                    <span className="similarity-score mono">
                      Score unavailable
                    </span>
                  </div>
                  <blockquote className="citation-snippet">
                    {citation.snippet}
                  </blockquote>
                </li>
              ))}
            </ol>
          ) : (
            <p className="evidence-empty">
              The response did not include cited passages.
            </p>
          )}
          <details className="other-passages">
            <summary>Other retrieved passages</summary>
            <p>
              The /query response only includes passages cited in the answer;
              other retrieved passages are not available here.
            </p>
          </details>
        </section>

        <TimingStrip
          result={result}
          embedWidth={embedWidth}
          retrieveWidth={retrieveWidth}
          generateWidth={generateWidth}
        />
      </div>
    </section>
  );
}

function TimingStrip({
  result,
  embedWidth,
  retrieveWidth,
  generateWidth,
}: {
  result: QueryResponse;
  embedWidth: number;
  retrieveWidth: number;
  generateWidth: number;
}) {
  return (
    <section className="timing-strip" aria-label="Query performance">
      <div className="timing-bar" aria-hidden="true">
        <span className="timing-segment timing-embed" style={{ width: `${embedWidth}%` }} />
        <span className="timing-segment timing-retrieve" style={{ width: `${retrieveWidth}%` }} />
        <span className="timing-segment timing-generate" style={{ width: `${generateWidth}%` }} />
      </div>
      <div className="timing-labels mono">
        <span>Embed {Math.round(result.timings.embed_ms)} ms</span>
        <span>Retrieve {Math.round(result.timings.retrieve_ms)} ms</span>
        <span>Generate {Math.round(result.timings.llm_ms)} ms</span>
      </div>
      <div className="timing-summary mono">
        <span>Total {Math.round(result.timings.total_ms)} ms</span>
        <span>Tokens not reported</span>
      </div>
    </section>
  );
}
