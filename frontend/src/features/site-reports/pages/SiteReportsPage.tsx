import { useDisciplineOptions } from "../../../hooks/useDisciplineOptions";
import { PageHeader } from "../../../components/ui/PageHeader";
import { Plus, HardHat } from "lucide-react";
import { useState, useEffect, useCallback, useRef } from "react";
import { useVocabulary } from "../../../utils/vocabulary";
import { useTranslation } from "react-i18next";
import { errorMessage } from "../../../utils/errorMessage";
import { useParams, useSearchParams } from "react-router-dom";
import { Card } from "../../../components/ui/Card";
import { Badge } from "../../../components/ui/Badge";
import { Loader } from "../../../components/ui/Loader";
import { siteReportsService } from "../services/siteReports.service";
import { formatDate } from "../../../utils/date";
import { Button } from "../../../components/ui/Button";
import { Modal, ModalActions } from "../../../components/ui/Modal";
import { Input } from "../../../components/ui/Input";
import { Select } from "../../../components/ui/Select";
import api from "../../../services/api";
import axios from "../../../services/axios";
import { useRole } from "../../../hooks/useRole";
import { AttachmentPanel } from "../../../components/shared/AttachmentPanel";
import { CommunicationActions } from "../../../components/shared/CommunicationActions";
import { useProjectWorkspace } from "../../projects/context/ProjectWorkspaceContext";
import toast from "react-hot-toast";
import type { Task } from "../../../types/task";
import { useAuth } from "../../../hooks/useAuth";
import { canConfigureCompanySiteReportTemplate, type SiteReportTemplate, type SiteReportTemplateField } from "../types";
import { ReportDocumentEditor, type ReportDocument } from "../components/ReportDocumentEditor";

interface SiteReport {
  id: string;
  projectId: string;
  reportDate: string;
  summaryText?: string;
  progressPercentageReported?: number;
  weatherConditions?: string;
  workersCount?: number;
  reviewStatus?: string;
  submittedById: string;
  taskId?: string;
  equipment?: string;
  workCompleted?: string;
  workInProgress?: string;
  delays?: string;
  issuesSummary?: string;
  notes?: string;
  attachmentCount: number;
  rejectionReason?: string;
  reviewedBy?: { id: string; fullName: string };
  reviewedAt?: string;
  voiceAnalysisId?: string;
  templateVersion?: number;
  templateSnapshot?: SiteReportTemplate;
  structuredData?: Record<string, unknown>;
  sourceTrace?: Record<string, { source?: string; confidence?: string }>;
  missingRequiredFields?: string[];
  reportVersion?: number;
  acknowledgedBy?: { id: string; fullName: string };
  acknowledgedAt?: string;
}

export const SiteReportsPage = () => {
  const { t } = useTranslation();
  const vocabulary = useVocabulary();
  const { options: disciplineOptions } = useDisciplineOptions();
  const { id } = useParams<{ id: string }>();
  const workspace = useProjectWorkspace();
  const activeProjectId = workspace.projectId || id;
  const [reports, setReports] = useState<SiteReport[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const isFirstRender = useRef(true);
  const { hasCapability } = useRole();
  /* The server narrows filing to members carrying site responsibility,
     unless somebody sees all of a project's work (`task.view_all`). */
  const seesAllWork = hasCapability("task.view_all");
  const canVerify = hasCapability("site_report.verify");
  const { user } = useAuth();
  const [searchParams, setSearchParams] = useSearchParams();
  const focusedReportId = searchParams.get("reportId");
  const [formOpen, setFormOpen] = useState(false);
  const [prefilledVisit, setPrefilledVisit] = useState<{ id: string; visitType: string; reportDate: string } | null>(null);
  const [projects, setProjects] = useState<{id:string;name:string}[]>([]);
  const [projectId, setProjectId] = useState("");
  const [reportDate, setReportDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [summary, setSummary] = useState("");
  const [weather, setWeather] = useState("");
  const [workers, setWorkers] = useState("");
  const [photos, setPhotos] = useState<File[]>([]);
  const [tasks, setTasks] = useState<Task[]>([]);
  const [taskId, setTaskId] = useState("");
  const [equipment, setEquipment] = useState("");
  const [workCompleted, setWorkCompleted] = useState("");
  const [workInProgress, setWorkInProgress] = useState("");
  const [delays, setDelays] = useState("");
  const [issuesSummary, setIssuesSummary] = useState("");
  const [notes, setNotes] = useState("");
  const [isSaving, setIsSaving] = useState(false);
  const savingReportRef = useRef(false);
  const [editingId, setEditingId] = useState("");
  const [siteProjectIds, setSiteProjectIds] = useState<string[]>([]);
  const [filterProject, setFilterProject] = useState("");
  const [filterStatus, setFilterStatus] = useState("");
  const [filterDiscipline, setFilterDiscipline] = useState("");
  const [rejectingReport, setRejectingReport] = useState<SiteReport | null>(null);
  const [rejectionReason, setRejectionReason] = useState("");
  const [verifyingId, setVerifyingId] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [onlyAttachments, setOnlyAttachments] = useState(false);
  const [template, setTemplate] = useState<SiteReportTemplate | null>(null);
  const [customFields, setCustomFields] = useState<Record<string, string | number>>( {} );
  const [reportDocument, setReportDocument] = useState<ReportDocument | null>(null);
  const [templateOpen, setTemplateOpen] = useState(false);
  const [templateDraft, setTemplateDraft] = useState<SiteReportTemplate | null>(null);
  const [templateSaving, setTemplateSaving] = useState(false);
  const [wordTemplateFile, setWordTemplateFile] = useState<File | null>(null);
  const [downloadingWordId, setDownloadingWordId] = useState("");
  const autoOpenedReport = useRef("");

  const fetchReports = useCallback(async () => {
    setIsLoading(true);
    setLoadError("");
    try {
      let data;
      if (activeProjectId) {
        data = await siteReportsService.getByProject(activeProjectId);
      } else {
        data = await siteReportsService.list({ projectId: filterProject || undefined,
          status: filterStatus || undefined, discipline: filterDiscipline || undefined,
          dateFrom: dateFrom || undefined, dateTo: dateTo || undefined,
          hasAttachments: onlyAttachments ? true : undefined });
      }
      setReports(data || []);
    } catch (err: any) {
      setReports([]);
      const message = errorMessage(err, "Unable to load site reports.");
      setLoadError(message);
      toast.error(message);
    }
    setIsLoading(false);
  }, [activeProjectId, filterProject, filterStatus, filterDiscipline, dateFrom, dateTo, onlyAttachments]);

  useEffect(() => {
    if (isFirstRender.current) {
      isFirstRender.current = false;
      fetchReports();
      return;
    }
    const timer = setTimeout(() => fetchReports(), 0);
    return () => clearTimeout(timer);
  }, [fetchReports]);
  useEffect(() => {
    if (activeProjectId && workspace.project) {
      setProjects([workspace.project]); setProjectId(activeProjectId);
      api.tasks.getByProject(activeProjectId).then((response: any) => setTasks(Array.isArray(response) ? response : response.data || [])).catch(() => setTasks([]));
    }
    else api.projects.list().then(r => { setProjects(r.data); if(r.data[0]) setProjectId(r.data[0].id); });
    api.field.context().then(context => { const ids = context.projects.filter(project => project.isSiteEngineer).map(project => project.id); setSiteProjectIds(ids); if (!seesAllWork && ids[0]) setProjectId(ids[0]); }).catch(() => setSiteProjectIds([]));
  }, [activeProjectId, seesAllWork, workspace.project]);
  const canSubmit = hasCapability("site_report.submit") && (seesAllWork || siteProjectIds.length > 0);
  const canManageTemplate = canConfigureCompanySiteReportTemplate(
    hasCapability("org.manage_roles"), template,
  );

  const loadTemplate = useCallback(async (selectedProjectId: string) => {
    if (!selectedProjectId) return;
    try { setTemplate(await api.siteReports.activeTemplate(selectedProjectId)); }
    catch { setTemplate(null); }
  }, []);

  /* The active template serves people who file reports or manage templates;
     anyone else (a client representative reading reports) is refused by the
     server, so the page does not ask. */
  const usesTemplate = hasCapability("site_report.submit") || hasCapability("org.manage_roles");
  useEffect(() => {
    const selectedProjectId = activeProjectId || projectId;
    if (selectedProjectId && usesTemplate) void loadTemplate(selectedProjectId);
  }, [activeProjectId, loadTemplate, projectId, usesTemplate]);

  // Opening a site report from a scheduled visit prefills the report from that
  // visit instead of asking the engineer to retype what the platform knows.
  const siteVisitId = searchParams.get("siteVisitId");
  useEffect(() => {
    if (!siteVisitId) return;
    let cancelled = false;
    axios.get(`/site-visits/${siteVisitId}/report-prefill`).then(({ data }) => {
      if (cancelled) return;
      setPrefilledVisit({ id: siteVisitId, visitType: data.visitType, reportDate: data.reportDate });
      setProjectId((current) => data.projectId || current);
      setReportDate(data.reportDate || new Date().toISOString().slice(0, 10));
      setSummary((current) => current || data.summaryText || "");
      setFormOpen(true);
    }).catch(() => {
      toast.error("The linked site visit could not be loaded; start the report manually.");
    });
    return () => { cancelled = true; };
  }, [siteVisitId]);
  const saveReport = async (reviewStatus: "draft" | "submitted") => {
    if (savingReportRef.current) return;
    savingReportRef.current = true;
    setIsSaving(true);
    try {
      if (editingId) {
        await api.reports.update(editingId, { taskId: taskId || null, reportDate, summaryText: summary, weatherConditions: weather || null, workersCount: workers ? Number(workers) : null, equipment: equipment || null, workCompleted: workCompleted || null, workInProgress: workInProgress || null, delays: delays || null, issuesSummary: issuesSummary || null, notes: notes || null, structuredData: customFields, reportDocument: reportDocument || undefined, reviewStatus });
        if (photos.length) {
          await Promise.all(photos.map((photo) => api.attachments.upload(
            photo, activeProjectId || projectId, "SITE_REPORT", editingId,
          )));
        }
      } else {
        await api.reports.create({projectId:activeProjectId || projectId,reportType:"site_report",title:template?.name || "Site report",content:summary,reportDate,weatherConditions:weather,workersCount:workers?Number(workers):undefined,photos,taskId:taskId||undefined,equipment:equipment||undefined,workCompleted:workCompleted||undefined,workInProgress:workInProgress||undefined,delays:delays||undefined,issuesSummary:issuesSummary||undefined,notes:notes||undefined,structuredData:customFields,reviewStatus});
      }
      setFormOpen(false); setEditingId(""); setReportDocument(null); setReportDate(new Date().toISOString().slice(0, 10)); setSummary(""); setPhotos([]); setTaskId(""); setEquipment(""); setWorkCompleted(""); setWorkInProgress(""); setDelays(""); setIssuesSummary(""); setNotes(""); setCustomFields({});
      await fetchReports();
      toast.success(reviewStatus === "draft" ? t("siteReports.draft_saved") : t("siteReports.report_submitted"));
    } catch (err: any) {
      toast.error(errorMessage(err, t("siteReports.save_failed")));
    } finally {
      savingReportRef.current = false;
      setIsSaving(false);
    }
  };
  const submitReport = (e: React.FormEvent) => { e.preventDefault(); saveReport("submitted"); };
  const editDraft = (report: SiteReport) => {
    setReportDocument((report.structuredData?.reportDocument as ReportDocument | undefined) || null);
    setEditingId(report.id); setReportDate(report.reportDate); setSummary(report.summaryText || ""); setWeather(report.weatherConditions || "");
    setWorkers(report.workersCount?.toString() || ""); setTaskId(report.taskId || ""); setEquipment(report.equipment || "");
    setWorkCompleted(report.workCompleted || ""); setWorkInProgress(report.workInProgress || ""); setDelays(report.delays || "");
    setIssuesSummary(report.issuesSummary || ""); setNotes(report.notes || ""); setPhotos([]); setFormOpen(true);
    setCustomFields(Object.fromEntries(Object.entries(report.structuredData || {}).filter(([key, value]) => !["reportDate","summaryText","workersCount","equipment","workCompleted","workInProgress","delays","issuesSummary","notes"].includes(key) && (typeof value === "string" || typeof value === "number"))) as Record<string, string | number>);
    if (report.templateSnapshot) setTemplate(report.templateSnapshot);
  };

  useEffect(() => {
    if (searchParams.get("edit") !== "1" || !focusedReportId || autoOpenedReport.current === focusedReportId) return;
    const report = reports.find((item) => item.id === focusedReportId);
    if (report?.reviewStatus === "draft" && report.submittedById === user?.id) {
      autoOpenedReport.current = focusedReportId;
      editDraft(report);
    }
  }, [focusedReportId, reports, searchParams, user?.id]);

  const openTemplateEditor = async () => {
    const selectedProjectId = activeProjectId || projectId;
    if (!selectedProjectId) return;
    try {
      const current = await api.siteReports.activeTemplate(selectedProjectId);
      if (!current.companyId && !current.projectId) {
        setTemplate(current);
        toast(t("siteReports.independent_default_template"));
        return;
      }
      setTemplateDraft({ ...current, fields: current.fields.map((field) => ({ ...field })) });
      setTemplateOpen(true);
    } catch (caught: unknown) { toast.error(errorMessage(caught, t("siteReports.template_load_failed"))); }
  };

  const saveTemplate = async () => {
    const selectedProjectId = activeProjectId || projectId;
    if (!templateDraft || !selectedProjectId) return;
    setTemplateSaving(true);
    try {
      const saved = await api.siteReports.replaceActiveTemplate(selectedProjectId, templateDraft.name, templateDraft.language, templateDraft.fields.map((field, order) => ({ ...field, order })));
      setTemplate(saved); setTemplateDraft(saved); setTemplateOpen(false);
      toast.success(t("siteReports.template_saved", { version: saved.version }));
    } catch (caught: unknown) { toast.error(errorMessage(caught, t("siteReports.template_save_failed"))); }
    finally { setTemplateSaving(false); }
  };

  const uploadWordTemplate = async () => {
    const selectedProjectId = activeProjectId || projectId;
    if (!selectedProjectId || !wordTemplateFile) return;
    setTemplateSaving(true);
    try {
      const saved = await api.siteReports.uploadWordTemplate(selectedProjectId, wordTemplateFile);
      setTemplate(saved); setTemplateDraft(saved); setWordTemplateFile(null);
      toast.success(t("siteReports.word_template_uploaded", { version: saved.version }));
    } catch (caught: unknown) {
      toast.error(errorMessage(caught, t("siteReports.word_template_upload_failed")));
    } finally { setTemplateSaving(false); }
  };

  const downloadWord = async (report: SiteReport) => {
    setDownloadingWordId(report.id);
    try {
      const response = await api.siteReports.downloadWord(report.id);
      const url = URL.createObjectURL(response.data);
      const link = document.createElement("a");
      link.href = url;
      link.download = `site-report-${report.reportDate}-v${report.reportVersion || 1}.docx`;
      document.body.appendChild(link); link.click(); link.remove(); URL.revokeObjectURL(url);
    } catch (caught: unknown) {
      toast.error(errorMessage(caught, t("siteReports.word_download_failed")));
    } finally { setDownloadingWordId(""); }
  };

  const moveTemplateField = (index: number, direction: -1 | 1) => {
    if (!templateDraft) return;
    const target = index + direction;
    if (target < 0 || target >= templateDraft.fields.length) return;
    const fields = [...templateDraft.fields];
    [fields[index], fields[target]] = [fields[target], fields[index]];
    setTemplateDraft({ ...templateDraft, fields: fields.map((field, order) => ({ ...field, order })) });
  };

  // Verification is a Manager-only backend action (`site_report.verify`); this
  // button only ever appears for a report already in the "submitted" state, but
  // the server re-validates the role, the project assignment and the state
  // transition regardless of what the UI shows.
  const verifyReport = async (report: SiteReport) => {
    setVerifyingId(report.id);
    try {
      await api.siteReports.review(report.id, { approved: true });
      await fetchReports();
      toast.success(t("siteReports.report_verified"));
    } catch (err: any) {
      toast.error(errorMessage(err, t("siteReports.review_failed")));
    } finally {
      setVerifyingId("");
    }
  };
  const submitRejection = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!rejectingReport || !rejectionReason.trim()) return;
    setVerifyingId(rejectingReport.id);
    try {
      await api.siteReports.review(rejectingReport.id, { approved: false, rejectionReason: rejectionReason.trim() });
      setRejectingReport(null); setRejectionReason("");
      await fetchReports();
      toast.success(t("siteReports.report_rejected"));
    } catch (err: any) {
      toast.error(errorMessage(err, t("siteReports.review_failed")));
    } finally {
      setVerifyingId("");
    }
  };

  const visibleReports = focusedReportId ? reports.filter((report) => report.id === focusedReportId) : reports;
  const editingReport = reports.find((report) => report.id === editingId);
  const templateFieldLabel = (
    field: SiteReportTemplateField,
    reportTemplate: SiteReportTemplate | null = template,
  ) => reportTemplate?.language === "ar" ? field.labelAr : field.labelEn;
  const templateFieldValue = (key: string): string | number => {
    switch (key) {
      case "reportDate": return reportDate;
      case "summaryText": return summary;
      case "workersCount": return workers;
      case "equipment": return equipment;
      case "workCompleted": return workCompleted;
      case "workInProgress": return workInProgress;
      case "delays": return delays;
      case "issuesSummary": return issuesSummary;
      case "notes": return notes;
      default: return customFields[key] ?? "";
    }
  };
  const setTemplateFieldValue = (field: SiteReportTemplateField, rawValue: string) => {
    switch (field.key) {
      case "reportDate": setReportDate(rawValue); break;
      case "summaryText": setSummary(rawValue); break;
      case "workersCount": setWorkers(rawValue); break;
      case "equipment": setEquipment(rawValue); break;
      case "workCompleted": setWorkCompleted(rawValue); break;
      case "workInProgress": setWorkInProgress(rawValue); break;
      case "delays": setDelays(rawValue); break;
      case "issuesSummary": setIssuesSummary(rawValue); break;
      case "notes": setNotes(rawValue); break;
      default:
        setCustomFields((current) => ({
          ...current,
          [field.key]: field.fieldType === "number" && rawValue !== "" ? Number(rawValue) : rawValue,
        }));
    }
  };
  const renderTemplateField = (field: SiteReportTemplateField) => {
    const label = templateFieldLabel(field);
    const value = String(templateFieldValue(field.key));
    const common = {
      className: "mt-1 w-full rounded-md border bg-background p-2",
      required: field.required,
      value,
      onChange: (event: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) => setTemplateFieldValue(field, event.target.value),
    };
    return <label key={field.key} className="block text-sm font-medium">{label}{field.required ? <span className="ms-1 text-destructive">*</span> : null}{field.fieldType === "select" ? <select {...common}><option value="">{t("siteReports.select_value")}</option>{field.options.map((option) => <option key={option} value={option}>{option}</option>)}</select> : field.fieldType === "multiline" ? <textarea {...common} className={`${common.className} min-h-24`} /> : <input {...common} type={field.fieldType === "number" ? "number" : field.fieldType === "date" ? "date" : "text"} min={field.fieldType === "number" ? 0 : undefined} />}</label>;
  };

  return (
    <div className="page-container space-y-6">
      <PageHeader
        context={workspace.project?.name}
        title={t("siteReports.site_reports")}
        description={t("siteReports.daily_site_progress_reports")}
        actions={<div className="flex flex-wrap gap-2">{canManageTemplate && activeProjectId ? <Button variant="outline" onClick={() => void openTemplateEditor()}>{t("siteReports.configure_template")}</Button> : null}{canSubmit ? <Button leftIcon={<Plus size={15} />} onClick={() => { setCustomFields({}); setFormOpen(true); }}>{t("siteReports.create_manually")}</Button> : null}</div>}
      />
      {focusedReportId && <div className="flex items-center justify-between border bg-card px-3 py-2 text-sm"><span>{t("siteReports.showing_the_site_report_opened_from_your")}</span><Button size="sm" variant="ghost" onClick={() => setSearchParams({})}>{t("siteReports.show_all_reports")}</Button></div>}

      <Card className="grid gap-3 p-4 md:grid-cols-6">
        {activeProjectId ? <div className="flex items-center text-sm font-medium">{workspace.project?.name || t("project.selectedProject")}</div> : <Select value={filterProject} onChange={e=>setFilterProject(e.target.value)} options={[{value:"",label:t("project.allProjects")},...projects.map(project=>({value:project.id,label:project.name}))]}/>}
        <Select value={filterStatus} onChange={e=>setFilterStatus(e.target.value)} options={[{value:"",label:t("siteReports.all_statuses")},...['draft','submitted','approved','rejected'].map(value=>({value,label:vocabulary.reviewStatus(value)}))]}/>
        <Select value={filterDiscipline} onChange={e=>setFilterDiscipline(e.target.value)} options={[{value:"",label:t("siteReports.all_disciplines")},...disciplineOptions]}/>
        <Input type="date" value={dateFrom} onChange={e=>setDateFrom(e.target.value)}/>
        <Input type="date" value={dateTo} onChange={e=>setDateTo(e.target.value)}/>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={onlyAttachments} onChange={e=>setOnlyAttachments(e.target.checked)}/> {t("siteReports.has_attachments")}</label>
      </Card>

      <div className="flex flex-wrap items-end justify-between gap-2">
        <div><h2 className="text-lg font-semibold">{t("siteReports.saved_reports")}</h2><p className="text-sm text-muted-foreground">{t("siteReports.saved_reports_hint")}</p></div>
        {!isLoading && !loadError && <Badge variant="info">{visibleReports.length} {t("siteReports.site_reports")}</Badge>}
      </div>

      {isLoading ? (
        <Card className="p-10"><Loader text={t("common.loading")} /></Card>
      ) : loadError ? (
        <Card className="border-state-overdue/30 p-6"><p className="font-medium text-state-overdue">{loadError}</p><Button className="mt-3" size="sm" variant="outline" onClick={() => void fetchReports()}>{t("common.retry")}</Button></Card>
      ) : visibleReports.length === 0 ? (
        <Card>
          <div className="empty-state">
            <HardHat size={22} strokeWidth={1.5} className="empty-state-icon" aria-hidden />
            <p className="empty-state-title">{t("siteReports.no_site_reports")}</p>
          </div>
        </Card>
      ) : (
        <div className="space-y-2">
          {visibleReports.map((report) => (
            <Card key={report.id} className="p-4">
              <div className="flex items-center justify-between">
                <div>
                  <p className="font-medium">{formatDate(report.reportDate)}</p>
                  <p className="text-sm text-muted-foreground line-clamp-2">
                    {report.summaryText}
                  </p>
                  {report.weatherConditions && (
                    <Badge size="sm" className="mt-1">
                      {report.weatherConditions}
                    </Badge>
                  )}
                   {report.reviewStatus && <Badge size="sm" className="mt-1 ms-2" variant={report.reviewStatus === "approved" ? "success" : report.reviewStatus === "rejected" ? "danger" : report.reviewStatus === "submitted" ? "warning" : "neutral"}>{vocabulary.reviewStatus(report.reviewStatus)}</Badge>}
                   {report.templateVersion ? <Badge size="sm" className="mt-1 ms-2" variant="neutral">{t("siteReports.template_version", { version: report.templateVersion })}</Badge> : null}
                   {report.reviewStatus === "draft" && report.submittedById === user?.id && <Button className="ms-2" size="sm" variant="ghost" onClick={() => editDraft(report)}>{t("siteReports.edit_draft")}</Button>}
                   {report.reviewStatus !== "draft" && <Button className="ms-2" size="sm" variant="outline" isLoading={downloadingWordId === report.id} onClick={() => void downloadWord(report)}>{t("siteReports.download_word")}</Button>}
                   {(report.workCompleted || report.workInProgress || report.equipment || report.delays || report.issuesSummary || report.notes || report.workersCount !== undefined) && <details className="mt-3 rounded-lg border p-3 text-sm"><summary className="cursor-pointer font-medium">{t("siteReports.report_details")}</summary><dl className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">{report.workCompleted && <div><dt className="text-xs text-muted-foreground">{t("siteReports.work_completed")}</dt><dd>{report.workCompleted}</dd></div>}{report.workInProgress && <div><dt className="text-xs text-muted-foreground">{t("siteReports.work_in_progress")}</dt><dd>{report.workInProgress}</dd></div>}{report.workersCount !== undefined && <div><dt className="text-xs text-muted-foreground">{t("siteReports.workers_count")}</dt><dd>{report.workersCount}</dd></div>}{report.equipment && <div><dt className="text-xs text-muted-foreground">{t("siteReports.equipment")}</dt><dd>{report.equipment}</dd></div>}{report.delays && <div><dt className="text-xs text-muted-foreground">{t("siteReports.delay_notes")}</dt><dd>{report.delays}</dd></div>}{report.issuesSummary && <div><dt className="text-xs text-muted-foreground">{t("siteReports.issue_references_summary")}</dt><dd>{report.issuesSummary}</dd></div>}{report.notes && <div><dt className="text-xs text-muted-foreground">{t("siteReports.additional_notes")}</dt><dd>{report.notes}</dd></div>}</dl></details>}
                  <AttachmentPanel projectId={report.projectId} entityType="SITE_REPORT" entityId={report.id} initialCount={report.attachmentCount} />
                  {/* Forward only: a site report is circulated for awareness,
                      while its formal review is the separate PM verification
                      action below — offering "Ask for Opinion" here would blur
                      the two. */}
                  <CommunicationActions className="mt-2" entityType="SITE_REPORT" entityId={report.id} projectId={report.projectId} intents={["forward"]} />

                  {/* Verification: server-enforced for the assigned Project
                      Manager only (site_report.verify); this UI merely hides
                      the action for everyone else — it is not the guard. */}
                  {canVerify && report.reviewStatus === "submitted" && (
                    <div className="mt-3 flex items-center gap-2 rounded-lg border bg-muted/20 p-3">
                      <span className="text-sm font-medium">{t("siteReports.verification_needed")}</span>
                      <Button size="sm" isLoading={verifyingId === report.id} onClick={() => verifyReport(report)}>{t("siteReports.verify")}</Button>
                      <Button size="sm" variant="outline" disabled={verifyingId === report.id} onClick={() => { setRejectingReport(report); setRejectionReason(""); }}>{t("siteReports.reject")}</Button>
                    </div>
                  )}
                  {report.reviewStatus === "rejected" && report.rejectionReason && (
                    <p className="mt-2 rounded-lg border border-state-overdue/30 bg-wash-overdue px-3 py-2 text-sm text-state-overdue">
                      <span className="font-medium">{t("siteReports.rejection_reason")}:</span> {report.rejectionReason}
                    </p>
                  )}
                  {report.missingRequiredFields?.length ? <div className="mt-3 rounded-lg border border-warning/40 bg-warning/10 p-3 text-sm"><p className="font-medium">{t("siteReports.missing_required")}</p><p className="mt-1">{report.missingRequiredFields.map((key) => { const snapshot = report.templateSnapshot || null; const field = snapshot?.fields.find((item) => item.key === key); return field ? templateFieldLabel(field, snapshot) : key; }).join(", ")}</p></div> : null}
                  {report.acknowledgedBy && report.acknowledgedAt ? <p className="mt-3 text-xs text-muted-foreground">{t("siteReports.acknowledged_by", { name: report.acknowledgedBy.fullName, date: formatDate(report.acknowledgedAt), version: report.reportVersion || 1 })}</p> : null}
                  {(report.reviewStatus === "approved" || report.reviewStatus === "rejected") && report.reviewedBy && (
                    <p className="mt-1 text-xs text-muted-foreground">
                      {t("siteReports.reviewed_by", { name: report.reviewedBy.fullName, date: report.reviewedAt ? formatDate(report.reviewedAt) : "" })}
                    </p>
                  )}
                </div>
                {report.progressPercentageReported !== undefined && report.progressPercentageReported !== null && <div className="text-right">
                  <p className="text-lg font-bold">
                    {report.progressPercentageReported}%
                  </p>
                  <p className="text-xs text-muted-foreground">{t("siteReports.progress")}</p>
                </div>}
              </div>
            </Card>
          ))}
        </div>
      )}
      <Modal isOpen={!!rejectingReport} onClose={() => setRejectingReport(null)} title={t("siteReports.reject_report_title")}>
        <form onSubmit={submitRejection} className="space-y-4">
          <p className="text-sm text-muted-foreground">{t("siteReports.reject_report_description")}</p>
          <Input label={t("siteReports.rejection_reason")} value={rejectionReason} onChange={e => setRejectionReason(e.target.value)} required />
          <ModalActions>
            <Button type="button" variant="outline" onClick={() => setRejectingReport(null)}>{t("siteReports.cancel")}</Button>
            <Button type="submit" isLoading={!!rejectingReport && verifyingId === rejectingReport.id} disabled={!rejectionReason.trim()}>{t("siteReports.reject")}</Button>
          </ModalActions>
        </form>
      </Modal>
      <Modal isOpen={formOpen} onClose={() => { setFormOpen(false); setEditingId(""); setPrefilledVisit(null); if (siteVisitId) { const next = new URLSearchParams(searchParams); next.delete("siteVisitId"); setSearchParams(next, { replace: true }); } }} title={editingId ? t("siteReports.edit_draft_title") : t("siteReports.create_title")}>
        <form onSubmit={submitReport} className="space-y-4" dir={template?.language === "ar" ? "rtl" : "ltr"}>
          {prefilledVisit && <div className="rounded-lg border border-primary/40 bg-primary/5 p-3 text-sm"><p className="font-medium">{t("siteReports.prefilled_from_a_scheduled_site_visit")}</p><p className="mt-0.5 text-muted-foreground">{t("siteReports.visit_summary", { type: vocabulary.siteVisitType(prefilledVisit.visitType), date: prefilledVisit.reportDate })}</p></div>}
          {editingReport?.voiceAnalysisId ? <div className="rounded-lg border border-primary/30 bg-primary/5 p-3 text-sm"><p className="font-medium">{t("siteReports.voice_draft_notice")}</p><p className="mt-1 text-muted-foreground">{t("siteReports.voice_draft_trace_hint")}</p></div> : null}
          {template && !template.id ? <div className="rounded-lg border border-primary/30 bg-primary/5 p-3 text-sm">{t("siteReports.independent_default_template")}</div> : null}
          {template ? <div className="rounded-lg border bg-muted/20 p-3 text-sm">{t("siteReports.report_uses_template_language", { language: template.language === "ar" ? t("siteReports.language_arabic") : t("siteReports.language_english") })}</div> : null}
          {activeProjectId ? <p className="text-sm"><span className="text-muted-foreground">{t("siteReports.project")}</span> {workspace.project?.name}</p> : <Select label={t("siteReports.project_2")} value={projectId} onChange={e=>setProjectId(e.target.value)} options={projects.filter(project => seesAllWork || siteProjectIds.includes(project.id)).map(p=>({value:p.id,label:p.name}))}/>}
          <Select label={t("siteReports.related_task_optional")} value={taskId} onChange={e=>setTaskId(e.target.value)} options={[{value:"",label:t("siteReports.general_daily_report")},...tasks.map(task=>({value:task.id,label:`${task.taskCode} — ${task.name}`}))]}/>
          {reportDocument ? <ReportDocumentEditor document={reportDocument} onChange={setReportDocument} /> : <><Input label={t("siteReports.weather")} value={weather} onChange={e=>setWeather(e.target.value)}/>{(template?.fields || []).slice().sort((a, b) => a.order - b.order).map(renderTemplateField)}</>}
          <label className="block text-sm font-medium">{t("siteReports.optional_photos")}<input className="mt-1 block w-full text-sm" type="file" accept="image/*,.pdf" multiple onChange={e=>setPhotos(Array.from(e.target.files || []))}/></label>
          <ModalActions><Button type="button" variant="outline" onClick={()=>setFormOpen(false)}>{t("siteReports.cancel")}</Button><Button type="button" variant="outline" isLoading={isSaving} disabled={!(activeProjectId || projectId)} onClick={()=>saveReport("draft")}>{t("siteReports.save_draft")}</Button><Button type="submit" isLoading={isSaving} disabled={!(activeProjectId || projectId)}>{t("siteReports.submit_report")}</Button></ModalActions>
        </form>
      </Modal>
      <Modal isOpen={templateOpen} onClose={() => setTemplateOpen(false)} title={t("siteReports.configure_template")}>
        <div className="space-y-3">
          <p className="text-sm text-muted-foreground">{t("siteReports.template_versioning_hint")}</p>
          {templateDraft ? <Select label={t("siteReports.template_language")} value={templateDraft.language} onChange={(event) => setTemplateDraft((current) => current ? { ...current, language: event.target.value as "ar" | "en" } : current)} options={[{ value: "en", label: t("siteReports.language_english") }, { value: "ar", label: t("siteReports.language_arabic") }]} /> : null}
          <div className="rounded-lg border p-3">
            <p className="text-sm font-medium">{t("siteReports.word_template")}</p>
            <p className="mt-1 text-xs text-muted-foreground">{t("siteReports.word_template_hint")}</p>
            {templateDraft?.docxFilename ? <p className="mt-2 text-sm">{templateDraft.docxFilename}</p> : null}
            <div className="mt-2 flex flex-wrap items-center gap-2"><input type="file" accept=".docx,application/vnd.openxmlformats-officedocument.wordprocessingml.document" onChange={(event) => setWordTemplateFile(event.target.files?.[0] || null)} /><Button size="sm" variant="outline" disabled={!wordTemplateFile} isLoading={templateSaving} onClick={() => void uploadWordTemplate()}>{t("siteReports.upload_word_template")}</Button></div>
          </div>
          {templateDraft?.fields.map((field, index) => <div key={field.key} className="grid gap-2 rounded-lg border p-3 sm:grid-cols-[1fr_1fr_auto]">
            <input className="rounded-md border bg-background p-2 text-sm" aria-label={t("siteReports.label_english")} value={field.labelEn} onChange={(event) => setTemplateDraft((current) => current ? { ...current, fields: current.fields.map((item) => item.key === field.key ? { ...item, labelEn: event.target.value } : item) } : current)} />
            <input className="rounded-md border bg-background p-2 text-sm" dir="rtl" aria-label={t("siteReports.label_arabic")} value={field.labelAr} onChange={(event) => setTemplateDraft((current) => current ? { ...current, fields: current.fields.map((item) => item.key === field.key ? { ...item, labelAr: event.target.value } : item) } : current)} />
            <div className="flex items-center gap-1"><label className="me-2 flex items-center gap-1 text-xs"><input type="checkbox" checked={field.required} onChange={(event) => setTemplateDraft((current) => current ? { ...current, fields: current.fields.map((item) => item.key === field.key ? { ...item, required: event.target.checked } : item) } : current)} />{t("siteReports.required")}</label><Button size="sm" variant="ghost" disabled={index === 0} onClick={() => moveTemplateField(index, -1)} aria-label={t("siteReports.move_up")}>↑</Button><Button size="sm" variant="ghost" disabled={index === (templateDraft?.fields.length || 0) - 1} onClick={() => moveTemplateField(index, 1)} aria-label={t("siteReports.move_down")}>↓</Button></div>
          </div>)}
          <ModalActions><Button variant="outline" onClick={() => setTemplateOpen(false)}>{t("siteReports.cancel")}</Button><Button isLoading={templateSaving} onClick={() => void saveTemplate()}>{t("siteReports.save_template_version")}</Button></ModalActions>
        </div>
      </Modal>
    </div>
  );
};
