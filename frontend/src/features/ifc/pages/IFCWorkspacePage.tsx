import { Tabs } from "../../../components/ui/Tabs";
import { useServerText } from "../../../i18n/serverText";
import { useCallback, useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { errorMessage } from "../../../utils/errorMessage";
import { AlertTriangle, Box, Check, Circle, FileUp, RefreshCw, Upload } from "lucide-react";
import toast from "react-hot-toast";
import { useParams, useSearchParams } from "react-router-dom";

import { Badge } from "../../../components/ui/Badge";
import { Button } from "../../../components/ui/Button";
import { Card } from "../../../components/ui/Card";
import { Input } from "../../../components/ui/Input";
import { useRole } from "../../../hooks/useRole";
import api from "../../../services/api";
import type { IFCElement, IFCFinding, IFCModelGroup, IFCSpatialNode, IFCUploadConstraints, IFCVersion } from "../../../types/ifc";
import { CompareTab, FindingsTab, SuggestionsTab } from "../components/IFCActionTabs";
import { ElementsTab } from "../components/IFCElementsTab";
import { DisciplinesTab, GeoreferencingTab, HierarchyTab, NoVersionState, OverviewTab, PropertiesQuantitiesTab, TechnicalDataTab } from "../components/IFCInformationTabs";
import { IFCRevisionActions } from "../components/IFCRevisionActions";
import { EmptyState, ErrorState, IFCTabErrorBoundary, labelize, LoadingState, ProcessingFailure, rejectUpload } from "../components/IFCShared";
import { useProjectWorkspace } from "../../projects/context/ProjectWorkspaceContext";

type Tab = "overview" | "hierarchy" | "elements" | "disciplines" | "properties" | "georeferencing" | "compare" | "findings" | "suggestions" | "technical";
const buildTabs = (t: (key: string) => string): Array<{ id: Tab; label: string; advanced?: boolean }> => [
  { id: "overview", label: t("ifcWorkspace.tab_overview") }, { id: "hierarchy", label: t("ifcWorkspace.tab_model_hierarchy") }, { id: "elements", label: t("ifcWorkspace.tab_elements") },
  { id: "disciplines", label: t("ifcWorkspace.tab_disciplines") }, { id: "properties", label: t("ifcWorkspace.tab_properties_and_quantities") }, { id: "georeferencing", label: t("ifcWorkspace.tab_georeferencing") },
  { id: "compare", label: t("ifcActions.compare_revisions") }, { id: "findings", label: t("ifcWorkspace.tab_findings") },
  { id: "suggestions", label: t("ifcWorkspace.tab_suggestions") }, { id: "technical", label: t("ifcWorkspace.tab_technical_data"), advanced: true },
];
const buildDefaultStages = (t: (key: string) => string) => [
  { key: "upload", label: t("ifcWorkspace.stage_uploading_file"), percentage: 5 }, { key: "validation", label: t("ifcWorkspace.stage_validating_ifc"), percentage: 10 },
  { key: "schema", label: t("ifcWorkspace.stage_reading_ifc_schema"), percentage: 20 }, { key: "hierarchy", label: t("ifcWorkspace.stage_extracting_model_hierarchy"), percentage: 38 },
  { key: "elements", label: t("ifcWorkspace.stage_extracting_elements"), percentage: 52 }, { key: "properties", label: t("ifcWorkspace.stage_extracting_properties_and_quantities"), percentage: 68 },
  { key: "quality", label: t("ifcWorkspace.stage_running_model_quality_checks"), percentage: 82 }, { key: "summary", label: t("ifcWorkspace.stage_generating_intelligence_summary"), percentage: 92 },
  { key: "complete", label: t("ifcWorkspace.stage_completed"), percentage: 100 },
];
const statusTone = (value: string) => value === "READY" ? "success" : value === "FAILED" ? "danger" : value.includes("WARNING") ? "warning" : "info";
const duplicateOf = (error: unknown) => {
  const detail = (error as { response?: { status?: number; data?: { detail?: unknown } } })?.response;
  const body = detail?.data?.detail as { code?: string; existingVersionId?: string; existingModelGroupId?: string; existingVersionNumber?: number; existingTitle?: string; existingStatus?: string } | undefined;
  return detail?.status === 409 && body?.code === "IFC_DUPLICATE" && body.existingVersionId ? body as Required<Pick<typeof body, "existingVersionId">> & typeof body : null;
};

const requestMessage = (error: unknown) => errorMessage(error, "The IFC operation could not be completed.");
const ready = (version?: IFCVersion) => Boolean(version && ["READY", "READY_WITH_WARNINGS"].includes(version.processingStatus));

export const IFCWorkspacePage = () => {
  const { t } = useTranslation();
  const serverText = useServerText();
  const workspace = useProjectWorkspace(); const params = useParams<{ projectId?: string }>();
  const { permissionsReady, hasCapability } = useRole();
  const [searchParams] = useSearchParams();
  const projectId = workspace.projectId || params.projectId;
  const allow = (code: string) => !permissionsReady || hasCapability(code);
  const canUpload = allow("ifc.upload");
  const canReviewSuggestions = allow("ifc.review_suggestion"); const canApplySuggestions = allow("ifc.manage_version");
  const canReviewFindings = allow("ifc.review_finding"); const canCreateIssues = allow("issue.create");
  const canManageVersions = allow("ifc.manage_version"); const canDownload = allow("ifc.download");
  const [models, setModels] = useState<IFCModelGroup[]>([]); const [modelId, setModelId] = useState(""); const [versions, setVersions] = useState<IFCVersion[]>([]); const [versionId, setVersionId] = useState("");
  const [nodes, setNodes] = useState<IFCSpatialNode[]>([]); const [elements, setElements] = useState<IFCElement[]>([]); const [elementTotal, setElementTotal] = useState(0); const [findings, setFindings] = useState<IFCFinding[]>([]);
  const [tab, setTab] = useState<Tab>("overview"); const [affectedElementIds, setAffectedElementIds] = useState<string[]>([]);
  const [loadingModels, setLoadingModels] = useState(true); const [loadingCore, setLoadingCore] = useState(false); const [modelsError, setModelsError] = useState(""); const [nodesError, setNodesError] = useState(""); const [elementsError, setElementsError] = useState("");
  const [busy, setBusy] = useState(false); const [newName, setNewName] = useState(""); const [uploadProgress, setUploadProgress] = useState<number>();
  const [upload, setUpload] = useState<{ file?: File; title: string; revision: string; versionType: string }>({ title: "", revision: "", versionType: "DESIGN" });
  const [constraints, setConstraints] = useState<IFCUploadConstraints>(); const [fileError, setFileError] = useState("");
  const tabs = buildTabs(t);

  const loadModels = useCallback(async () => { if (!projectId) return; setLoadingModels(true); setModelsError(""); try { const values = await api.ifc.models(projectId); setModels(values); setModelId((current) => current && values.some((item) => item.id === current) ? current : values[0]?.id || ""); } catch (error) { console.error("[IFC Intelligence] model groups failed", error); setModelsError(requestMessage(error)); } finally { setLoadingModels(false); } }, [projectId]);
  const loadVersions = useCallback(async () => { if (!projectId || !modelId) { setVersions([]); setVersionId(""); return; } try { const values = await api.ifc.versions(projectId, modelId); setVersions(values); setVersionId((current) => current && values.some((item) => item.id === current) ? current : values.find((item) => item.isActive)?.id || values[0]?.id || ""); } catch (error) { toast.error(requestMessage(error)); } }, [modelId, projectId]);
  useEffect(() => { void loadModels(); }, [loadModels]); useEffect(() => { void loadVersions(); }, [loadVersions]);
  useEffect(() => { if (!projectId) return; void api.ifc.uploadConstraints(projectId).then(setConstraints).catch((error) => console.error("[IFC Intelligence] upload constraints unavailable", error)); }, [projectId]);

  const selectFile = (file?: File) => {
    setUpload((value) => ({ ...value, file }));
    const rejection = file ? rejectUpload(file, constraints) : null;
    setFileError(rejection ? t(rejection.key, rejection.values) : "");
  };
  const processingWarning = upload.file && constraints?.maxProcessableFileMb && upload.file.size > constraints.maxProcessableFileMb * 1024 * 1024
    ? t("ifcWorkspace.file_exceeds_processing_limit", { size: (upload.file.size / 1024 / 1024).toFixed(0), limit: constraints.maxProcessableFileMb })
    : "";
  const inFlight = useRef(false);

  const current = versions.find((item) => item.id === versionId); const currentModel = models.find((item) => item.id === modelId);
  useEffect(() => { if (!projectId || !current || ready(current) || current.processingStatus === "FAILED") return; const timer = window.setInterval(() => { void api.ifc.version(projectId, current.id).then((updated) => setVersions((values) => values.map((item) => item.id === updated.id ? updated : item))).catch((error) => console.error("[IFC Intelligence] processing poll failed", error)); }, 2000); return () => window.clearInterval(timer); }, [current, projectId]);
  const loadCore = useCallback(async () => { if (!projectId || !versionId || !ready(current)) { setNodes([]); setElements([]); setFindings([]); return; } setLoadingCore(true); setNodesError(""); setElementsError(""); const [tree, page, quality] = await Promise.allSettled([api.ifc.hierarchy(projectId, versionId), api.ifc.elements(projectId, versionId, { pageSize: 200 }), api.ifc.findings(projectId, { versionId, pageSize: 200 })]); if (tree.status === "fulfilled") setNodes(tree.value); else { console.error("[IFC Intelligence:Hierarchy] loading failed", tree.reason); setNodesError(requestMessage(tree.reason)); } if (page.status === "fulfilled") { setElements(page.value.items); setElementTotal(page.value.total); } else { console.error("[IFC Intelligence:Elements] summary loading failed", page.reason); setElementsError(requestMessage(page.reason)); }
    if (quality.status === "fulfilled") setFindings(quality.value.items); else console.error("[IFC Intelligence:Findings] preload failed", quality.reason); setLoadingCore(false); }, [current, projectId, versionId]);
  useEffect(() => { void loadCore(); }, [loadCore]);
  useEffect(()=>{const requested=searchParams.get("tab") as Tab|null;if(requested&&tabs.some(item=>item.id===requested))setTab(requested);const elementIds=(searchParams.get("elementIds")||"").split(",").filter(Boolean);const nodeId=searchParams.get("nodeId")||undefined;if(elementIds.length){setAffectedElementIds(elementIds);if(!requested||requested===("viewer" as Tab))setTab("elements");}void nodeId;},[searchParams]);

  const createGroup = async () => { if (!projectId || !newName.trim()) return; setBusy(true); try { const item = await api.ifc.createModel(projectId, { name: newName.trim() }); setNewName(""); await loadModels(); setModelId(item.id); toast.success(t("ifcWorkspace.model_group_created")); } catch (error) { toast.error(requestMessage(error)); } finally { setBusy(false); } };
  const uploadVersion = async () => {
    if (inFlight.current || !projectId || !modelId || !upload.file || fileError || !upload.title.trim() || !upload.revision.trim()) return;
    inFlight.current = true; setBusy(true); setUploadProgress(0);
    try {
      const item = await api.ifc.uploadVersion(projectId, modelId, upload.file, { title: upload.title, revisionCode: upload.revision, versionType: upload.versionType }, setUploadProgress);
      setUpload({ title: "", revision: "", versionType: "DESIGN" }); setFileError(""); await loadVersions(); setVersionId(item.id);
      toast.success(t("ifcWorkspace.ifc_uploaded_processing_started"));
    } catch (error) {
      const duplicate = duplicateOf(error);
      if (duplicate) {
        toast.error(t("ifcWorkspace.duplicate_upload", { number: duplicate.existingVersionNumber, title: duplicate.existingTitle, status: labelize(duplicate.existingStatus || "") }));
        setUpload({ title: "", revision: "", versionType: "DESIGN" });
        if (duplicate.existingModelGroupId && duplicate.existingModelGroupId !== modelId) setModelId(duplicate.existingModelGroupId);
        else await loadVersions();
        setVersionId(duplicate.existingVersionId);
      } else {
        toast.error(requestMessage(error));
      }
    } finally { inFlight.current = false; setBusy(false); window.setTimeout(() => setUploadProgress(undefined), 800); }
  };
  const retryProcessing = async () => {
    if (inFlight.current || !projectId || !current) return;
    inFlight.current = true; setBusy(true);
    try { await api.ifc.retryVersion(projectId, current.id); await loadVersions(); toast.success(t("ifcWorkspace.ifc_processing_queued_again")); }
    catch (error) { toast.error(requestMessage(error)); }
    finally { inFlight.current = false; setBusy(false); }
  };
  const applyDesignation = (updated: IFCVersion, designation: "active" | "baseline") =>
    setVersions((values) => values.map((item) => item.id === updated.id ? updated
      : designation === "active" ? { ...item, isActive: false } : { ...item, isBaseline: false }));
  const viewElements = (ids: string[]) => { setAffectedElementIds(ids); setTab("elements"); };
  const disciplineCount = Object.values(current?.modelSummaryJson?.disciplineBreakdown || {}).filter((value) => value > 0).length;
  const stages = current?.modelSummaryJson?.processingStages || buildDefaultStages(t); const shownProgress = uploadProgress ?? current?.processingProgress ?? 0;

  if (!projectId) return <Card>{t("ifcWorkspace.select_a_project_to_open_ifc")}</Card>;
  return <div className="page-container space-y-5">
    <div className="page-header"><div><h1 className="page-title">{t("projectDetail.ifc_intelligence")}</h1><p className="mt-1 text-sm text-muted-foreground">{t("ifcWorkspace.readable_model_facts")}</p></div><div className="flex flex-wrap gap-2"><select aria-label={t("ifcWorkspace.model_group")} className="rounded-md border bg-background px-3 py-2 text-sm" value={modelId} onChange={(event) => setModelId(event.target.value)}><option value="">{t("ifcWorkspace.select_model_group")}</option>{models.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select><select aria-label={t("ifcWorkspace.model_revision")} className="rounded-md border bg-background px-3 py-2 text-sm" value={versionId} onChange={(event) => setVersionId(event.target.value)}><option value="">{t("ifcWorkspace.select_revision")}</option>{versions.map((item) => <option key={item.id} value={item.id}>v{item.versionNumber} · {item.revisionCode || item.title} · {labelize(item.processingStatus)}{item.isActive ? ` · ${t("ifcWorkspace.active_revision")}` : ""}{item.isBaseline ? ` · ${t("ifcWorkspace.baseline_revision")}` : ""}</option>)}</select></div></div>

    {canUpload && <Card><h2 className="flex items-center gap-2 font-semibold"><FileUp size={18}/> {t("ifcWorkspace.upload_ifc_revision")}</h2><p className="mt-1 text-sm text-muted-foreground">{t("ifcWorkspace.create_or_select_a_model_group")}</p><div className="mt-4 grid gap-3 lg:grid-cols-[1fr_auto_1fr_1fr_1fr_auto]"><Input label={t("ifcWorkspace.new_model_group")} value={newName} onChange={(event) => setNewName(event.target.value)} placeholder={t("ifcWorkspace.architectural_model")}/><Button className="self-end" variant="outline" disabled={!newName.trim() || busy} onClick={() => void createGroup()}>{t("ifcWorkspace.create_group")}</Button><select aria-label={t("ifcWorkspace.version_type")} className="self-end rounded-md border bg-background px-3 py-2 text-sm" value={upload.versionType} onChange={(event) => setUpload((value) => ({ ...value, versionType: event.target.value }))}><option value="DESIGN">{t("ifcWorkspace.design")}</option><option value="COORDINATION">{t("ifcWorkspace.coordination")}</option><option value="CONSTRUCTION">{t("ifcWorkspace.construction")}</option><option value="AS_BUILT">{t("ifcWorkspace.as_built")}</option><option value="REFERENCE">{t("ifcWorkspace.reference")}</option></select><Input label={t("ifcWorkspace.version_title")} value={upload.title} onChange={(event) => setUpload((value) => ({ ...value, title: event.target.value }))} placeholder={t("ifcWorkspace.issued_for_coordination")}/><Input label={t("ifcWorkspace.revision_identifier")} value={upload.revision} onChange={(event) => setUpload((value) => ({ ...value, revision: event.target.value }))} placeholder="P03"/><div className="self-end space-y-2"><input aria-label={t("ifcWorkspace.ifc_file")} type="file" accept=".ifc" className="block max-w-52 text-xs" onChange={(event) => selectFile(event.target.files?.[0])}/><Button disabled={!modelId || !upload.file || Boolean(fileError) || !upload.title.trim() || !upload.revision.trim() || busy} onClick={() => void uploadVersion()}><Upload size={15}/> {t("ifcWorkspace.upload_ifc_button")}</Button></div></div>{fileError ? <p className="mt-3 flex items-center gap-2 text-sm text-state-overdue"><AlertTriangle size={15}/> {fileError}</p> : processingWarning ? <p className="mt-3 flex items-center gap-2 text-sm text-state-review"><AlertTriangle size={15}/> {processingWarning}</p> : constraints && <p className="mt-3 text-xs text-muted-foreground">{t("ifcWorkspace.upload_limits_hint", { limit: constraints.maxFileMb, schemas: constraints.supportedSchemas.join(", ") })}</p>}</Card>}

    {loadingModels ? <LoadingState label={t("ifcWorkspace.loading_ifc_model_groups")}/> : modelsError ? <ErrorState message={modelsError} onRetry={() => void loadModels()}/> : !models.length ? <EmptyState title={t("ifcWorkspace.no_ifc_models_yet")} description={t("ifcWorkspace.create_a_model_group_then_upload")} action={<Box className="mx-auto text-muted-foreground"/>}/> : !current ? <NoVersionState/> : <>
      <Card className={current.processingStatus === "FAILED" ? "border-state-overdue/30" : ""}><div className="flex flex-wrap items-center justify-between gap-3"><div><h2 className="font-semibold">{t("ifcWorkspace.model_processing")}</h2><p className="text-sm text-muted-foreground">{current.processingStatus === "FAILED" ? current.parsingErrorMessage || t("ifcWorkspace.parsing_or_extraction_failed") : ready(current) ? t("ifcWorkspace.processing_completed_and_ready") : serverText(stages.findLast((stage) => shownProgress >= stage.percentage)?.label) || t("ifcWorkspace.stage_validating_ifc")}</p></div><div className="flex items-center gap-3"><Badge variant={statusTone(current.processingStatus)}>{labelize(current.processingStatus)}</Badge><b className="text-xl">{shownProgress}%</b>{current.processingStatus === "FAILED" && <Button variant="outline" size="sm" disabled={busy} onClick={() => void retryProcessing()}><RefreshCw size={15}/> {t("common.retry")}</Button>}</div></div><div className="mt-4 h-3 overflow-hidden bg-muted"><div className={`h-full transition-all ${current.processingStatus === "FAILED" ? "bg-state-overdue" : "bg-primary"}`} style={{ width: `${Math.min(100, shownProgress)}%` }}/></div><div className="mt-4 grid gap-2 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5">{stages.map((stage) => { const complete = ready(current) || (current.processingStatus !== "FAILED" && shownProgress >= stage.percentage); return <div key={stage.key} className={`flex items-center gap-2 rounded-lg border p-2 text-xs ${complete ? "border-state-verified/30 bg-wash-verified text-state-verified" : "text-muted-foreground"}`}>{complete ? <Check size={14}/> : <Circle size={12}/>} {serverText(stage.label)}</div>; })}</div></Card>
      {ready(current) && <Card><div className="flex flex-wrap items-center justify-between gap-3"><div><p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">{currentModel?.name} · {labelize(current.versionType)}</p><h2 className="mt-1 text-xl font-bold">{current.title}</h2><p className="text-sm text-muted-foreground">{t("ifcWorkspace.revision_summary", { revision: current.revisionCode || `v${current.versionNumber}`, count: current.entityCount.toLocaleString(), disciplines: disciplineCount })}</p></div><div className="flex flex-wrap gap-2"><Button size="sm" variant="outline" onClick={() => setTab("compare")}>{t("ifcWorkspace.compare_revision")}</Button><Button size="sm" variant="outline" onClick={() => setTab("technical")}>{t("ifcWorkspace.technical_information")}</Button></div></div><div className="mt-4 border-t pt-4"><IFCRevisionActions projectId={projectId} version={current} canManageVersions={canManageVersions} canDownload={canDownload} onVersionUpdated={applyDesignation}/></div></Card>}
      <Tabs label={t("projectDetail.ifc_intelligence")} value={tab} onChange={setTab} items={tabs.map((item) => ({ value: item.id, label: <>{item.label}{item.advanced && <small className="text-muted-foreground">{t("ifcWorkspace.advanced_suffix")}</small>}</> }))} />
      {!ready(current) ? current.processingStatus === "FAILED" ? <ProcessingFailure code={current.parsingErrorCode} message={current.parsingErrorMessage} supportLogId={current.supportLogId} onRetry={current.parsingErrorRetryable === false || !canManageVersions ? undefined : () => void retryProcessing()}/> : <LoadingState label={t("ifcWorkspace.model_analysis_will_appear_here_when")}/> : loadingCore ? <LoadingState/> : <IFCTabErrorBoundary name={tab} onRetry={() => void loadCore()}>
        {tab === "overview" && <OverviewTab version={current}/>} {tab === "hierarchy" && (nodesError ? <ErrorState message={nodesError} onRetry={() => void loadCore()}/> : <HierarchyTab projectId={projectId} nodes={nodes} onViewElements={viewElements}/>)}
        {tab === "elements" && (elementsError ? <ErrorState message={elementsError} onRetry={() => void loadCore()}/> : <ElementsTab projectId={projectId} versionId={versionId} nodes={nodes} findings={findings} initialElementIds={affectedElementIds}/>)}
        {tab === "disciplines" && <DisciplinesTab elements={elements} summary={current.modelSummaryJson}/>} {tab === "properties" && <PropertiesQuantitiesTab elements={elements} total={elementTotal}/>} {tab === "georeferencing" && <GeoreferencingTab summary={current.modelSummaryJson}/>} {tab === "compare" && <CompareTab projectId={projectId} versions={versions} currentVersionId={versionId}/>} {tab === "findings" && <FindingsTab projectId={projectId} versionId={versionId} summary={current.modelSummaryJson} onViewElements={viewElements} canReview={canReviewFindings} canCreateIssue={canCreateIssues}/>} {tab === "suggestions" && <SuggestionsTab projectId={projectId} versionId={versionId} canReview={canReviewSuggestions} canApply={canApplySuggestions} onViewElements={viewElements}/>} {tab === "technical" && <TechnicalDataTab version={current} nodes={nodes} elements={elements}/>} 
      </IFCTabErrorBoundary>}
    </>}
  </div>;
};
