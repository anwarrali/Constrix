export type IngestionStatus =
  | "UPLOADED"
  | "VALIDATING"
  | "CLASSIFIED"
  | "QUEUED"
  | "PROCESSING"
  | "READY"
  | "PARTIAL"
  | "FAILED";

export type FileCategory =
  | "IFC"
  | "PDF"
  | "DOC"
  | "DOCX"
  | "XLS"
  | "XLSX"
  | "DRAWING"
  | "IMAGE"
  | "TEXT"
  | "ZIP_PACKAGE"
  | "OTHER";

export interface IngestionError {
  code: string;
  title: string;
  description: string;
  retryable: boolean;
  suggestedAction: string;
}

export interface IngestedFile {
  id: string;
  projectId: string;
  uploadedById: string;
  parentFileId?: string | null;

  originalFilename: string;
  contentType?: string | null;
  detectedFormat?: string | null;
  fileCategory: FileCategory;
  documentKind?: string | null;
  fileSizeBytes: number;

  status: IngestionStatus;
  progress: number;
  processorName?: string | null;
  error?: IngestionError | null;

  classificationJson: Record<string, unknown>;
  metadataJson: Record<string, unknown>;

  checksumSha256?: string | null;
  duplicateOfId?: string | null;
  sourceEntityType?: string | null;
  sourceEntityId?: string | null;

  processingStartedAt?: string | null;
  processingCompletedAt?: string | null;

  indexStatus?: IndexStatus;
  indexedAt?: string | null;
  indexError?: string | null;
  createdAt: string;
  updatedAt: string;
}

export type IndexStatus = "NOT_INDEXED" | "INDEXING" | "READY" | "FAILED";

export const INDEX_PICKUP_GRACE_MS = 2 * 60 * 1000;

export const awaitsIndexing = (file: IngestedFile, now: number): boolean => {
  if (file.indexStatus === "INDEXING") return true;
  if (file.indexStatus && file.indexStatus !== "NOT_INDEXED") return false;
  if (!["READY", "PARTIAL"].includes(file.status) || file.duplicateOfId) return false;
  if (file.metadataJson?.extraction !== "TEXT" || !file.processingCompletedAt) return false;
  return now - Date.parse(file.processingCompletedAt) < INDEX_PICKUP_GRACE_MS;
};

export interface IngestedFilePage {
  items: IngestedFile[];
  total: number;
  limit: number;
  offset: number;
}

export interface IngestionUploadConstraints {
  maxFileBytes: number;
  maxFileMb: number;
  acceptedExtensions: string[];
  maxPackageEntries: number;
  maxPackageTotalBytes: number;
  maxPackageDepth: number;
  categories: FileCategory[];
}

export interface IngestionRetryResult {
  file: IngestedFile;
  queued: boolean;
}

export interface IngestedFileFilters {
  category?: FileCategory;
  status?: IngestionStatus;
  parentId?: string;
  rootOnly?: boolean;
  limit?: number;
  offset?: number;
}

export const IN_FLIGHT_STATUSES: readonly IngestionStatus[] = [
  "UPLOADED",
  "VALIDATING",
  "CLASSIFIED",
  "QUEUED",
  "PROCESSING",
];

export const isInFlight = (status: IngestionStatus): boolean =>
  IN_FLIGHT_STATUSES.includes(status);
