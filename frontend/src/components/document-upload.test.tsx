import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { DocumentUpload } from "./document-upload";

vi.mock("@/lib/api", () => ({
  ApiError: class ApiError extends Error {
    status: number;

    constructor(status: number, message: string) {
      super(message);
      this.status = status;
    }
  },
  uploadDocument: vi.fn(),
}));

import { uploadDocument } from "@/lib/api";

describe("DocumentUpload", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("rejects unsupported file extensions", () => {
    render(<DocumentUpload onUploaded={vi.fn()} />);
    const input = screen.getByLabelText("Choose a document to upload");
    const unsupported = new File(["secret"], "private.exe", {
      type: "application/octet-stream",
    });

    fireEvent.change(input, { target: { files: [unsupported] } });

    expect(
      screen.getByText("Choose a PDF, DOCX, TXT, CSV, or EML file."),
    ).toBeInTheDocument();
  });

  it("accepts a supported file", () => {
    render(<DocumentUpload onUploaded={vi.fn()} />);
    const input = screen.getByLabelText("Choose a document to upload");
    const supported = new File(["policy"], "policy.pdf", {
      type: "application/pdf",
    });

    fireEvent.change(input, { target: { files: [supported] } });

    expect(
      screen.queryByText("Choose a PDF, DOCX, TXT, CSV, or EML file."),
    ).not.toBeInTheDocument();
  });

  it("uploads a supported file dropped into the upload area", async () => {
    const document = {
      id: "document-id",
      filename: "policy.pdf",
      file_type: "pdf",
      status: "ready" as const,
      error_message: null,
      page_count: 1,
      chunk_count: 2,
    };
    vi.mocked(uploadDocument).mockResolvedValue(document);
    const onUploaded = vi.fn();
    render(<DocumentUpload onUploaded={onUploaded} />);
    const file = new File(["policy"], "policy.pdf", { type: "application/pdf" });
    const dropZone = screen
      .getByText("Drop PDF, DOCX, TXT, CSV or EML files here")
      .closest("label");

    fireEvent.drop(dropZone!, { dataTransfer: { files: [file] } });
    fireEvent.click(screen.getByRole("button", { name: "Upload and index" }));

    await waitFor(() => {
      expect(uploadDocument).toHaveBeenCalledWith(file);
      expect(onUploaded).toHaveBeenCalledWith(document);
    });
  });

  it("keeps the selected file and offers retry after upload failure", async () => {
    const document = {
      id: "document-id",
      filename: "policy.pdf",
      file_type: "pdf",
      status: "ready" as const,
      error_message: null,
      page_count: 1,
      chunk_count: 2,
    };
    vi.mocked(uploadDocument)
      .mockRejectedValueOnce(new Error("temporary network issue"))
      .mockResolvedValueOnce(document);
    render(<DocumentUpload onUploaded={vi.fn()} />);
    const file = new File(["policy"], "policy.pdf", { type: "application/pdf" });
    const input = screen.getByLabelText("Choose a document to upload");
    fireEvent.change(input, { target: { files: [file] } });

    fireEvent.click(screen.getByRole("button", { name: "Upload and index" }));
    await screen.findByText(
      "The document couldn't be uploaded. Check your connection.",
    );
    fireEvent.click(screen.getByRole("button", { name: "Retry upload" }));

    await waitFor(() => {
      expect(uploadDocument).toHaveBeenCalledTimes(2);
      expect(uploadDocument).toHaveBeenLastCalledWith(file);
    });
  });
});
