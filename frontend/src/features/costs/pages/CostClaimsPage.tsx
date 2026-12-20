import { useCallback, useEffect, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import toast from "react-hot-toast";
import { Plus, Receipt } from "lucide-react";
import { PageHeader } from "../../../components/ui/PageHeader";
import { Card } from "../../../components/ui/Card";
import { Badge } from "../../../components/ui/Badge";
import { Button } from "../../../components/ui/Button";
import { Input } from "../../../components/ui/Input";
import { Loader } from "../../../components/ui/Loader";
import { EmptyState } from "../../../components/ui/EmptyState";
import { Modal, ModalActions } from "../../../components/ui/Modal";
import api from "../../../services/api";
import { useRole } from "../../../hooks/useRole";
import { useAuth } from "../../../hooks/useAuth";
import { useProjectWorkspace } from "../../projects/context/ProjectWorkspaceContext";
import { formatCurrency } from "../../../utils/helpers";
import { formatDate } from "../../../utils/date";
import type { CostValidation, CostValidationReview, CostRiskLevel } from "../../../types/costValidation";
import type { Project } from "../../../types/project";

const STATUS_VARIANT = { pending: "warning", needs_review: "info", approved: "success", rejected: "danger" } as const;
const RISK_VARIANT: Record<CostRiskLevel, "success" | "warning" | "danger" | "info"> = {
  low: "success", medium: "info", high: "warning", critical: "danger",
};

const errorText = (error: unknown, fallback: string) =>
  (error as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail?.toString?.() || fallback;

export const CostClaimsPage = () => {
  const { t, i18n } = useTranslation();
  const workspace = useProjectWorkspace();
  const projectId = workspace.projectId;
  const { hasCapability } = useRole();
  const canSubmit = hasCapability("cost_validation.submit") || hasCapability("project.edit");
  const canReview = hasCapability("cost_validation.review");
  const certifiedOnly = !canReview && !canSubmit && hasCapability("client_portal.view");
  const { user } = useAuth();
  const locale = i18n.language?.startsWith("ar") ? "ar" : "en";
  const money = (value?: number | null) => (value == null ? "—" : formatCurrency(Number(value), locale));

  const [claims, setClaims] = useState<CostValidation[]>([]);
  const [project, setProject] = useState<Project | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [formOpen, setFormOpen] = useState(false);
  const [form, setForm] = useState({ materialName: "", quantity: "", unit: "", location: "", requestedCost: "", plannedAmount: "" });
  const [reviewing, setReviewing] = useState<CostValidation | null>(null);
  const [review, setReview] = useState({ certifiedAmount: "", reviewNotes: "" });

  const load = useCallback(async () => {
    if (!projectId) return;
    setLoading(true);
    try {
      const [list, current] = await Promise.all([
        api.costValidations.byProject(projectId),
        api.projects.getById(projectId),
      ]);
      setClaims([...list].sort((a, b) => b.createdAt.localeCompare(a.createdAt)));
      setProject(current);
    } catch (error) {
      toast.error(errorText(error, t("costs.loadFailed")));
    } finally {
      setLoading(false);
    }
  }, [projectId, t]);
  useEffect(() => { void load(); }, [load]);

  const totals = useMemo(() => {
    const budget = Number(project?.budgetTotal || 0);
    const spent = Number(project?.budgetSpent || 0);
    const pending = claims.filter((c) => c.status === "pending" || c.status === "needs_review");
    return {
      budget, spent, remaining: budget - spent,
      pendingCount: pending.length,
      pendingAmount: pending.reduce((sum, c) => sum + Number(c.requestedCost || 0), 0),
    };
  }, [claims, project]);

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!projectId) return;
    setBusy(true);
    try {
      await api.costValidations.create({
        projectId,
        materialName: form.materialName.trim(),
        quantity: Number(form.quantity),
        unit: form.unit.trim() || undefined,
        location: form.location.trim() || undefined,
        requestedCost: Number(form.requestedCost),
        plannedAmount: form.plannedAmount ? Number(form.plannedAmount) : undefined,
      });
      toast.success(t("costs.submitted"));
      setFormOpen(false);
      setForm({ materialName: "", quantity: "", unit: "", location: "", requestedCost: "", plannedAmount: "" });
      await load();
    } catch (error) {
      toast.error(errorText(error, t("costs.submitFailed")));
    } finally {
      setBusy(false);
    }
  };

  const openReview = (claim: CostValidation) => {
    setReviewing(claim);
    setReview({
      certifiedAmount: String(claim.certifiedAmount ?? claim.requestedCost ?? ""),
      reviewNotes: claim.reviewNotes || "",
    });
  };

  const decide = async (status: CostValidationReview["status"]) => {
    if (!reviewing) return;
    setBusy(true);
    try {
      await api.costValidations.review(reviewing.id, {
        status,
        reviewNotes: review.reviewNotes.trim() || undefined,
        certifiedAmount: status === "approved" ? Number(review.certifiedAmount) : undefined,
      });
      toast.success(t(`costs.decided.${status}`));
      setReviewing(null);
      await load();
    } catch (error) {
      toast.error(errorText(error, t("costs.reviewFailed")));
    } finally {
      setBusy(false);
    }
  };

  const formValid = form.materialName.trim() && Number(form.quantity) > 0 && form.requestedCost !== "" && Number(form.requestedCost) >= 0
    && (form.plannedAmount === "" || Number(form.plannedAmount) > 0);
  const certifiedValid = review.certifiedAmount !== "" && Number(review.certifiedAmount) >= 0;

  if (!projectId) return <Card>{t("empty.selectProject")}</Card>;

  return (
    <div className="page-container space-y-5">
      <PageHeader
        context={workspace.project?.name}
        title={t("nav.costClaims")}
        description={t(certifiedOnly ? "costs.clientDescription" : "costs.description")}
        actions={canSubmit && <Button leftIcon={<Plus size={15} />} onClick={() => setFormOpen(true)}>{t("costs.newClaim")}</Button>}
      />

      <div className="metric-row sm:grid-cols-2 xl:grid-cols-4">
        <div className="metric bg-card px-4 py-3"><p className="metric-label">{t("costs.budget")}</p><p className="metric-value">{money(totals.budget)}</p></div>
        <div className="metric bg-card px-4 py-3"><p className="metric-label">{t("costs.certifiedSpent")}</p><p className="metric-value">{money(totals.spent)}</p></div>
        <div className="metric bg-card px-4 py-3"><p className="metric-label">{t("costs.remaining")}</p><p className={`metric-value ${totals.remaining < 0 ? "text-state-overdue" : ""}`}>{money(totals.remaining)}</p></div>
        {!certifiedOnly && <div className="metric bg-card px-4 py-3"><p className="metric-label">{t("costs.awaitingReview")}</p><p className="metric-value">{totals.pendingCount}</p><p className="text-xs text-muted-foreground">{money(totals.pendingAmount)}</p></div>}
      </div>

      {loading ? <Loader /> : !claims.length ? (
        <Card><EmptyState icon={Receipt} title={t("costs.emptyTitle")} description={t("costs.emptyHint")}
          action={canSubmit && <Button leftIcon={<Plus size={15} />} onClick={() => setFormOpen(true)}>{t("costs.newClaim")}</Button>} /></Card>
      ) : (
        <Card className="overflow-x-auto p-0">
          <table className="w-full min-w-[820px] text-sm">
            <thead className="border-b bg-muted/40 text-xs text-muted-foreground">
              <tr>
                <th className="px-3 py-2 text-start font-medium">{t("costs.item")}</th>
                <th className="px-3 py-2 text-end font-medium">{t("costs.requested")}</th>
                <th className="px-3 py-2 text-end font-medium">{t("costs.planned")}</th>
                <th className="px-3 py-2 text-end font-medium">{t("costs.certified")}</th>
                <th className="px-3 py-2 text-end font-medium">{t("costs.variance")}</th>
                <th className="px-3 py-2 text-start font-medium">{t("costs.risk")}</th>
                <th className="px-3 py-2 text-start font-medium">{t("costs.status")}</th>
                <th className="px-3 py-2" />
              </tr>
            </thead>
            <tbody>
              {claims.map((claim) => (
                <tr key={claim.id} className="border-b last:border-0 align-top">
                  <td className="px-3 py-2">
                    <p className="font-medium">{claim.materialName}</p>
                    <p className="text-xs text-muted-foreground">
                      {Number(claim.quantity).toLocaleString(locale)} {claim.unit || ""}{claim.location ? ` · ${claim.location}` : ""} · {formatDate(claim.createdAt)}
                    </p>
                    {claim.reviewNotes && <p className="mt-1 text-xs text-muted-foreground">{t("costs.notes")}: {claim.reviewNotes}</p>}
                  </td>
                  <td className="px-3 py-2 text-end tabular-nums">{money(claim.requestedCost)}</td>
                  <td className="px-3 py-2 text-end tabular-nums">{money(claim.plannedAmount)}</td>
                  <td className="px-3 py-2 text-end tabular-nums">{money(claim.certifiedAmount)}</td>
                  <td className="px-3 py-2 text-end tabular-nums" dir="ltr">
                    {claim.costVariancePercentage == null ? "—" : `${Number(claim.costVariancePercentage) > 0 ? "+" : ""}${Number(claim.costVariancePercentage).toFixed(1)}%`}
                  </td>
                  <td className="px-3 py-2">{claim.riskLevel ? <Badge variant={RISK_VARIANT[claim.riskLevel]}>{t(`costs.riskLevel.${claim.riskLevel}`)}</Badge> : "—"}</td>
                  <td className="px-3 py-2"><Badge variant={STATUS_VARIANT[claim.status]}>{t(`costs.statusLabel.${claim.status}`)}</Badge></td>
                  <td className="px-3 py-2 text-end">
                    {canReview && claim.requestedById !== user?.id && <Button size="sm" variant="outline" onClick={() => openReview(claim)}>
                      {claim.status === "pending" || claim.status === "needs_review" ? t("costs.review") : t("costs.reReview")}
                    </Button>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}

      <Modal isOpen={formOpen} onClose={() => setFormOpen(false)} title={t("costs.newClaim")}>
        <form className="space-y-3" onSubmit={submit}>
          <Input id="cost-material" label={t("costs.item")} value={form.materialName} onChange={(e) => setForm({ ...form, materialName: e.target.value })} required maxLength={200} />
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <Input id="cost-quantity" label={t("costs.quantity")} type="number" min="0" step="any" value={form.quantity} onChange={(e) => setForm({ ...form, quantity: e.target.value })} required />
            <Input id="cost-unit" label={t("costs.unit")} value={form.unit} onChange={(e) => setForm({ ...form, unit: e.target.value })} maxLength={30} />
          </div>
          <Input id="cost-location" label={t("costs.location")} value={form.location} onChange={(e) => setForm({ ...form, location: e.target.value })} maxLength={255} />
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <Input id="cost-requested" label={t("costs.requested")} type="number" min="0" step="any" value={form.requestedCost} onChange={(e) => setForm({ ...form, requestedCost: e.target.value })} required />
            <Input id="cost-planned" label={t("costs.plannedOptional")} type="number" min="0" step="any" value={form.plannedAmount} onChange={(e) => setForm({ ...form, plannedAmount: e.target.value })} />
          </div>
          <p className="text-xs text-muted-foreground">{t("costs.plannedHint")}</p>
          <ModalActions>
            <Button type="button" variant="outline" onClick={() => setFormOpen(false)}>{t("common.cancel")}</Button>
            <Button type="submit" disabled={!formValid || busy}>{t("costs.submit")}</Button>
          </ModalActions>
        </form>
      </Modal>

      <Modal isOpen={!!reviewing} onClose={() => setReviewing(null)} title={reviewing ? `${t("costs.review")}: ${reviewing.materialName}` : ""}>
        {reviewing && <div className="space-y-3">
          <p className="text-sm text-muted-foreground">
            {t("costs.requested")}: {money(reviewing.requestedCost)}{reviewing.plannedAmount ? ` · ${t("costs.planned")}: ${money(reviewing.plannedAmount)}` : ""}
          </p>
          <Input id="cost-certified" label={t("costs.certifiedAmount")} type="number" min="0" step="any" value={review.certifiedAmount} onChange={(e) => setReview({ ...review, certifiedAmount: e.target.value })} />
          <Input id="cost-notes" label={t("costs.notes")} value={review.reviewNotes} onChange={(e) => setReview({ ...review, reviewNotes: e.target.value })} maxLength={4000} />
          {reviewing.status === "approved" && <p className="text-xs text-muted-foreground">{t("costs.reReviewHint")}</p>}
          <ModalActions>
            <Button type="button" variant="outline" disabled={busy} onClick={() => void decide("needs_review")}>{t("costs.askInfo")}</Button>
            <Button type="button" variant="outline" disabled={busy} onClick={() => void decide("rejected")}>{t("costs.reject")}</Button>
            <Button type="button" disabled={busy || !certifiedValid} onClick={() => void decide("approved")}>{t("costs.certify")}</Button>
          </ModalActions>
        </div>}
      </Modal>
    </div>
  );
};
