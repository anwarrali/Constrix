import { useEffect } from "react";
import { useAuthStore } from "../app/store/auth.store";
import { usePermissionStore } from "../app/store/permission.store";

export const usePermissions = () => {
  const user = useAuthStore((state) => state.user);
  const isAuthenticated = useAuthStore((state) => state.isAuthenticated);
  const permissions = usePermissionStore((state) => state.permissions);
  const isLoading = usePermissionStore((state) => state.isLoading);
  const error = usePermissionStore((state) => state.error);
  const loadedForUserId = usePermissionStore((state) => state.loadedForUserId);
  const fetchPermissions = usePermissionStore((state) => state.fetch);
  const clearPermissions = usePermissionStore((state) => state.clear);
  const activeProjectId = usePermissionStore((state) => state.activeProjectId);
  const project = usePermissionStore((state) => state.project);
  const enterProject = usePermissionStore((state) => state.enterProject);

  useEffect(() => {
    if (!isAuthenticated || !user) {
      clearPermissions();
      return;
    }
    if (loadedForUserId !== user.id) {
      void fetchPermissions(user.id);
    }
  }, [isAuthenticated, user, loadedForUserId, fetchPermissions, clearPermissions]);

  const scoped = project && project.id === activeProjectId && project.codes ? project.codes : permissions;
  const hasPermission = (code: string): boolean => scoped?.includes(code) ?? false;
  const hasAnyPermission = (codes: string[]): boolean => codes.some(hasPermission);
  const hasAllPermissions = (codes: string[]): boolean => codes.every(hasPermission);

  return {
    permissions,
    isLoading,
    error,
    isReady: permissions !== null && (!activeProjectId || project?.id === activeProjectId),
    hasPermission,
    hasAnyPermission,
    hasAllPermissions,
    refresh: async () => {
      if (!user) return;
      await fetchPermissions(user.id);
      if (activeProjectId) {
        usePermissionStore.setState({ project: null });
        await enterProject(activeProjectId);
      }
    },
  };
};
