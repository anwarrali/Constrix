import { Navigate, useLocation } from "react-router-dom";

const MODULE_RENAMES: Record<string, Record<string, string>> = {
  "/engineer/projects": { dashboard: "my-work" },
  "/consultant-engineer/projects": { dashboard: "review-queue" },
  "/project-manager/projects": {},
};

export const LEGACY_PROJECT_PREFIXES = Object.keys(MODULE_RENAMES);

export const sharedWorkspaceUrl = (
  pathname: string,
  search = "",
  hash = "",
): string | null => {
  const prefix = LEGACY_PROJECT_PREFIXES.find(
    (candidate) => pathname === candidate || pathname.startsWith(`${candidate}/`),
  );
  if (!prefix) return null;

  const rest = pathname.slice(prefix.length).replace(/^\/+/, "");
  if (!rest) return `/projects${search}${hash}`;

  const [projectId, module, ...tail] = rest.split("/");
  if (!module) return `/projects/${projectId}${search}${hash}`;

  const renamed = MODULE_RENAMES[prefix][module] || module;
  const segments = [projectId, renamed, ...tail].filter(Boolean);
  return `/projects/${segments.join("/")}${search}${hash}`;
};

export const LegacyProjectPrefixRedirect = () => {
  const location = useLocation();
  const target = sharedWorkspaceUrl(location.pathname, location.search, location.hash);
  return <Navigate to={target || "/projects"} replace />;
};

export default LegacyProjectPrefixRedirect;
