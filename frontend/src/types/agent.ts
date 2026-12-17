export type Certainty =
  | "FACT"
  | "DETECTED"
  | "INFERRED"
  | "RECOMMENDATION"
  | "UNCERTAIN";

export interface AgentDefinition {
  name: string;
  title: string;
  responsibility: string;
  allowedTools: string[];
  permission: string;
  sourceEngine: string;
  subscribesTo: string[];
}

export interface AgentCatalogue {
  available: AgentDefinition[];
  catalogue: AgentDefinition[];
}

export interface AgentEvidence {
  sourceType: string;
  sourceId: string;
  label: string;
  detail: Record<string, unknown>;
}

export interface AgentFinding {
  code: string;
  certainty: Certainty;
  severity: string;
  confidence: number;
  title: string;
  description: string;
  reason: string;
  recommendedAction: string;
  requiresConfirmation: boolean;
  evidence: AgentEvidence[];
  affected: Record<string, unknown>;
}

export interface AgentToolCall {
  tool: string;
  ok: boolean;
  errorCode: string | null;
  arguments: Record<string, unknown>;
}

export interface AgentRunResult {
  completeness?: "COMPLETE" | "PARTIAL" | "FAILED";
  coverageReasons?: string[];
  agent: string;
  ok: boolean;
  findingCount: number;
  findings: AgentFinding[];
  storedInsightIds: string[];
  toolCalls: AgentToolCall[];
  durationMs: number | null;
  errorCode?: string;
  error?: string;
}

export interface AgentSkip {
  agent: string;
  shouldRun: boolean;
  reason: string;
  skipCode: string | null;
}

export interface OrchestrationReport {
  projectId: string;
  trigger: { type: string; reason: string };
  ran: (AgentRunResult & { reason?: string })[];
  skipped: AgentSkip[];
  failed: (Partial<AgentRunResult> & { agent: string })[];
  agentsRun: number;
  agentsSkipped: number;
  agentsFailed: number;
  findingCount: number;
}

export interface AgentRunRecord {
  id: string;
  agent: string;
  status: string;
  triggerType: string;
  triggerReason: string | null;
  findingCount: number;
  findingCodes: string[];
  highestConfidence: number | null;
  toolCalls: AgentToolCall[];
  insightIds: string[];
  durationMs: number | null;
  errorCode: string | null;
  error: string | null;
  createdAt: string | null;
}

export interface AgentSubscriptions {
  subscriptions: Record<string, string[]>;
  automaticAnalysisEnabled: boolean;
  note: string;
}
