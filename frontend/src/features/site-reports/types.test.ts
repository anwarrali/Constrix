import { describe, expect, it } from "vitest";

import {
  canConfigureCompanySiteReportTemplate,
  type SiteReportTemplate,
} from "./types";


const template = (companyId: string | null, projectId: string | null = null): SiteReportTemplate => ({
  companyId,
  projectId,
  name: companyId ? "Company report" : "Constrix Site Report",
  language: "en",
  version: 1,
  isActive: true,
  fields: [],
});


describe("site report template scope", () => {
  it("keeps company template controls available to an authorized company user", () => {
    expect(canConfigureCompanySiteReportTemplate(true, template("company-1"))).toBe(true);
  });

  it("offers template controls for an authorized independent-project administrator", () => {
    expect(canConfigureCompanySiteReportTemplate(true, template(null, "project-1"))).toBe(true);
  });

  it("does not expose template controls without the effective permission", () => {
    expect(canConfigureCompanySiteReportTemplate(false, template("company-1"))).toBe(false);
  });
});
