import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { AnswerPanel } from "./answer-panel";
import type { QueryResponse } from "@/lib/types";

const timings = {
  embed_ms: 10,
  retrieve_ms: 20,
  llm_ms: 30,
  total_ms: 60,
};

describe("AnswerPanel", () => {
  it("renders a citation-backed answer and source", () => {
    const result: QueryResponse = {
      answer: "The return period is 30 days [1].",
      refused: false,
      citation_valid: true,
      invalid_citations: [],
      citations: [
        {
          number: 1,
          document: "policy.pdf",
          page: 4,
          section: "Returns",
          snippet: "Items may be returned within 30 days.",
        },
      ],
      sentence_support: [
        {
          sentence_index: 0,
          sentence: "The return period is 30 days [1].",
          citation_numbers: [1],
          supported: true,
          missing_facts: [],
        },
      ],
      timings,
    };

    render(
      <AnswerPanel result={result} question="How long is the return period?" entryId="query-1" />,
    );

    expect(screen.getByText("Citation numbers valid")).toBeInTheDocument();
    expect(screen.getByText("1 of 1 statements verified")).toBeInTheDocument();
    expect(screen.getByText("policy.pdf")).toBeInTheDocument();
    expect(screen.getByText(/Page/)).toBeInTheDocument();
    expect(screen.getByText("4")).toBeInTheDocument();
    expect(screen.getByText("Other retrieved passages")).toBeInTheDocument();
    expect(screen.getByText("Tokens not reported")).toBeInTheDocument();
  });

  it("renders an unavailable-score refusal without presenting it as an error", () => {
    const result: QueryResponse = {
      answer: "I could not find this in the provided documents.",
      refused: true,
      citation_valid: true,
      invalid_citations: [],
      citations: [],
      sentence_support: [],
      timings,
    };

    render(
      <AnswerPanel result={result} question="What is the warranty?" entryId="query-2" />,
    );

    expect(
      screen.getByText("No supporting passage found"),
    ).toBeInTheDocument();
    expect(
      screen.getByText(
        "The documents in your library don't answer this question with enough supporting evidence.",
      ),
    ).toBeInTheDocument();
    expect(
      screen.getByText("Top similarity: unavailable · refusal threshold: unavailable"),
    ).toBeInTheDocument();
  });

  it("links an inline citation to its evidence card", () => {
    const result: QueryResponse = {
      answer: "The return period is 30 days [1].",
      refused: false,
      citation_valid: true,
      invalid_citations: [],
      citations: [
        {
          number: 1,
          document: "policy.pdf",
          page: 4,
          section: "Returns",
          snippet: "Items may be returned within 30 days.",
        },
      ],
      sentence_support: [
        {
          sentence_index: 0,
          sentence: "The return period is 30 days [1].",
          citation_numbers: [1],
          supported: true,
          missing_facts: [],
        },
      ],
      timings,
    };
    const scrollIntoView = vi.fn();
    Element.prototype.scrollIntoView = scrollIntoView;
    render(
      <AnswerPanel result={result} question="Return period?" entryId="query-3" />,
    );

    fireEvent.click(screen.getByRole("button", { name: "Go to citation 1, policy.pdf" }));

    expect(scrollIntoView).toHaveBeenCalled();
    expect(document.getElementById("evidence-query-3-1")).toHaveClass(
      "is-highlighted",
    );
  });

  it("marks unsupported facts with a tooltip and avoids a green status", () => {
    const answer =
      "Suleman is our support contact. [1] The leave is 24 days [1]. Starts on May 5, 2025 [1]. The amount is $1,200 [1].";
    const result: QueryResponse = {
      answer,
      refused: false,
      citation_valid: true,
      invalid_citations: [],
      citations: [
        {
          number: 1,
          document: "staff.pdf",
          page: 1,
          section: "Contacts",
          snippet: "Nouman is our support contact. Leave is 24 days. Starts on May 5, 2025. Amount is $1,200.",
        },
      ],
      sentence_support: [
        {
          sentence_index: 0,
          sentence: "Suleman is our support contact. [1]",
          citation_numbers: [1],
          supported: false,
          missing_facts: ["Suleman"],
        },
        ...[1, 2, 3].map((sentence_index) => ({
          sentence_index,
          sentence: `Supported statement ${sentence_index} [1].`,
          citation_numbers: [1],
          supported: true,
          missing_facts: [],
        })),
      ],
      timings,
    };

    render(<AnswerPanel result={result} question="Who is our contact?" entryId="query-4" />);

    expect(screen.getByText("3 of 4 statements verified")).toHaveClass(
      "support-status-unverified",
    );
    expect(screen.getByText("Citation numbers valid")).toHaveClass(
      "answer-status-invalid",
    );
    expect(
      screen.getByText((_, element) => element?.textContent === "Suleman is our support contact. [1]"),
    ).toHaveAttribute("title", "Not found in cited passage: Suleman");
    expect(
      screen.getByText((_, element) => element?.textContent === "Suleman is our support contact. [1]"),
    ).toHaveClass("sentence-unverified");
  });
});
