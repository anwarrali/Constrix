import i18next from "i18next";
import { useTranslation } from "react-i18next";

const humanize = (value: string) =>
  value.replaceAll("_", " ").toLowerCase().replace(/\b\w/g, (c) => c.toUpperCase());

type RoleName = { nameEn: string; nameAr?: string | null } | null | undefined;

export const localName = (
  item: { nameEn?: string | null; nameAr?: string | null } | null | undefined,
  language: string = i18next.language || "en",
): string => (item ? (language.startsWith("ar") ? item.nameAr || item.nameEn || "" : item.nameEn || "") : "");

export const orgRoleName = (role: RoleName, language: string = i18next.language || "en"): string =>
  role ? (language.startsWith("ar") ? role.nameAr || role.nameEn : role.nameEn) : "";

export const useVocabulary = () => {
  const { t, i18n } = useTranslation();
  const arabic = (i18n.resolvedLanguage || i18n.language || "en").startsWith("ar");

  const lookup = (namespace: string, value: unknown, lowercase = true): string => {
    if (value === null || value === undefined || value === "") return "";
    const raw = String(value);
    const key = lowercase ? raw.toLowerCase() : raw;
    return t(`${namespace}.${key}`, { defaultValue: humanize(raw) });
  };

  return {
    orgRole: (role: RoleName) => orgRoleName(role, arabic ? "ar" : "en"),
    taskStatus: (value: unknown) => lookup("task.status", value),
    priority: (value: unknown) => lookup("task.priority", value),
    projectStatus: (value: unknown) => lookup("project.status", value),
    projectHealth: (value: unknown) => lookup("project.health", value),
    issueStatus: (value: unknown) => lookup("issue.status", value),
    issueCategory: (value: unknown) => lookup("issue.category", value),
    severity: (value: unknown) => lookup("issue.severityLevel", value),
    discipline: (value: unknown) => lookup("discipline", value),
    reviewStatus: (value: unknown) => lookup("review.status", value),
    designChangeStatus: (value: unknown) => lookup("designChange.status", value),
    siteVisitType: (value: unknown) => lookup("siteVisit.type", value, false),
    milestoneStatus: (value: unknown) => lookup("milestone.status", value),
    userStatus: (value: unknown) => lookup("userStatus", value),
    name: (item: { nameEn?: string | null; nameAr?: string | null } | null | undefined) => localName(item, arabic ? "ar" : "en"),
    term: (value: unknown) => (value ? humanize(String(value)) : ""),
  };
};

export default useVocabulary;
