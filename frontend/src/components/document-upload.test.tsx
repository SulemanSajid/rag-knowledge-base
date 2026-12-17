import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { DocumentUpload } from "./document-upload";

vi.mock("@/lib/api", () => ({
  uploadDocument: vi.fn(),
}));

describe("DocumentUpload", () => {
  it("rejects unsupported file extensions", () => {
    render(<DocumentUpload onUploaded={vi.fn()} />);
    const input = screen.getByLabelText("Choose a document");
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
    const input = screen.getByLabelText("Choose a document");
    const supported = new File(["policy"], "policy.pdf", {
      type: "application/pdf",
    });

    fireEvent.change(input, { target: { files: [supported] } });

    expect(
      screen.queryByText("Choose a PDF, DOCX, TXT, CSV, or EML file."),
    ).not.toBeInTheDocument();
  });
});
