import { Badge } from "../../../components/ui/Badge";
import { useTranslation } from "react-i18next";
import type { IndexStatus } from "../../../types/ingestion";

const VARIANTS: Record<Exclude<IndexStatus, "NOT_INDEXED">, "success" | "danger" | "info"> = {
  INDEXING: "info",
  READY: "success",
  FAILED: "danger",
};

const LABEL_KEYS: Record<Exclude<IndexStatus, "NOT_INDEXED">, string> = {
  INDEXING: "ingestion.index.indexing",
  READY: "ingestion.index.ready",
  FAILED: "ingestion.index.failed",
};

interface IndexStatusBadgeProps {
  status?: IndexStatus;
  error?: string | null;
}

export const IndexStatusBadge = ({ status, error }: IndexStatusBadgeProps) => {
  const { t } = useTranslation();
  if (!status || status === "NOT_INDEXED" || !(status in LABEL_KEYS)) return null;
  return (
    <span
      data-testid="index-status"
      data-status={status}
      title={status === "FAILED" && error ? error : undefined}
    >
      <Badge variant={VARIANTS[status]}>{t(LABEL_KEYS[status])}</Badge>
    </span>
  );
};
