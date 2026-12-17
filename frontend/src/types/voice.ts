export interface VoiceActionDraft {
  id: string;
  clientActionId: string;
  sequence: number;
  actionType: string;
  targetEntityType?: string;
  targetEntityId?: string;
  extractedPayload: Record<string, unknown>;
  userEditedPayload?: Record<string, unknown>;
  targetSnapshot?: {
    taskId?: string;
    status: string;
    progressPercentage: number;
    updatedAt: string;
  };
  confidence: number;
  missingFields: string[];
  warnings: string[];
  riskLevel: "INFORMATIONAL" | "LOW" | "MEDIUM" | "HIGH";
  requiredEvidence: string[];
  selectedForExecution: boolean;
  executionStatus: string;
  executionError?: string;
}

export interface VoiceClarificationOption {
  value: string;
  label: string;
  status?: string;
  progressPercentage?: number;
  discipline?: string;
  score?: number;
  reasons?: string[];
}

export interface VoiceClarification {
  id: string;
  voiceActionDraftId?: string;
  sequence: number;
  fieldPath: string;
  questionAr: string;
  questionEn: string;
  expectedAnswerType: "TASK_SELECTION" | "NUMBER" | "TEXT" | string;
  options: VoiceClarificationOption[];
  answerText?: string;
  answerSource?: string;
  answeredAt?: string;
}

export interface VoiceTaskCandidate {
  taskId: string;
  taskCode?: string;
  name: string;
  status: string;
  progressPercentage: number;
  discipline?: string;
  score: number;
  reasons: string[];
}

export interface VoiceTaskCandidates {
  resolvedTaskId?: string;
  confidence: number;
  candidates: VoiceTaskCandidate[];
}

export interface VoiceLatencyMs {
  transcription?: number;
  context?: number;
  analysis?: number;
  drafting?: number;
  total?: number;
}

export interface VoiceAnswer {
  topic: string;
  text: string;
  language: string;
  textEn: string;
  textAr: string;
  data?: Record<string, unknown>;
}

export interface VoiceCommand {
  id: string;
  projectId: string;
  userId: string;
  taskId?: string;
  fieldSubmissionId?: string;
  rawTranscript?: string;
  normalizedTranscript?: string;
  detectedLanguage?: string;
  status: string;
  rowVersion: number;
  overallConfidence?: number;
  errorCode?: string;
  errorDetail?: string;
  isSavedUpdate?: boolean;
  updateCategory?: string;
  savedAt?: string;
  correctionHistory?: Array<{
    previous: string;
    corrected: string;
    correctedAt: string;
    correctedById: string;
  }>;
  user?: { id: string; fullName: string };
  providerMetadata?: {
    conversationId?: string;
    messages?: Array<{ role: "user" | "assistant"; text: string }>;
    offeredActions?: string[];
    reportIntent?: boolean;
    outputLanguage?: "ar" | "en";
    latencyMs?: VoiceLatencyMs;
    route?: string;
    replyLanguage?: string;
  } & Record<string, unknown>;
  structuredResult?: {
    reportDocument?: import("../features/site-reports/components/ReportDocumentEditor").ReportDocument;
    summary?: string;
    humanSummaryAr?: string;
    humanSummaryEn?: string;
    detectedIntents?: string[];
    suggestedActions?: Array<{
      type: string;
      payload: Record<string, unknown>;
      confidence: number;
    }>;
    answer?: VoiceAnswer;
  };
  actionDrafts: VoiceActionDraft[];
  clarifications: VoiceClarification[];
  actionResults?: Array<{
    actionIndex?: number;
    type: string;
    success: boolean;
    status: string;
    message: string;
    userMessage?: string;
    errorCode?: string;
    entityId?: string;
  }>;
  createdAt: string;
}

export interface VoiceCommandPage {
  items: VoiceCommand[];
  page: number;
  pageSize: number;
  total: number;
}

export interface VoiceReportUpdate {
  voiceCommandId: string;
  actionType: string;
  taskId?: string;
  taskCode?: string;
  taskName?: string;
  discipline?: string;
  beforeState?: Record<string, unknown>;
  afterState?: Record<string, unknown>;
  summary?: string;
  reportedById: string;
  reportedAt: string;
}

export interface VoiceReportReadiness {
  projectId: string;
  reportDate: string;
  ready: boolean;
  updateCount: number;
  taskCount: number;
  disciplines: string[];
  updates: VoiceReportUpdate[];
}

export interface VoiceClientTiming {
  micStartMs?: number;
  recordingMs?: number;
  uploadAndProcessMs?: number;
  firstPartialTranscriptMs?: number;
  totalMs?: number;
}
