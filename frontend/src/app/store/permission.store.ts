import { create } from "zustand";
import accessControlService from "../../features/admin/services/accessControl.service";

interface PermissionState {
  permissions: string[] | null;
  isLoading: boolean;
  error: string | null;
  loadedForUserId: string | null;
  fetch: (userId: string) => Promise<void>;
  activeProjectId: string | null;
  project: { id: string; codes: string[] | null } | null;
  enterProject: (projectId: string) => Promise<void>;
  leaveProject: () => void;
  revalidate: () => Promise<void>;
  clear: () => void;
}

export const REVALIDATE_MIN_INTERVAL_MS = 5000;
export const PERMISSIONS_STALE_EVENT = "permissions:stale";

let lastRevalidation = 0;

export const usePermissionStore = create<PermissionState>((set, get) => ({
  permissions: null,
  isLoading: false,
  error: null,
  loadedForUserId: null,

  fetch: async (userId: string) => {
    if (get().isLoading) return;
    set({ isLoading: true, error: null });
    try {
      const codes = await accessControlService.mine();
      set({ permissions: codes, isLoading: false, loadedForUserId: userId, error: null });
    } catch {
      set({ isLoading: false, error: "Unable to load permissions", permissions: null, loadedForUserId: null });
    }
  },

  activeProjectId: null,
  project: null,

  enterProject: async (projectId: string) => {
    if (get().activeProjectId === projectId && get().project?.id === projectId) return;
    set({ activeProjectId: projectId });
    try {
      const codes = await accessControlService.mine(projectId);
      if (get().activeProjectId === projectId) set({ project: { id: projectId, codes } });
    } catch {
      if (get().activeProjectId === projectId) {
        set({ project: { id: projectId, codes: null } });
      }
    }
  },

  leaveProject: () => set({ activeProjectId: null, project: null }),

  revalidate: async () => {
    const { loadedForUserId, activeProjectId } = get();
    const now = Date.now();
    if (!loadedForUserId || now - lastRevalidation < REVALIDATE_MIN_INTERVAL_MS) return;
    lastRevalidation = now;
    try {
      const [codes, projectCodes] = await Promise.all([
        accessControlService.mine(),
        activeProjectId ? accessControlService.mine(activeProjectId) : Promise.resolve(null),
      ]);
      if (get().loadedForUserId !== loadedForUserId) return;
      set({ permissions: codes });
      if (activeProjectId && get().activeProjectId === activeProjectId && projectCodes) {
        set({ project: { id: activeProjectId, codes: projectCodes } });
      }
    } catch {
    }
  },

  clear: () => {
    lastRevalidation = 0;
    set({
      permissions: null, isLoading: false, error: null, loadedForUserId: null,
      activeProjectId: null, project: null,
    });
  },
}));

if (typeof window !== "undefined") {
  const revalidate = () => { void usePermissionStore.getState().revalidate(); };
  window.addEventListener(PERMISSIONS_STALE_EVENT, revalidate);
  window.addEventListener("focus", revalidate);
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible") revalidate();
  });
}
