import { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router-dom";
import toast from "react-hot-toast";

import { Badge } from "../../../components/ui/Badge";
import { Button } from "../../../components/ui/Button";
import { Card } from "../../../components/ui/Card";
import api from "../../../services/api";
import type { VoiceCommand } from "../../../types/voice";
import { errorMessage } from "../../../utils/errorMessage";
import { formatDate } from "../../../utils/date";

const CATEGORIES = [
  "GENERAL_OBSERVATION", "PROGRESS_UPDATE", "SITE_ISSUE",
  "MATERIAL_DELIVERY", "SAFETY_OBSERVATION", "OTHER_FIELD_NOTE",
] as const;

interface Props { projectId: string; refreshKey?: number }

export const VoiceUpdatesHistory = ({ projectId, refreshKey = 0 }: Props) => {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const [items, setItems] = useState<VoiceCommand[]>([]);
  const [loading, setLoading] = useState(true);
  const [failure, setFailure] = useState("");
  const [editing, setEditing] = useState<VoiceCommand | null>(null);
  const [transcript, setTranscript] = useState("");
  const [category, setCategory] = useState<(typeof CATEGORIES)[number]>("GENERAL_OBSERVATION");
  const [saving, setSaving] = useState(false);
  const [creatingReport, setCreatingReport] = useState("");
  const [outputLanguage, setOutputLanguage] = useState<"ar" | "en">("en");

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const page = await api.voice.history(projectId);
      setItems(page.items); setFailure("");
    } catch (caught: unknown) {
      setFailure(errorMessage(caught, t("voiceUpdates.loadFailed")));
    } finally { setLoading(false); }
  }, [projectId, t]);

  useEffect(() => { void load(); }, [load, refreshKey]);

  const openReview = (item: VoiceCommand) => {
    setEditing(item);
    setTranscript(item.normalizedTranscript || item.rawTranscript || "");
    setCategory((item.updateCategory as (typeof CATEGORIES)[number]) || "GENERAL_OBSERVATION");
  };

  const save = async () => {
    if (!editing || transcript.trim().length < 2) return;
    setSaving(true);
    try {
      const updated = await api.voice.saveUpdate(editing.id, { transcript: transcript.trim(), category, rowVersion: editing.rowVersion });
      setItems((current) => current.map((item) => item.id === updated.id ? updated : item));
      setEditing(updated);
      updated.status === "FAILED"
        ? toast.error(updated.errorDetail || t("voiceUpdates.retryFailed"))
        : toast.success(t("voiceUpdates.saved"));
    } catch (caught: unknown) {
      toast.error(errorMessage(caught, t("voiceUpdates.saveFailed")));
    } finally { setSaving(false); }
  };

  const createReport = async (item: VoiceCommand) => {
    setCreatingReport(item.id);
    try {
      const report = await api.voice.createSiteReportDraft(item.id, crypto.randomUUID(), outputLanguage);
      navigate(`/projects/${projectId}/site-reports?reportId=${report.id}&edit=1`);
    } catch (caught: unknown) {
      toast.error(errorMessage(caught, t("voiceUpdates.reportFailed")));
    } finally { setCreatingReport(""); }
  };

  return (
    <Card>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div><h3 className="text-base font-semibold">{t("voiceUpdates.title")}</h3><p className="text-sm text-muted-foreground">{t("voiceUpdates.description")}</p></div>
        <Button size="sm" variant="outline" onClick={() => void load()} disabled={loading}>{t("voiceUpdates.refresh")}</Button>
      </div>
      {failure ? <div className="mt-3 rounded-lg border border-destructive/30 p-3 text-sm"><p>{failure}</p><Button className="mt-2" size="sm" onClick={() => void load()}>{t("voiceUpdates.retry")}</Button></div> : null}
      {loading ? <p className="mt-3 text-sm text-muted-foreground" aria-live="polite">{t("voiceUpdates.loading")}</p> : null}
      {!loading && !failure && items.length === 0 ? <p className="mt-3 text-sm text-muted-foreground">{t("voiceUpdates.empty")}</p> : null}
      <div className="mt-3 grid gap-3">
        {items.map((item) => <article key={item.id} className="rounded-lg border p-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="text-sm"><span className="font-medium">{item.user?.fullName || t("voiceUpdates.currentUser")}</span><span className="ms-2 text-muted-foreground">{formatDate(item.createdAt)}</span></div>
            <div className="flex items-center gap-2">
              {item.updateCategory ? <Badge size="sm" variant="neutral">{t(`voiceUpdates.categories.${item.updateCategory}`)}</Badge> : null}
              <Badge size="sm" variant={item.status === "FAILED" ? "danger" : item.isSavedUpdate ? "success" : "warning"}>{item.isSavedUpdate ? t("voiceUpdates.status.saved") : t(`voiceUpdates.status.${item.status}`, { defaultValue: item.status })}</Badge>
            </div>
          </div>
          <p className="mt-2 line-clamp-3 whitespace-pre-wrap text-sm" dir="auto">{item.normalizedTranscript || item.rawTranscript || t("voiceUpdates.noTranscript")}</p>
          {item.errorDetail ? <p className="mt-2 text-sm text-destructive">{item.errorDetail}</p> : null}
          <div className="mt-3 flex flex-wrap gap-2">
            <Button size="sm" variant="outline" onClick={() => openReview(item)}>{item.status === "FAILED" ? t("voiceUpdates.retryReview") : t("voiceUpdates.review")}</Button>
            {item.isSavedUpdate && item.providerMetadata?.offeredActions?.includes("CREATE_SITE_REPORT_DRAFT") ? <><label className="text-sm">{t("siteReports.template_language")}<select className="ms-2 rounded-md border bg-background p-1" value={outputLanguage} onChange={event => setOutputLanguage(event.target.value as "ar" | "en")}><option value="ar">{t("siteReports.language_arabic")}</option><option value="en">{t("siteReports.language_english")}</option></select></label><Button size="sm" disabled={Boolean(creatingReport)} isLoading={creatingReport === item.id} onClick={() => void createReport(item)}>{t("voiceUpdates.createReport")}</Button></> : null}
          </div>
        </article>)}
      </div>
      {editing ? <section className="mt-4 rounded-lg border border-primary/30 bg-primary/5 p-3" aria-label={t("voiceUpdates.reviewTitle")}>
        <div className="flex items-center justify-between gap-2"><h4 className="font-medium">{t("voiceUpdates.reviewTitle")}</h4><Button size="sm" variant="ghost" onClick={() => setEditing(null)}>{t("voiceUpdates.close")}</Button></div>
        <label className="mt-3 block text-sm font-medium">{t("voiceUpdates.transcript")}<textarea className="mt-1 min-h-32 w-full rounded-md border bg-background p-2" dir="auto" value={transcript} onChange={(event) => setTranscript(event.target.value)} /></label>
        <label className="mt-3 block text-sm font-medium">{t("voiceUpdates.category")}<select className="mt-1 w-full rounded-md border bg-background p-2" value={category} onChange={(event) => setCategory(event.target.value as (typeof CATEGORIES)[number])}>{CATEGORIES.map((value) => <option key={value} value={value}>{t(`voiceUpdates.categories.${value}`)}</option>)}</select></label>
        {editing.rawTranscript && editing.rawTranscript !== transcript ? <details className="mt-3 text-sm"><summary className="cursor-pointer">{t("voiceUpdates.originalTranscript")}</summary><p className="mt-2 whitespace-pre-wrap text-muted-foreground" dir="auto">{editing.rawTranscript}</p></details> : null}
        <div className="mt-3 flex justify-end gap-2"><Button variant="outline" onClick={() => setEditing(null)}>{t("voiceUpdates.cancel")}</Button><Button isLoading={saving} disabled={transcript.trim().length < 2} onClick={() => void save()}>{editing.status === "FAILED" ? t("voiceUpdates.retryProcessing") : t("voiceUpdates.save")}</Button></div>
      </section> : null}
    </Card>
  );
};
