import { describe, expect, it } from "vitest";

import en from "./locales/en/translation.json";
import ar from "./locales/ar/translation.json";
import { SUPPORTED_LANGUAGES, directionOf } from "./index";

type Tree = { [key: string]: string | string[] | Tree };

const flatten = (tree: Tree, prefix = ""): Record<string, string> =>
  Object.entries(tree).reduce<Record<string, string>>((acc, [key, value]) => {
    const path = prefix ? `${prefix}.${key}` : key;
    if (typeof value === "string") acc[path] = value;
    else if (Array.isArray(value)) value.forEach((item, index) => { acc[`${path}.${index}`] = item; });
    else Object.assign(acc, flatten(value, path));
    return acc;
  }, {});

const english = flatten(en as Tree);
const arabic = flatten(ar as Tree);

const PLURAL_SUFFIX = /_(zero|one|two|few|many|other)$/;
const base = (key: string) => key.replace(PLURAL_SUFFIX, "");
const baseKeys = (catalogue: Record<string, string>) => new Set(Object.keys(catalogue).map(base));

const englishBases = baseKeys(english);
const arabicBases = baseKeys(arabic);

describe("language configuration", () => {
  it("declares the direction each language reads in", () => {
    expect(directionOf("en")).toBe("ltr");
    expect(directionOf("ar")).toBe("rtl");
  });

  it("falls back to left-to-right for an unknown language", () => {
    expect(directionOf("xx")).toBe("ltr");
  });

  it("offers exactly the two supported languages", () => {
    expect(SUPPORTED_LANGUAGES.map((item) => item.code)).toEqual(["en", "ar"]);
    expect(SUPPORTED_LANGUAGES.find((item) => item.code === "ar")?.nativeLabel).toBe("العربية");
  });
});

describe("translation catalogues", () => {
  it("has a non-trivial number of strings", () => {
    expect(Object.keys(english).length).toBeGreaterThan(250);
  });

  it("translates every English key into Arabic", () => {
    const missing = [...englishBases].filter((key) => !arabicBases.has(key));
    expect(missing, `missing Arabic keys: ${missing.join(", ")}`).toEqual([]);
  });

  it("has no Arabic key without an English counterpart", () => {
    const extra = [...arabicBases].filter((key) => !englishBases.has(key));
    expect(extra, `extra Arabic keys: ${extra.join(", ")}`).toEqual([]);
  });

  it("gives Arabic every plural form its grammar requires", () => {
    const required = ["zero", "one", "two", "few", "many", "other"];
    const pluralBases = new Set(
      Object.keys(arabic).filter((key) => PLURAL_SUFFIX.test(key)).map(base),
    );
    const incomplete = [...pluralBases].filter((key) =>
      required.some((form) => !(`${key}_${form}` in arabic)),
    );
    expect(incomplete, `incomplete Arabic plurals: ${incomplete.join(", ")}`).toEqual([]);
  });

  it("leaves no Arabic value empty", () => {
    const blank = Object.entries(arabic).filter(([, value]) => !value.trim());
    expect(blank.map(([key]) => key)).toEqual([]);
  });

  it("actually translates rather than copying the English string", () => {
    const identical = Object.keys(english).filter((key) => english[key] === arabic[key]);
    expect(identical.length).toBeLessThan(10);
  });

  it("keeps interpolation placeholders identical in both languages", () => {
    const placeholders = (value: string) =>
      (value.match(/\{\{\s*\w+\s*\}\}/g) || []).map((item) => item.replace(/\s/g, "")).sort();
    const NUMBER_IN_THE_WORD = /_(zero|one|two)$/;
    const mismatched = Object.keys(english).filter((key) => {
      const counterpartKey = [key, `${base(key)}_other`, base(key)].find((candidate) => arabic[candidate] !== undefined);
      if (counterpartKey === undefined) return false;
      const expected = placeholders(english[key]);
      const actual = placeholders(arabic[counterpartKey]);
      const countOptional = NUMBER_IN_THE_WORD.test(counterpartKey) && !actual.includes("{{count}}");
      const relevant = (items: string[]) => (countOptional ? items.filter((item) => item !== "{{count}}") : items);
      return relevant(expected).join() !== relevant(actual).join();
    });
    expect(mismatched, `placeholder mismatch: ${mismatched.join(", ")}`).toEqual([]);
  });

  it("prints the count in every Arabic plural form that cannot say it in the word", () => {
    const counted = new Set(
      Object.keys(english).filter((key) => english[key].includes("{{count}}")).map(base),
    );
    const missing = Object.keys(arabic).filter(
      (key) => /_(few|many|other)$/.test(key) && counted.has(base(key)) && !arabic[key].includes("{{count}}"),
    );
    expect(missing, `Arabic plural without {{count}}: ${missing.join(", ")}`).toEqual([]);
  });

  it("covers the surfaces the brief calls out", () => {
    for (const key of [
      "nav.tasks", "nav.issues", "nav.documents", "nav.siteReports",
      "common.save", "common.cancel", "common.status",
      "empty.noData", "empty.noProjects", "empty.noTasks",
      "auth.login", "auth.password",
      "roles.project_manager", "roles.consultant",
      "task.status.in_progress", "project.status.active",
      "issue.status.open", "designChange.status.approved",
      "errors.generic", "validation.required",
      "collaboration.counts.needsMyResponse",
    ]) {
      expect(english[key], `English missing ${key}`).toBeTruthy();
      expect(arabic[key], `Arabic missing ${key}`).toBeTruthy();
    }
  });

  it("localizes every AI insight message-key family the backend actually writes", () => {
    const families: Record<string, string[]> = {
      IFC_PROJECT_IDENTITY_MISSING: [],
      IFC_ASSET_TYPE_MISMATCH: ["projectType", "ifcAssetType"],
      IFC_MAJOR_REVISION_DRIFT: [],
    };
    for (const [family, params] of Object.entries(families)) {
      for (const part of ["title", "description", "reason", "recommendedAction"]) {
        const key = `aiInsight.${family}.${part}`;
        expect(english[key], `English missing ${key}`).toBeTruthy();
        expect(arabic[key], `Arabic missing ${key}`).toBeTruthy();
        expect(english[key]).not.toBe(arabic[key]);
        for (const param of params) {
          const placeholder = `{{${param}}}`;
          if (english[key].includes(placeholder)) {
            expect(arabic[key], `Arabic ${key} drops {{${param}}}`).toContain(placeholder);
          }
        }
      }
    }
  });

  it("uses construction terminology in Arabic rather than literal translation", () => {
    expect(arabic["nav.designChanges"]).toBe("التعديلات التصميمية");
    expect(arabic["roles.project_manager"]).toBe("مدير المشروع");
    expect(arabic["nav.siteReports"]).toBe("تقارير الموقع");
    expect(arabic["task.criticalPath"]).toBe("المسار الحرج");
    expect(arabic["nav.schedule"]).toContain("الجدول الزمني");
  });
});
