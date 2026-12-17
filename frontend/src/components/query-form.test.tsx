import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { QueryForm } from "./query-form";

vi.mock("@/lib/api", () => ({
  ApiError: class ApiError extends Error {},
  queryKnowledge: vi.fn(),
}));

import { queryKnowledge } from "@/lib/api";

describe("QueryForm", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("requires a non-empty question", () => {
    const onError = vi.fn();
    render(
      <QueryForm onResult={vi.fn()} onError={onError} disabled={false} />,
    );

    fireEvent.submit(screen.getByRole("button", { name: "Ask question" }).closest("form")!);

    expect(onError).toHaveBeenCalledWith(
      "Enter a question before submitting.",
    );
  });

  it("submits the question and top-k value", async () => {
    vi.mocked(queryKnowledge).mockResolvedValue({
      answer: "30 days [1].",
      refused: false,
      citation_valid: true,
      invalid_citations: [],
      citations: [],
      timings: {
        embed_ms: 1,
        retrieve_ms: 2,
        llm_ms: 3,
        total_ms: 6,
      },
    });
    const onResult = vi.fn();
    render(
      <QueryForm onResult={onResult} onError={vi.fn()} disabled={false} />,
    );

    fireEvent.change(
      screen.getByLabelText("Your question"),
      { target: { value: "How long is the return period?" } },
    );
    fireEvent.change(screen.getByLabelText("Retrieved passages"), {
      target: { value: "5" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Ask question" }));

    await vi.waitFor(() =>
      expect(queryKnowledge).toHaveBeenCalledWith({
        question: "How long is the return period?",
        top_k: 5,
      }),
    );
  });
});
