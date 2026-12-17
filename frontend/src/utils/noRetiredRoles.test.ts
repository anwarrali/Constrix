import { readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

const SOURCE = join(__dirname, "..");

const walk = (dir: string): string[] =>
  readdirSync(dir).flatMap((entry) => {
    const path = join(dir, entry);
    if (statSync(path).isDirectory()) return entry === "node_modules" ? [] : walk(path);
    return /\.tsx?$/.test(path) && !/\.test\.tsx?$/.test(path) ? [path] : [];
  });

const codeLines = (path: string) =>
  readFileSync(path, "utf-8")
    .replace(/\/\*[\s\S]*?\*\//g, (comment) => comment.replace(/[^\n]/g, " "))
    .split(/\r?\n/)
    .map((line, index) => ({ line, number: index + 1 }))
    .filter(({ line }) => !/^\s*\/\//.test(line));

const RETIRED = [
  /\.role\b(?!\w)/,
  /\broleOnProject\b/,
  /\bengineerAffiliation\b/,
  /\bUserRole\b/,
  /\b(isAdmin|isProjectManager|isEngineer|isOwner)\b/,
  /\bcheckPermission\b/,
];

describe("retired role model", () => {
  it("is not read anywhere in the interface", () => {
    const offenders: string[] = [];
    for (const file of walk(SOURCE)) {
      for (const { line, number } of codeLines(file)) {
        if (RETIRED.some((pattern) => pattern.test(line))) {
          offenders.push(`${file.slice(SOURCE.length + 1)}:${number}: ${line.trim()}`);
        }
      }
    }
    expect(offenders).toEqual([]);
  });
});
