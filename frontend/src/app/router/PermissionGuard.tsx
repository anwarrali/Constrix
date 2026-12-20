import { useTranslation } from "react-i18next";
import { Navigate, Outlet, useLocation } from "react-router-dom";
import { useRole } from "../../hooks/useRole";
import { usePermissionStore } from "../store/permission.store";
import { isClientView, projectModulePath } from "../../utils/projectRoutes";

interface PermissionGuardProps {
  permissions: string[];
  requireAll?: boolean;
  redirectTo?: string;
  hideFromClients?: boolean;
}

export const PermissionGuard = ({
  permissions,
  requireAll = false,
  redirectTo,
  hideFromClients = false,
}: PermissionGuardProps) => {
  const { t } = useTranslation();
  const { hasCapability, permissionsReady, isInternal } = useRole();
  const { pathname } = useLocation();
  const projectId = pathname.match(/^\/projects\/([^/]+)(?:\/|$)/)?.[1];
  const loadedProjectId = usePermissionStore((state) => state.project?.id);

  if (projectId && (!permissionsReady || loadedProjectId !== decodeURIComponent(projectId))) {
    return <div className="p-8 text-center text-sm text-muted-foreground" role="status">{t("common.loading")}</div>;
  }
  if (!permissionsReady) return <Outlet />;

  const allowed = (requireAll
    ? permissions.every((code) => hasCapability(code))
    : permissions.some((code) => hasCapability(code)))
    && !(hideFromClients && isClientView(hasCapability, isInternal));

  if (!allowed) {
    const fallback = projectId
      ? projectModulePath(projectId, "", hasCapability)
      : "/dashboard";
    const target = redirectTo ?? fallback;
    return <Navigate to={target === pathname ? "/projects" : target} replace />;
  }

  return <Outlet />;
};

export default PermissionGuard;
