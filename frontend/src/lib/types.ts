export type DocumentStatus = "processing" | "ready" | "failed";

export interface KnowledgeDocument {
  id: string;
  filename: string;
  file_type: string;
  status: DocumentStatus;
  error_message: string | null;
  page_count: number | null;
  chunk_count: number;
}

export interface QueryCitation {
  number: number;
  document: string;
  page: number | null;
  section: string | null;
  snippet: string;
}

export interface QueryRequest {
  question: string;
  top_k?: number;
}

export interface QueryTimings {
  embed_ms: number;
  retrieve_ms: number;
  llm_ms: number;
  total_ms: number;
}

export interface SentenceSupport {
  sentence_index: number;
  sentence: string;
  citation_numbers: number[];
  supported: boolean;
  missing_facts: string[];
}

export interface QueryResponse {
  answer: string;
  refused: boolean;
  citations: QueryCitation[];
  citation_valid: boolean;
  invalid_citations: number[];
  sentence_support: SentenceSupport[];
  timings: QueryTimings;
}

export interface HealthResponse {
  status: "healthy" | "unhealthy";
  database: "connected" | "disconnected";
}

export interface MetricsResponse {
  documents_total: number;
  documents_ready: number;
  documents_failed: number;
  queries_total: number;
  queries_refused: number;
}
