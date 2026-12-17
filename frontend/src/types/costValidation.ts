export type CostValidationStatus = "pending" | "approved" | "rejected" | "needs_review";
export type CostRiskLevel = "low" | "medium" | "high" | "critical";

export interface CostValidation {
  id: string;
  projectId: string;
  materialName: string;
  quantity: number;
  unit?: string | null;
  location?: string | null;
  requestedCost: number;
  plannedAmount?: number | null;
  certifiedAmount?: number | null;
  costVariancePercentage?: number | null;
  riskLevel?: CostRiskLevel | null;
  status: CostValidationStatus;
  reviewNotes?: string | null;
  requestedById: string;
  reviewedById?: string | null;
  requestedBy?: { fullName?: string } | null;
  reviewedBy?: { fullName?: string } | null;
  createdAt: string;
  updatedAt: string;
}

export interface CostValidationCreate {
  projectId: string;
  materialName: string;
  quantity: number;
  unit?: string;
  location?: string;
  requestedCost: number;
  plannedAmount?: number;
}

export interface CostValidationReview {
  status: Exclude<CostValidationStatus, "pending">;
  reviewNotes?: string;
  certifiedAmount?: number;
}
