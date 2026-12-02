export type SiteReportTemplateFieldType = "text" | "multiline" | "date" | "number" | "select";
export type SiteReportTemplateLanguage = "ar" | "en";

export interface SiteReportTemplateField {
  key: string;
  labelEn: string;
  labelAr: string;
  fieldType: SiteReportTemplateFieldType;
  required: boolean;
  order: number;
  options: string[];
}

export interface SiteReportTemplate {
  id?: string;
  /** Null means the built-in Constrix template for an independent project. */
  companyId: string | null;
  /** Set for an administrator-managed template scoped to an independent project. */
  projectId?: string | null;
  name: string;
  /** Administrator-selected language frozen into every report snapshot. */
  language: SiteReportTemplateLanguage;
  version: number;
  isActive: boolean;
  fields: SiteReportTemplateField[];
  docxFilename?: string;
  docxPlaceholders?: string[];
}

export const canConfigureCompanySiteReportTemplate = (
  hasTemplateManagementPermission: boolean,
  template: SiteReportTemplate | null,
) => hasTemplateManagementPermission && Boolean(template?.companyId || template?.projectId);
