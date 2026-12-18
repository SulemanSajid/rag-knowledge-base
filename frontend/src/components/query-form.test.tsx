import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { QueryForm } from "./query-form";

vi.mock("@/lib/api", () => ({
  ApiError: class ApiError extends Error {
    status: number;

    constructor(status: number, message: string) {
      super(message);
      this.status = status;
    }
  },
  queryKnowledge: vi.fn(),
}));

import { ApiError, queryKnowledge } from "@/lib/api";

describe("QueryForm", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("requires a non-empty question", () => {
    render(
      <QueryForm
        onResult={vi.fn()}
        onOpenLibrary={vi.fn()}
        disabled={false}
      />,
    );

    fireEvent.submit(screen.getByRole("button", { name: "Ask question" }).closest("form")!);

    expect(
      screen.getByText("Enter a question before submitting."),
    ).toBeInTheDocument();
  });

  it("submits the question and top-k value", async () => {
    vi.mocked(queryKnowledge).mockResolvedValue({
      answer: "30 days [1].",
      refused: false,
      citation_valid: true,
      invalid_citations: [],
      citations: [],
      sentence_support: [],
      timings: {
        embed_ms: 1,
        retrieve_ms: 2,
        llm_ms: 3,
        total_ms: 6,
      },
    });
    const onResult = vi.fn();
    render(
      <QueryForm
        onResult={onResult}
        onOpenLibrary={vi.fn()}
        disabled={false}
      />,
    );

    fireEvent.change(
      screen.getByLabelText("Your question"),
      { target: { value: "How long is the return period?" } },
    );
    fireEvent.change(screen.getByLabelText("Passages"), {
      target: { value: "5" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Ask question" }));

    await vi.waitFor(() =>
      expect(queryKnowledge).toHaveBeenCalledWith(
        {
          question: "How long is the return period?",
          top_k: 5,
        },
        expect.any(AbortSignal),
      ),
    );
  });

  it("submits on Ctrl+Enter and retains the question with an error retry action", async () => {
    vi.mocked(queryKnowledge).mockRejectedValueOnce(
      new ApiError(503, "provider details"),
    );
    render(
      <QueryForm
        onResult={vi.fn()}
        onOpenLibrary={vi.fn()}
        disabled={false}
      />,
    );

    const textarea = screen.getByLabelText("Your question");
    fireEvent.change(textarea, { target: { value: "How long is the warranty?" } });
    fireEvent.keyDown(textarea, { key: "Enter", ctrlKey: true });

    await screen.findByRole("alert");
    expect(
      screen.getByText("The chat model isn't available. Is Ollama running?"),
    ).toBeInTheDocument();
    expect(textarea).toHaveValue("How long is the warranty?");
    expect(screen.getByRole("button", { name: "Retry" })).toBeInTheDocument();
    expect(queryKnowledge).toHaveBeenCalledWith(
      { question: "How long is the warranty?", top_k: 8 },
      expect.any(AbortSignal),
    );
    await waitFor(() => expect(textarea).not.toBeDisabled());
  });

  it("aborts an in-flight query when Cancel is clicked", async () => {
    let requestSignal: AbortSignal | undefined;
    vi.mocked(queryKnowledge).mockImplementation(
      (_body, signal) =>
        new Promise((_, reject) => {
          requestSignal = signal;
          signal?.addEventListener("abort", () => {
            reject(new DOMException("Request canceled", "AbortError"));
          });
        }),
    );
    render(
      <QueryForm
        onResult={vi.fn()}
        onOpenLibrary={vi.fn()}
        disabled={false}
      />,
    );

    fireEvent.change(screen.getByLabelText("Your question"), {
      target: { value: "How long is the warranty?" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Ask question" }));
    fireEvent.click(await screen.findByRole("button", { name: "Cancel" }));

    await waitFor(() => expect(requestSignal?.aborted).toBe(true));
    await waitFor(() =>
      expect(
        screen.queryByRole("status", { name: "Answer in progress" }),
      ).not.toBeInTheDocument(),
    );
  });
});
