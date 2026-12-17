import i18n from "../i18n";
import { localizeServerText } from "../i18n/serverText";

type FailedRequest = {
  response?: {
    status?: number;
    data?: { detail?: unknown };
    headers?: Record<string, unknown>;
  };
};

const fieldLabel = (loc: unknown): string | undefined => {
  if (!Array.isArray(loc)) return undefined;
  const field = [...loc].reverse().find((part) => typeof part === "string" && !["body", "query", "path"].includes(part));
  if (typeof field !== "string") return undefined;
  const words = field.replace(/([a-z])([A-Z])/g, "$1 $2").replace(/_/g, " ").trim().toLowerCase();
  return words ? words.charAt(0).toUpperCase() + words.slice(1) : undefined;
};

const supportIdOf = (error: FailedRequest): string | undefined => {
  const detail = error.response?.data?.detail as Record<string, unknown> | undefined;
  const fromBody = detail && typeof detail === "object" && !Array.isArray(detail)
    ? (detail.supportId ?? detail.supportLogId)
    : undefined;
  if (typeof fromBody === "string" && fromBody) return fromBody;
  const status = error.response?.status ?? 0;
  const header = error.response?.headers?.["x-request-id"];
  return status >= 500 && typeof header === "string" && header ? header : undefined;
};

export const errorMessage = (error: unknown, fallback?: string): string => {
  const fallbackText = fallback ?? i18n.t("errors.generic");
  const failed = (error ?? {}) as FailedRequest;
  const detail = failed.response?.data?.detail;
  const status = failed.response?.status;

  const fromValue = (value: unknown): string | undefined => {
    if (typeof value === "string") return value.trim() || undefined;
    if (Array.isArray(value)) {
      const parts = value
        .map((item) => {
          if (typeof item === "string") return item;
          const entry = item as { msg?: string; loc?: unknown };
          if (!entry?.msg) return undefined;
          const text = entry.msg.replace(/^Value error,\s*/i, "");
          const field = fieldLabel(entry.loc);
          return field ? `${field}: ${text}` : text;
        })
        .filter((item): item is string => Boolean(item));
      return parts.length ? parts.join(". ") : undefined;
    }
    if (value && typeof value === "object") {
      const record = value as Record<string, unknown>;
      for (const key of ["message", "description", "title", "detail", "error"]) {
        const nested = fromValue(record[key]);
        if (nested) return nested;
      }
    }
    return undefined;
  };

  let message =
    fromValue(detail)
    ?? fromValue(failed.response?.data)
    ?? (error instanceof Error && error.message ? error.message : undefined)
    ?? fallbackText;
  message = localizeServerText(message, i18n.language || "en");

  if (status === 403) {
    const prefix = i18n.t("errors.notPermittedPrefix");
    if (!message.startsWith(prefix)) message = `${prefix} ${message}`;
  }
  const supportId = supportIdOf(failed);
  if (supportId) message = `${message} (${i18n.t("errors.supportId", { id: supportId })})`;
  return message;
};

export default errorMessage;
