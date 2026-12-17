import api from "../../../services/api";
import { ENDPOINTS } from "../../../services/endpoints";
import type {
  McpToken,
  McpTokenCreateRequest,
  McpTokenCreated,
} from "../../../types/mcp";

export const mcpTokensService = {
  list: (includeRevoked = false): Promise<McpToken[]> =>
    api.mcpTokens.list(includeRevoked),
  create: (data: McpTokenCreateRequest): Promise<McpTokenCreated> =>
    api.mcpTokens.create(data),
  revoke: (tokenId: string): Promise<void> => api.mcpTokens.revoke(tokenId),
};

export const mcpServerUrl = (projectId: string): string => {
  const base =
    import.meta.env.VITE_API_BASE_URL?.replace(/\/+$/, "") || "/api/v1";
  const absolute = /^https?:\/\//i.test(base)
    ? base
    : `${window.location.origin}${base}`;
  return `${absolute}${ENDPOINTS.MCP.SERVER(projectId)}`;
};

export const mcpClientConfig = (projectId: string, secret: string): string =>
  JSON.stringify(
    {
      mcpServers: {
        "construction-platform": {
          url: mcpServerUrl(projectId),
          headers: { Authorization: `Bearer ${secret}` },
        },
      },
    },
    null,
    2,
  );
