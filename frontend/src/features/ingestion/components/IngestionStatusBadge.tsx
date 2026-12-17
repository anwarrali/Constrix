import { Badge } from "../../../components/ui/Badge";
import { useTranslation } from "react-i18next";
import type { IngestionError, IngestionStatus } from "../../../types/ingestion";

const VARIANTS: Record<
  IngestionStatus,
  "success" | "warning" | "danger" | "info" | "neutral"
> = {
  UPLOADED: "neutral",
  VALIDATING: "info",
  CLASSIFIED: "info",
  QUEUED: "info",
  PROCESSING: "info",
  READY: "success",
  PARTIAL: "warning",
  FAILED: "danger",
};

const LABEL_KEYS: Record<IngestionStatus, string> = {
  UPLOADED: "ingestion.status.uploading",
  VALIDATING: "ingestion.status.validating",
  CLASSIFIED: "ingestion.status.classified",
  QUEUED: "ingestion.status.queued",
  PROCESSING: "ingestion.status.processing",
  READY: "ingestion.status.ready",
  PARTIAL: "ingestion.status.partial",
  FAILED: "ingestion.status.failed",
};

interface IngestionStatusBadgeProps {
  status: IngestionStatus;
  error?: IngestionError | null;
}

export const IngestionStatusBadge = ({
  status,
  error,
}: IngestionStatusBadgeProps) => {
  const { t } = useTranslation();
  const label = t(LABEL_KEYS[status] ?? "ingestion.status.unknown");
  return (
    <span
      data-testid="ingestion-status"
      data-status={status}
      title={error ? `${error.title} — ${error.suggestedAction}` : undefined}
    >
      <Badge variant={VARIANTS[status] ?? "neutral"}>{label}</Badge>
    </span>
  );
};
