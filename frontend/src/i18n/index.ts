import i18n from "i18next";
import LanguageDetector from "i18next-browser-languagedetector";
import { initReactI18next } from "react-i18next";

import en from "./locales/en/translation.json";
import ar from "./locales/ar/translation.json";

export const SUPPORTED_LANGUAGES = [
  { code: "en", label: "English", nativeLabel: "English", dir: "ltr" as const },
  { code: "ar", label: "Arabic", nativeLabel: "العربية", dir: "rtl" as const },
];

export const LANGUAGE_STORAGE_KEY = "scp_language";

export const directionOf = (language: string): "ltr" | "rtl" => {
  const base = String(language || "").toLowerCase().split(/[-_]/)[0];
  return SUPPORTED_LANGUAGES.find((item) => item.code === base)?.dir ?? "ltr";
};

export const applyDocumentLanguage = (language: string) => {
  if (typeof document === "undefined") return;
  const root = document.documentElement;
  root.lang = language;
  root.dir = directionOf(language);
};

void i18n
  .use(LanguageDetector)
  .use(initReactI18next)
  .init({
    resources: {
      en: { translation: en },
      ar: { translation: ar },
    },
    supportedLngs: SUPPORTED_LANGUAGES.map((item) => item.code),
    fallbackLng: "en",
    load: "languageOnly",
    nonExplicitSupportedLngs: true,
    detection: {
      order: ["localStorage", "navigator", "htmlTag"],
      lookupLocalStorage: LANGUAGE_STORAGE_KEY,
      caches: ["localStorage"],
    },
    interpolation: {
      escapeValue: false,
    },
    returnEmptyString: false,
  });

applyDocumentLanguage(i18n.resolvedLanguage || i18n.language || "en");
i18n.on("languageChanged", applyDocumentLanguage);

export default i18n;
