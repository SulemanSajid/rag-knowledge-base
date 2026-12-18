import type {
  HealthResponse,
  KnowledgeDocument,
  MetricsResponse,
  QueryRequest,
  QueryResponse,
} from "./types";

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") || "/api/backend";

export class ApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function request<T>(
  path: string,
  init: RequestInit = {},
  timeoutMs = 30_000,
): Promise<T> {
  const controller = new AbortController();
  const externalSignal = init.signal;
  const timeout = window.setTimeout(() => controller.abort(), timeoutMs);
  const abortFromExternalSignal = () => controller.abort();
  if (externalSignal?.aborted) {
    controller.abort();
  } else {
    externalSignal?.addEventListener("abort", abortFromExternalSignal, {
      once: true,
    });
  }

  try {
    const response = await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      signal: controller.signal,
      cache: "no-store",
    });
    const contentType = response.headers.get("content-type") || "";
    const body = contentType.includes("application/json")
      ? await response.json()
      : await response.text();

    if (!response.ok) {
      const detail =
        typeof body === "object" &&
        body !== null &&
        "detail" in body &&
        typeof body.detail === "string"
          ? body.detail
          : `Request failed with status ${response.status}`;
      throw new ApiError(response.status, detail);
    }

    return body as T;
  } catch (error) {
    if (error instanceof ApiError) {
      throw error;
    }
    if (error instanceof DOMException && error.name === "AbortError") {
      throw new ApiError(408, "The request timed out");
    }
    throw new ApiError(0, "Unable to reach the knowledge base service");
  } finally {
    window.clearTimeout(timeout);
    externalSignal?.removeEventListener("abort", abortFromExternalSignal);
  }
}

export async function listDocuments() {
  return request<KnowledgeDocument[]>("/documents");
}

export async function uploadDocument(file: File) {
  const formData = new FormData();
  formData.append("file", file);
  return request<KnowledgeDocument>("/documents", {
    method: "POST",
    body: formData,
  });
}

export async function deleteDocument(documentId: string) {
  await request<null>(`/documents/${encodeURIComponent(documentId)}`, {
    method: "DELETE",
  });
}

export async function queryKnowledge(
  requestBody: QueryRequest,
  signal?: AbortSignal,
) {
  return request<QueryResponse>("/query", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(requestBody),
    signal,
  }, 120_000);
}

export async function getHealth() {
  return request<HealthResponse>("/health");
}

export async function getMetrics() {
  return request<MetricsResponse>("/metrics");
}
