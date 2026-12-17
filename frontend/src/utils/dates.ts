import i18n from "../i18n";

const locale = () => i18n.resolvedLanguage || i18n.language || "en";

const parse = (value: string | number | Date | null | undefined): Date | null => {
  if (value === null || value === undefined || value === "") return null;
  const date = value instanceof Date ? value : new Date(value);
  return Number.isNaN(date.getTime()) ? null : date;
};

export const formatDate = (value: string | number | Date | null | undefined, fallback = "—") => {
  const date = parse(value);
  return date ? date.toLocaleDateString(locale(), { day: "numeric", month: "short", year: "numeric" }) : fallback;
};

export const formatDateTime = (value: string | number | Date | null | undefined, fallback = "—") => {
  const date = parse(value);
  return date
    ? date.toLocaleString(locale(), { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" })
    : fallback;
};

export const formatTime = (value: string | number | Date | null | undefined, fallback = "—") => {
  const date = parse(value);
  return date ? date.toLocaleTimeString(locale(), { hour: "2-digit", minute: "2-digit" }) : fallback;
};

export const formatDayMonth = (value: string | number | Date | null | undefined, fallback = "—") => {
  const date = parse(value);
  return date ? date.toLocaleDateString(locale(), { day: "numeric", month: "short" }) : fallback;
};

export default formatDate;
