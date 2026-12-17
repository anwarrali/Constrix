import { createContext, useContext, useEffect, useMemo, useState } from "react";
import { errorMessage } from "../../../utils/errorMessage";
import { useLocation } from "react-router-dom";
import api from "../../../services/api";
import { useRole } from "../../../hooks/useRole";
import { usePermissionStore } from "../../../app/store/permission.store";
import type { Project } from "../../../types/project";
import { portfolioProjectsPath, projectModulePath } from "../../../utils/projectRoutes";

interface ProjectWorkspaceValue {
  projectId?: string;
  project: Project | null;
  assignedProjects: Project[];
  projectsLoaded: boolean;
  worksInAProject: boolean;
  isProjectWorkspace: boolean;
  isLoading: boolean;
  error: string;
  path: (module: string) => string;
  portfolioPath: string;
}

const ProjectWorkspaceContext = createContext<ProjectWorkspaceValue | null>(null);

const WORKSPACE_PATTERNS = [
  /^\/projects\/([^/]+)(?:\/|$)/,
  /^\/project-manager\/projects\/([^/]+)(?:\/|$)/,
  /^\/engineer\/projects\/([^/]+)(?:\/|$)/,
  /^\/consultant-engineer\/projects\/([^/]+)(?:\/|$)/,
];

export const ProjectWorkspaceProvider = ({ children }: { children: React.ReactNode }) => {
  const location = useLocation();
  const { hasCapability } = useRole();
  const projectId = useMemo(() => {
    for (const pattern of WORKSPACE_PATTERNS) {
      const match = location.pathname.match(pattern);
      if (match?.[1]) return decodeURIComponent(match[1]);
    }
    return undefined;
  }, [location.pathname]);

  const isProjectWorkspace = Boolean(projectId);
  const enterProject = usePermissionStore((state) => state.enterProject);
  const leaveProject = usePermissionStore((state) => state.leaveProject);
  useEffect(() => {
    if (projectId) void enterProject(projectId);
    else leaveProject();
  }, [projectId, enterProject, leaveProject]);
  const [project, setProject] = useState<Project | null>(null);
  const [assignedProjects, setAssignedProjects] = useState<Project[]>([]);
  const [projectsLoaded, setProjectsLoaded] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let cancelled = false;
    setIsLoading(true);
    setError("");
    Promise.all([
      api.projects.list({ limit: 100 }),
      projectId ? api.projects.getById(projectId) : Promise.resolve(null),
    ]).then(([response, activeProject]) => {
      if (cancelled) return;
      const projects = response.data || [];
      setAssignedProjects(projects);
      setProjectsLoaded(true);
      setProject(activeProject);
      if (projectId && !projects.some((item) => item.id === projectId)) {
        setError("This project is not assigned to your account.");
        setProject(null);
      }
    }).catch((err: any) => {
      if (cancelled) return;
      setProjectsLoaded(true);
      setProject(null);
      setError(errorMessage(err, "Unable to load the selected project workspace."));
    }).finally(() => { if (!cancelled) setIsLoading(false); });
    return () => { cancelled = true; };
  }, [projectId]);

  const value = useMemo<ProjectWorkspaceValue>(() => ({
    projectId,
    project,
    assignedProjects,
    projectsLoaded,
    worksInAProject: !projectsLoaded || assignedProjects.some((item) => item.canOpenWork !== false),
    isProjectWorkspace,
    isLoading,
    error,
    path: (module: string) => (
      projectId
        ? projectModulePath(projectId, module, hasCapability)
        : portfolioProjectsPath()
    ),
    portfolioPath: portfolioProjectsPath(),
  }), [projectId, project, assignedProjects, projectsLoaded, isProjectWorkspace, isLoading, error, hasCapability]);

  return <ProjectWorkspaceContext.Provider value={value}>{children}</ProjectWorkspaceContext.Provider>;
};

export const useProjectWorkspace = () => {
  const context = useContext(ProjectWorkspaceContext);
  if (!context) throw new Error("useProjectWorkspace must be used inside ProjectWorkspaceProvider");
  return context;
};
