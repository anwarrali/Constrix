export const SCOPE_READ = "mcp:read";
export const SCOPE_PROPOSE = "mcp:propose";

export type McpScope = typeof SCOPE_READ | typeof SCOPE_PROPOSE;

export interface McpToken {
  id: string;
  name: string;
  projectId: string;
  prefix: string;
  scopes: McpScope[];
  createdAt: string;
  expiresAt: string;
  lastUsedAt: string | null;
  revokedAt: string | null;
  active: boolean;
  ownerId: string;
  ownerName: string | null;
}

export interface McpTokenCreateRequest {
  name: string;
  projectId: string;
  scopes?: McpScope[];
  lifetimeDays?: number;
}

export interface McpTokenCreated {
  token: string;
  record: McpToken;
  warning: string;
}

export const isExpired = (token: McpToken): boolean =>
  !token.active && !token.revokedAt;
