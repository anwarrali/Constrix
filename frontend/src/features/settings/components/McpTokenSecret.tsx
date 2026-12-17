import { useTranslation } from "react-i18next";
import toast from "react-hot-toast";
import { AlertTriangle } from "lucide-react";

import { CopyableBlock } from "./CopyableBlock";
import { mcpClientConfig } from "../services/mcpTokens.service";
import type { McpTokenCreated } from "../../../types/mcp";

interface McpTokenSecretProps {
  created: McpTokenCreated;
  projectName?: string;
}

export const McpTokenSecret = ({ created, projectName }: McpTokenSecretProps) => {
  const { t } = useTranslation();
  const onCopyError = () => toast.error(t("mcpClients.copyFailed"));

  return (
    <div className="space-y-4">
      <div className="flex items-start gap-3 rounded-md border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900 dark:border-amber-700/60 dark:bg-amber-950/40 dark:text-amber-200">
        <AlertTriangle size={18} className="mt-0.5 shrink-0" />
        <p>{t("mcpClients.secretWarning")}</p>
      </div>

      <CopyableBlock
        label={t("mcpClients.secretLabel")}
        value={created.token}
        onError={onCopyError}
      />

      <CopyableBlock
        label={t("mcpClients.configLabel", {
          project: projectName || created.record.projectId,
        })}
        value={mcpClientConfig(created.record.projectId, created.token)}
        multiline
        onError={onCopyError}
      />

      <p className="text-xs text-muted-foreground">
        {t("mcpClients.configHint")}
      </p>
    </div>
  );
};
