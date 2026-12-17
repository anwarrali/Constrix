export type IndexStatus = "NOT_INDEXED" | "INDEXING" | "READY" | "FAILED";

export interface DocumentIndexStatus {
  documentId: string;
  status: IndexStatus;
  pageCount: number | null;
  chunkCount: number;
  indexedAt: string | null;
  error: string | null;
}

export type RagSourceType = "DOCUMENT" | "INGESTED_FILE";

export interface RagCitation {
  sourceType: RagSourceType;
  documentId: string | null;
  ingestedFileId: string | null;
  title: string;
  page: number;
  snippet: string;
  sheet?: string | null;
  cellRange?: string | null;
}

export interface RagQueryResponse {
  outcome?: string;
  verified?: boolean;
  answer: string;
  found: boolean;
  citations: RagCitation[];
  chunksUsed: number;
}

export interface FileSearchHit {
  sourceType: "DOCUMENT" | "INGESTED_FILE";
  documentId?: string | null;
  ingestedFileId?: string | null;
  title: string;
  format?: string | null;
  documentType?: string | null;
  score: number;
  matchedTerms: string[];
  titleMatch: boolean;
  semantic: boolean;
  snippets: Array<{ page: number; snippet: string }>;
}

export interface FileSearchResponse {
  query: string;
  semantic: boolean;
  results: FileSearchHit[];
  tookMs: number;
}
