import { Badge } from "../../../components/ui/Badge";
import { labelize } from "../../ifc/components/IFCShared";
import { useTranslation } from "react-i18next";
import { useVocabulary } from "../../../utils/vocabulary";

const HIDDEN = new Set(["agentTitle"]);

type Claim = { sourceType?: string; sourceId?: string; label?: string; detail?: Record<string, unknown> };

export const EvidenceSummary = ({ evidence }: { evidence: Record<string, unknown> }) => {
  const { t } = useTranslation();
  const vocabulary = useVocabulary();

  const fieldLabel = (key: string) => t(`ai.evidenceField.${key}`, { defaultValue: labelize(key) });

  const scalar = (key: string, value: unknown): string => {
    if (typeof value === "boolean") return t(value ? "common.yes" : "common.no");
    if (value == null || value === "") return t("ai.notProvided");
    const text = String(value);
    if (key === "certainty") return t(`ai.certainty.${text}`, { defaultValue: labelize(text) });
    if (key === "agent") return t(`agents.name.${text}`, { defaultValue: labelize(text) });
    if (key === "discipline" || key === "sourceDiscipline") return vocabulary.discipline(text);
    if (key === "sourceType") return t(`ai.sourceType.${text}`, { defaultValue: labelize(text) });
    if (key === "grouping") return t(`ai.evidenceField.${text}`, { defaultValue: labelize(text) });
    return text;
  };

  const claimLine = (claim: Claim, index: number) => {
    const quote = claim.detail && typeof claim.detail.quote === "string" ? claim.detail.quote : null;
    return (
      <li key={`${claim.sourceId || index}`} className="space-y-0.5">
        <span className="font-medium">{claim.label || t("ai.notProvided")}</span>
        {claim.sourceType && <span className="text-muted-foreground"> · {scalar("sourceType", claim.sourceType)}</span>}
        {quote && <span className="block text-muted-foreground" dir="auto">“{quote}”</span>}
      </li>
    );
  };

  const objectLine = (item: Record<string, unknown>, index: number) => (
    <li key={index} className="text-muted-foreground">
      {Object.entries(item).filter(([, v]) => v != null && v !== "").slice(0, 6)
        .map(([k, v]) => `${fieldLabel(k)}: ${typeof v === "object" ? JSON.stringify(v) : scalar(k, v)}`).join(" · ")}
    </li>
  );

  const entries = Object.entries(evidence || {}).filter(([key, value]) => !HIDDEN.has(key) && value != null && value !== "");
  if (!entries.length) {
    return <p className="text-xs text-muted-foreground">{t("ai.noSupportingEvidence")}</p>;
  }

  return (
    <dl className="grid gap-2 sm:grid-cols-2">
      {entries.map(([key, value]) => {
        const wide = key === "claims" || (Array.isArray(value) && value.some((item) => typeof item === "object"));
        return (
          <div key={key} className={`rounded bg-muted/40 p-2 ${wide ? "sm:col-span-2" : ""}`}>
            <dt className="text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">{fieldLabel(key)}</dt>
            <dd className="mt-1 break-words text-xs">
              {Array.isArray(value) ? (
                !value.length ? t("ai.noneRecorded")
                  : value.some((item) => item && typeof item === "object") ? (
                    <ul className="space-y-1">
                      {value.slice(0, 12).map((item, index) => key === "claims"
                        ? claimLine(item as Claim, index)
                        : objectLine(item as Record<string, unknown>, index))}
                    </ul>
                  ) : (
                    <span className="flex flex-wrap gap-1">
                      {value.slice(0, 12).map((item, index) => <Badge key={`${key}-${index}`} size="sm">{scalar(key, item)}</Badge>)}
                    </span>
                  )
              ) : typeof value === "object" ? (
                <span className="space-y-1">
                  {Object.entries(value as Record<string, unknown>).slice(0, 12).map(([childKey, childValue]) => (
                    <span key={childKey} className="block">
                      <span className="text-muted-foreground">{fieldLabel(childKey)}:</span>{" "}
                      {Array.isArray(childValue)
                        ? childValue.map((item) => (typeof item === "object" ? JSON.stringify(item) : scalar(childKey, item))).join(", ")
                        : typeof childValue === "object" && childValue !== null ? JSON.stringify(childValue) : scalar(childKey, childValue)}
                    </span>
                  ))}
                </span>
              ) : scalar(key, value)}
            </dd>
          </div>
        );
      })}
    </dl>
  );
};
