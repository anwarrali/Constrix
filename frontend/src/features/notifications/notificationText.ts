import { useTranslation } from "react-i18next";

type Params = Record<string, unknown> & {
  insightKey?: string | null;
  agent?: string | null;
  severity?: string;
  confidence?: number;
  evidenceCount?: number;
  ar?: { title?: string; description?: string } | null;
};

const STEP_UP_PURPOSES = [
  "security.change_password", "admin.change_user_role", "admin.deactivate_user",
  "admin.delete_user", "admin.reset_user_password", "admin.change_permissions",
];

export type LocalizableNotification = {
  title: string;
  message: string;
  messageKey?: string | null;
  messageParamsJson?: Record<string, unknown> | null;
};

export const useNotificationText = () => {
  const { t, i18n } = useTranslation();
  const arabic = (i18n.resolvedLanguage || i18n.language || "en").startsWith("ar");

  return (notification: LocalizableNotification): { title: string; body: string } => {
    const params = (notification.messageParamsJson || {}) as Params;
    if (!notification.messageKey) return { title: notification.title, body: notification.message };

    if (notification.messageKey === "AI_FINDING") {
      if (!arabic) return { title: notification.title, body: notification.message };
      const key = params.insightKey;
      const fromTemplate = (part: string, fallback: string) =>
        key ? t(`aiInsight.${key}.${part}`, { ...params, defaultValue: fallback }) : fallback;
      const title = params.ar?.title || fromTemplate("title", notification.title);
      const summary = params.ar?.description || fromTemplate("description", "");
      const action = key ? fromTemplate("recommendedAction", "") : "";
      const body = t("notification.AI_FINDING.body", {
        summary,
        severity: t(`ai.severity.${params.severity}`, { defaultValue: String(params.severity || "") }),
        confidence: params.confidence ?? 0,
        evidence: params.evidenceCount ?? 0,
        agent: params.agent ? t(`agents.name.${params.agent}`, { defaultValue: params.agent }) : "",
        action: action ? t("notification.AI_FINDING.action", { action }) : "",
        defaultValue: notification.message,
      });
      return { title, body };
    }

    const shown: Record<string, unknown> = { ...params };
    if (notification.messageKey.startsWith("reminder.")) {
      const target = String(params.target || "");
      const targetName = (raw: string) =>
        t(`notification.reminderTarget.${raw.toLowerCase().replace(/ /g, "_")}`, { defaultValue: raw });
      if (target) shown.target = targetName(target);
      const label = String(params.label || "");
      const siteReport = /^Site report (.+)$/.exec(label);
      const shared = /^(.+) shared with you$/.exec(label);
      if (siteReport) shown.label = t("notification.reminderLabel.siteReport", { date: siteReport[1] });
      else if (shared) shown.label = t("notification.reminderLabel.shared", { item: targetName(shared[1]) });
    }
    if (notification.messageKey === "stepUp.codeRequested") {
      const english = i18n.getFixedT("en");
      const code = String(params.purpose || "") || STEP_UP_PURPOSES.find(
        (purpose) => english(`stepUp.purpose.${purpose}`) === params.action,
      );
      if (code) shown.action = t(`stepUp.purpose.${code}`, { defaultValue: String(params.action || "") });
    }
    return {
      title: t(`notification.${notification.messageKey}.title`, { ...shown, defaultValue: notification.title }),
      body: t(`notification.${notification.messageKey}.body`, { ...shown, defaultValue: notification.message }),
    };
  };
};
