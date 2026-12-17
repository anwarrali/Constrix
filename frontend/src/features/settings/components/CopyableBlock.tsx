import { useState, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { Check, Copy } from "lucide-react";

const RESET_AFTER_MS = 2500;

interface CopyableBlockProps {
  value: string;
  label?: ReactNode;
  multiline?: boolean;
  onError?: () => void;
  className?: string;
}

export const CopyableBlock = ({
  value,
  label,
  multiline = false,
  onError,
  className = "",
}: CopyableBlockProps) => {
  const { t } = useTranslation();
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(value);
      setCopied(true);
      window.setTimeout(() => setCopied(false), RESET_AFTER_MS);
    } catch {
      onError?.();
    }
  };

  return (
    <div className={className}>
      {label && (
        <div className="mb-1.5 text-xs font-medium text-muted-foreground">
          {label}
        </div>
      )}
      <div className="relative" dir="ltr">
        <pre
          className={`rounded-md border bg-muted/50 p-3 pe-12 text-xs font-mono text-foreground ${
            multiline ? "overflow-x-auto" : "overflow-x-auto whitespace-nowrap"
          }`}
        >
          {value}
        </pre>
        <button
          type="button"
          onClick={handleCopy}
          aria-label={copied ? t("mcpClients.copied") : t("mcpClients.copy")}
          title={copied ? t("mcpClients.copied") : t("mcpClients.copy")}
          className="absolute end-2 top-2 rounded-md border bg-background p-1.5 text-muted-foreground transition hover:text-foreground"
        >
          {copied ? (
            <Check size={14} className="text-state-verified" />
          ) : (
            <Copy size={14} />
          )}
        </button>
      </div>
    </div>
  );
};
