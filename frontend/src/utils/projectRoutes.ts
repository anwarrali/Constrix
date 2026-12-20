const MODULE_PERMISSIONS: Record<string, string> = {
  dashboard: "task.view_all",
  "my-work": "task.view",
  tasks: "task.view",
  messages: "task.view",
  notifications: "task.view",
  evidence: "task.view",
  collaboration: "task.view",
  requests: "task.view",
  "site-visits": "task.view",
  activity: "task.view",
  "voice-assistant": "task.view",
  documents: "document.view",
  "site-reports": "site_report.view",
  issues: "issue.view",
  "design-changes": "design_change.view",
  costs: "cost_validation.review",
  schedule: "schedule.view",
  milestones: "schedule.view",
  ifc: "ifc.view",
  "ai-intelligence": "ai.view_insights",
  agents: "agents.view",
  "review-queue": "task.review",
  reviews: "task.review",
  history: "task.review",
  "voice-reports": "field_evidence.verify",
  team: "project.manage_members",
  parties: "project.manage_parties",
};

// The client sees progress, milestones, site reports and photos, not the
// engineering work behind them (tasks and the detailed schedule).
export const CLIENT_HIDDEN_MODULES = new Set(["my-work", "tasks", "schedule"]);

export const isClientView = (can: (code: string) => boolean, isInternal: boolean) =>
  !isInternal && can("client_portal.view");

export const portfolioProjectsPath = () => "/projects";

export const projectWorkspaceBase = (projectId: string) =>
  `/projects/${encodeURIComponent(projectId)}`;

const FALLBACK_MODULE = "dashboard";

export const canOpenProjectModule = (
  module: string,
  hasPermission?: (code: string) => boolean,
) => {
  const root = module.replace(/^\/+/, "").split(/[/?]/)[0];
  const required = MODULE_PERMISSIONS[root];
  if (!required) return false;
  if (!hasPermission) return true;
  return hasPermission(required);
};

export const projectLandingModule = (hasPermission?: (code: string) => boolean) =>
  [FALLBACK_MODULE, "my-work", "team", "parties"].find((module) => canOpenProjectModule(module, hasPermission))
  ?? FALLBACK_MODULE;

export const projectEntryPath = (
  project: { id: string; canOpenWork?: boolean },
  hasPermission?: (code: string) => boolean,
) => {
  if (project.canOpenWork === false) {
    const recordOnly = (code: string) =>
      (code === "project.manage_members" || code === "project.manage_parties") && (!hasPermission || hasPermission(code));
    const module = ["team", "parties"].find((name) => canOpenProjectModule(name, recordOnly));
    return module ? `${projectWorkspaceBase(project.id)}/${module}` : portfolioProjectsPath();
  }
  return projectModulePath(project.id, FALLBACK_MODULE, hasPermission);
};

export const projectModulePath = (
  projectId: string,
  module = FALLBACK_MODULE,
  hasPermission?: (code: string) => boolean,
) => {
  const requested = module.replace(/^\/+/, "") || FALLBACK_MODULE;
  const effective = canOpenProjectModule(requested, hasPermission) ? requested : projectLandingModule(hasPermission);
  return `${projectWorkspaceBase(projectId)}/${effective}`;
};

export const portfolioMilestonesPath = (
  projectIds: string[],
  hasPermission?: (code: string) => boolean,
) => (projectIds.length ? projectModulePath(projectIds[0], "milestones", hasPermission) : portfolioProjectsPath());

const ENTITY_TARGETS: Record<string, { module: string; query?: string }> = {
  TASK: { module: "tasks", query: "" },
  ISSUE: { module: "issues", query: "issueId" },
  DESIGN_CHANGE: { module: "design-changes", query: "changeId" },
  SITE_REPORT: { module: "site-reports", query: "reportId" },
  OWNER_REQUEST: { module: "requests", query: "requestId" },
  SITE_VISIT: { module: "site-visits", query: "visitId" },
  AI_INSIGHT: { module: "ai-intelligence", query: "insightId" },
  MILESTONE: { module: "milestones", query: "milestoneId" },
  DOCUMENT: { module: "documents", query: "documentId" },
  FIELD_SUBMISSION: { module: "evidence", query: "submissionId" },
  IFC_MODEL_VERSION: { module: "ifc", query: "versionId" },
  IFC_MODEL_GROUP: { module: "ifc", query: "modelId" },
  IFC_COMPARISON: { module: "ifc", query: "comparisonId" },
  IFC_SUGGESTION: { module: "ai-intelligence", query: "insightId" },
  IFC_COORDINATION_FINDING: { module: "ai-intelligence", query: "insightId" },
  TASK_REVIEW: { module: "reviews", query: "" },
  CONSULTANT_REVIEW: { module: "reviews", query: "" },
  VOICE_ANALYSIS: { module: "voice-reports", query: "analysisId" },
  MESSAGE: { module: "messages", query: "messageId" },
  CONVERSATION: { module: "messages", query: "conversationId" },
  PROJECT: { module: "dashboard" },
  PROJECT_MEMBER: { module: "team" },
  USER: { module: "team", query: "userId" },
};

export const projectEntityPath = (
  projectId: string,
  entityType: string,
  entityId: string,
  hasPermission?: (code: string) => boolean,
) => {
  const target = ENTITY_TARGETS[String(entityType || "").toUpperCase()];
  if (!target) return projectModulePath(projectId, "activity", hasPermission);
  if (!canOpenProjectModule(target.module, hasPermission)) {
    return projectModulePath(projectId, "activity", hasPermission);
  }
  const id = encodeURIComponent(entityId);
  const base = projectModulePath(projectId, target.module, hasPermission);
  if (!entityId) return base;
  return target.query ? `${base}?${target.query}=${id}` : `${base}/${id}`;
};

export const replaceProjectInPath = (pathname: string, nextProjectId: string) => {
  const encoded = encodeURIComponent(nextProjectId);
  return pathname
    .replace(/^\/project-manager\/projects\/[^/]+/, `/projects/${encoded}`)
    .replace(/^\/engineer\/projects\/[^/]+/, `/projects/${encoded}`)
    .replace(/^\/consultant-engineer\/projects\/[^/]+/, `/projects/${encoded}`)
    .replace(/^\/projects\/[^/]+/, `/projects/${encoded}`);
};
