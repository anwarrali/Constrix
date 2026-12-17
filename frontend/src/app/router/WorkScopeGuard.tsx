import { useTranslation } from "react-i18next";
import { Link, Outlet } from "react-router-dom";

import { useProjectWorkspace } from "../../features/projects/context/ProjectWorkspaceContext";
import { ROUTES } from "../../utils/constants";

export const WorkScopeGuard = () => {
  const { t } = useTranslation();
  const { worksInAProject } = useProjectWorkspace();

  if (worksInAProject) return <Outlet />;

  return (
    <div className="page-container">
      <div role="alert" className="mx-auto max-w-xl rounded-xl border bg-card p-6 text-center">
        <h1 className="text-lg font-semibold">{t("workScope.title")}</h1>
        <p className="mt-2 text-sm text-muted-foreground">{t("workScope.explanation")}</p>
        <Link to={ROUTES.PROJECTS} className="mt-4 inline-flex text-sm font-medium text-primary hover:underline">
          {t("workScope.openProjects")}
        </Link>
      </div>
    </div>
  );
};

export default WorkScopeGuard;
