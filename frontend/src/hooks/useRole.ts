import { useTranslation } from "react-i18next";
import { useAuthStore } from "../app/store/auth.store";
import { usePermissions } from "./usePermissions";

export const useRole = () => {
  const { i18n } = useTranslation();
  const user = useAuthStore((state) => state.user);
  const {
    isReady: permissionsReady,
    isLoading: permissionsLoading,
    error: permissionsError,
    hasPermission,
    hasAnyPermission,
    refresh: refreshPermissions,
  } = usePermissions();

  const orgRole = user?.orgRole ?? null;
  const isInternal = orgRole ? orgRole.isInternalOnly : user?.isInternal !== false;

  const locale = (i18n.resolvedLanguage || i18n.language || "en").startsWith("ar") ? "ar" : "en";
  const orgRoleLabel = orgRole
    ? (locale === "ar" ? orgRole.nameAr || orgRole.nameEn : orgRole.nameEn)
    : "";

  return {
    orgRole,
    orgRoleLabel,
    roleLabel: orgRoleLabel,
    isInternal,
    disciplines: user?.disciplines ?? [],
    hasCapability: hasPermission,
    hasAnyCapability: hasAnyPermission,
    permissionsReady,
    permissionsLoading,
    permissionsError,
    refreshPermissions,
  };
};
