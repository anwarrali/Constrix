import { useCallback, useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import toast from "react-hot-toast";

import api from "../../../services/api";
import { Button } from "../../../components/ui/Button";
import { Card } from "../../../components/ui/Card";
import { errorMessage } from "../../../utils/errorMessage";
import { useRole } from "../../../hooks/useRole";
import { IngestionStatusBadge } from "./IngestionStatusBadge";
import { IndexStatusBadge } from "./IndexStatusBadge";
import {
  awaitsIndexing,
  isInFlight,
  type IngestedFile,
  type IngestionUploadConstraints,
} from "../../../types/ingestion";

const POLL_INTERVAL_MS = 4000;

const formatSize = (bytes: number): string => {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
};

interface ProjectFilesPanelProps {
  projectId: string;
}

export const ProjectFilesPanel = ({ projectId }: ProjectFilesPanelProps) => {
  const { t } = useTranslation();
  const { permissionsReady, hasCapability } = useRole();
  const canUpload = !permissionsReady || hasCapability("document.upload");

  const [files, setFiles] = useState<IngestedFile[] | null>(null);
  const [constraints, setConstraints] =
    useState<IngestionUploadConstraints | null>(null);
  const [isUploading, setIsUploading] = useState(false);
  const [fetchedAt, setFetchedAt] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);

  const fetchFiles = useCallback(async () => {
    try {
      const page = await api.ingestion.list(projectId, { limit: 100 });
      setFiles(page.items);
      setFetchedAt(Date.now());
    } catch (error) {
      toast.error(errorMessage(error, t("ingestion.loadFailed")));
      setFiles([]);
    }
  }, [projectId, t]);

  useEffect(() => {
    let cancelled = false;
    const load = async () => {
      await fetchFiles();
      try {
        const limits = await api.ingestion.constraints(projectId);
        if (!cancelled) setConstraints(limits);
      } catch {
        if (!cancelled) setConstraints(null);
      }
    };
    void load();
    return () => {
      cancelled = true;
    };
  }, [fetchFiles, projectId]);

  const hasWorkInFlight = (files ?? []).some(
    (file) => isInFlight(file.status) || awaitsIndexing(file, fetchedAt),
  );

  useEffect(() => {
    if (!hasWorkInFlight) return;
    const timer = setInterval(fetchFiles, POLL_INTERVAL_MS);
    return () => clearInterval(timer);
  }, [hasWorkInFlight, fetchFiles]);

  const handleUpload = async (file: File) => {
    if (constraints && file.size > constraints.maxFileBytes) {
      toast.error(
        t("ingestion.tooLarge", { limit: constraints.maxFileMb }),
      );
      return;
    }
    setIsUploading(true);
    try {
      await api.ingestion.upload(projectId, file);
      toast.success(t("ingestion.uploadAccepted"));
      await fetchFiles();
    } catch (error) {
      toast.error(errorMessage(error, t("ingestion.uploadFailed")));
    } finally {
      setIsUploading(false);
      if (inputRef.current) inputRef.current.value = "";
    }
  };

  const handleRetry = async (file: IngestedFile) => {
    try {
      await api.ingestion.retry(projectId, file.id);
      toast.success(t("ingestion.retryQueued"));
      await fetchFiles();
    } catch (error) {
      toast.error(errorMessage(error, t("ingestion.retryFailed")));
    }
  };

  return (
    <Card padding="sm" className="space-y-4">
      <div className="flex items-center justify-between gap-3">
        <div>
          <h3 className="font-semibold">{t("ingestion.title")}</h3>
          <p className="text-xs text-muted-foreground">
            {t("ingestion.subtitle")}
          </p>
        </div>
        {canUpload && (
          <>
            <input
              ref={inputRef}
              type="file"
              className="hidden"
              aria-label={t("ingestion.chooseFile")}
              accept={constraints?.acceptedExtensions.join(",")}
              onChange={(event) => {
                const chosen = event.target.files?.[0];
                if (chosen) handleUpload(chosen);
              }}
            />
            <Button
              variant="primary"
              isLoading={isUploading}
              onClick={() => inputRef.current?.click()}
            >
              {t("ingestion.upload")}
            </Button>
          </>
        )}
      </div>

      {files === null ? (
        <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
      ) : files.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t("ingestion.empty")}</p>
      ) : (
        <ul className="divide-y divide-border">
          {files.map((file) => (
            <li
              key={file.id}
              className="py-2 flex items-center justify-between gap-3"
              data-testid="ingested-file"
            >
              <div className="min-w-0">
                <p className="truncate text-sm font-medium">
                  {file.originalFilename}
                </p>
                <p className="text-xs text-muted-foreground">
                  {file.fileCategory}
                  {" · "}
                  {formatSize(file.fileSizeBytes)}
                  {file.parentFileId && ` · ${t("ingestion.fromPackage")}`}
                  {file.duplicateOfId && ` · ${t("ingestion.duplicate")}`}
                </p>
                {file.error && (
                  <p className="text-xs text-muted-foreground mt-0.5">
                    {file.error.description}
                  </p>
                )}
              </div>
              <div className="flex items-center gap-2 shrink-0">
                <IngestionStatusBadge status={file.status} error={file.error} />
                <IndexStatusBadge status={file.indexStatus} error={file.indexError} />
                {canUpload && file.error?.retryable && (
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => handleRetry(file)}
                  >
                    {t("ingestion.retry")}
                  </Button>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
};
