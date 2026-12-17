import axios from "../../../services/axios";

export type Permission = {
  code: string;
  group: string;
  label: string;
  description: string;
  projectScoped: boolean;
  adminLocked: boolean;
  officeOnly: boolean;
  neverExternal: boolean;
  prerequisite?: string | null;
  scopeNote?: string | null;
};

export type UserPermissionOverride = {
  id: string;
  userId: string;
  projectId?: string | null;
  permissionCode: string;
  allowed: boolean;
  reason?: string | null;
};

export type PermissionReason =
  | "granted_by_role"
  | "granted_by_project_role"
  | "granted_to_user"
  | "granted_on_project"
  | "admin_locked"
  | "denied_for_user"
  | "denied_on_project"
  | "blocked_external"
  | "blocked_project_access"
  | "account_inactive"
  | "not_granted";

export type PermissionDecision = {
  code: string;
  held: boolean;
  reason: PermissionReason;
  roleGrants: boolean;
  override: boolean | null;
};

export type UserPermissionSummary = {
  userId: string;
  fullName: string;
  email: string;
  roleCode?: string | null;
  roleName?: string | null;
  governingRoleId?: string | null;
  governingRoleName?: string | null;
  governedByOfficeCopy?: boolean;
  status: string;
  projectId?: string | null;
  effectivePermissions: string[];
  overrides: UserPermissionOverride[];
  decisions?: PermissionDecision[];
};

export type ConsultantScope = {
  projectId: string;
  consultantUserId: string;
  consultantName: string;
  approvalMode: string;
  disciplines: (string | null)[];
  engineerUserIds: string[];
};

export const accessControlService = {
  permissions: () => axios.get<Permission[]>("/access-control/permissions").then((r) => r.data),
  user: (userId: string, projectId?: string) =>
    axios.get<UserPermissionSummary>(`/access-control/users/${userId}`, {
      params: projectId ? { project_id: projectId } : undefined,
    }).then((r) => r.data),
  setUserPermission: (userId: string, permissionCode: string, allowed: boolean | null, projectId?: string | null) =>
    axios.put<UserPermissionSummary>(`/access-control/users/${userId}`, {
      permissionCode, allowed, projectId: projectId ?? null,
    }).then((r) => r.data),
  consultants: (projectId: string) =>
    axios.get<ConsultantScope[]>(`/access-control/projects/${projectId}/consultants`).then((r) => r.data),
  setConsultantScope: (projectId: string, consultantUserId: string, engineerUserIds: string[]) =>
    axios.put<ConsultantScope>(`/access-control/projects/${projectId}/consultants`, {
      projectId, consultantUserId, engineerUserIds,
    }).then((r) => r.data),
  mine: (projectId?: string) =>
    axios.get<string[]>("/access-control/me", {
      params: projectId ? { project_id: projectId } : undefined,
    }).then((r) => r.data),
};

export default accessControlService;
