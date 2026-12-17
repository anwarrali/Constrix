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
  companyId: string | null;
  projectId?: string | null;
  name: string;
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
