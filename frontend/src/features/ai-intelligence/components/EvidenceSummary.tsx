import { Badge } from "../../../components/ui/Badge";
import { labelize } from "../../ifc/components/IFCShared";
import { useTranslation } from "react-i18next";

const displayScalar = (value: unknown, t: (key: string) => string): string => {
  if (typeof value === "boolean") return t(value ? "common.yes" : "common.no");
  if (value == null || value === "") return t("ai.notProvided");
  return String(value);
};

/** Renders flexible engine evidence as readable fields, not raw JSON. */
export const EvidenceSummary = ({ evidence }: { evidence: Record<string, unknown> }) => {
  const { t } = useTranslation();
  const entries = Object.entries(evidence || {}).filter(([, value]) => value != null && value !== "");
  if (!entries.length) {
    return <p className="text-xs text-muted-foreground">{t("ai.noSupportingEvidence")}</p>;
  }

  return (
    <dl className="grid gap-2 sm:grid-cols-2">
      {entries.map(([key, value]) => (
        <div key={key} className="rounded bg-muted/40 p-2">
          <dt className="text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">
            {labelize(key)}
          </dt>
          <dd className="mt-1 break-words text-xs">
            {Array.isArray(value) ? (
              <span className="flex flex-wrap gap-1">
                {value.length
                  ? value.slice(0, 12).map((item, index) => <Badge key={`${key}-${index}`} size="sm">{displayScalar(item, t)}</Badge>)
                  : t("ai.noneRecorded")}
              </span>
            ) : typeof value === "object" ? (
              <span className="space-y-1">
                {Object.entries(value as Record<string, unknown>).slice(0, 12).map(([childKey, childValue]) => (
                  <span key={childKey} className="block">
                    <span className="text-muted-foreground">{labelize(childKey)}:</span>{" "}
                    {Array.isArray(childValue) ? childValue.map(value => displayScalar(value, t)).join(", ") : displayScalar(childValue, t)}
                  </span>
                ))}
              </span>
            ) : displayScalar(value, t)}
          </dd>
        </div>
      ))}
    </dl>
  );
};
