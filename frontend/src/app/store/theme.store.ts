import { create } from "zustand";
import { LANGUAGE_STORAGE_KEY, directionOf } from "../../i18n";

type Theme = "light" | "dark";
export type ThemePreference = Theme | "system";
type Dir = "ltr" | "rtl";

const PREFERENCE_KEY = "scp_theme_preference";
const LEGACY_KEY = "scp_theme";

const systemTheme = (): Theme =>
  window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";

const resolve = (preference: ThemePreference): Theme =>
  preference === "system" ? systemTheme() : preference;

const applyTheme = (theme: Theme) => {
  document.documentElement.classList.remove("light", "dark");
  document.documentElement.classList.add(theme);
};

const storedPreference = (): ThemePreference => {
  const stored = localStorage.getItem(PREFERENCE_KEY) as ThemePreference | null;
  if (stored === "light" || stored === "dark" || stored === "system") return stored;
  const legacy = localStorage.getItem(LEGACY_KEY) as Theme | null;
  return legacy === "light" || legacy === "dark" ? legacy : "system";
};

interface ThemeState {
  theme: Theme;
  preference: ThemePreference;
  dir: Dir;

  toggleTheme: () => void;
  setTheme: (theme: Theme) => void;
  setPreference: (preference: ThemePreference) => void;
  setDir: (dir: Dir) => void;
}

export const useThemeStore = create<ThemeState>((set, get) => {
  const initialPreference = storedPreference();

  window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => {
    if (get().preference !== "system") return;
    const theme = systemTheme();
    applyTheme(theme);
    set({ theme });
  });

  return {
    theme: resolve(initialPreference),
    preference: initialPreference,
    dir: directionOf(localStorage.getItem(LANGUAGE_STORAGE_KEY) || "en"),

    setPreference: (preference) => {
      localStorage.setItem(PREFERENCE_KEY, preference);
      const theme = resolve(preference);
      applyTheme(theme);
      set({ preference, theme });
    },

    setTheme: (theme) => get().setPreference(theme),

    toggleTheme: () => get().setPreference(get().theme === "light" ? "dark" : "light"),

    setDir: (dir) => {
      localStorage.setItem("scp_dir", dir);
      document.documentElement.dir = dir;
      set({ dir });
    },
  };
});
