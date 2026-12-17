import { create } from "zustand";

const RAIL_KEY = "Constrix.rail.collapsed";
const GROUPS_KEY = "Constrix.nav.folded";

const read = <T>(key: string, fallback: T): T => {
  try {
    const raw = localStorage.getItem(key);
    return raw === null ? fallback : (JSON.parse(raw) as T);
  } catch {
    return fallback;
  }
};

const write = (key: string, value: unknown) => {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch {
  }
};

interface LayoutState {
  railCollapsed: boolean;
  foldedGroups: string[];
  toggleRail: () => void;
  toggleGroup: (id: string) => void;
}

export const useLayoutStore = create<LayoutState>((set, get) => ({
  railCollapsed: read<boolean>(RAIL_KEY, false),
  foldedGroups: read<string[]>(GROUPS_KEY, []),
  toggleRail: () => {
    const railCollapsed = !get().railCollapsed;
    write(RAIL_KEY, railCollapsed);
    set({ railCollapsed });
  },
  toggleGroup: (id) => {
    const folded = get().foldedGroups;
    const foldedGroups = folded.includes(id)
      ? folded.filter((g) => g !== id)
      : [...folded, id];
    write(GROUPS_KEY, foldedGroups);
    set({ foldedGroups });
  },
}));
