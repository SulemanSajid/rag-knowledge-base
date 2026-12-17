import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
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
      timings,
    };

    render(<AnswerPanel result={result} />);

    expect(screen.getByText("Citations valid")).toBeInTheDocument();
    expect(screen.getByText("policy.pdf")).toBeInTheDocument();
    expect(screen.getByText(/Page 4/)).toBeInTheDocument();
  });

  it("renders the canonical refusal distinctly", () => {
    const result: QueryResponse = {
      answer: "I could not find this in the provided documents.",
      refused: true,
      citation_valid: true,
      invalid_citations: [],
      citations: [],
      timings,
    };

    render(<AnswerPanel result={result} />);

    expect(
      screen.getByText("The system did not find a supported answer"),
    ).toBeInTheDocument();
    expect(
      screen.getByText("I could not find this in the provided documents."),
    ).toBeInTheDocument();
  });
});
