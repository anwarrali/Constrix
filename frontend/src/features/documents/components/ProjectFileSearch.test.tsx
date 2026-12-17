// @vitest-environment jsdom
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import "@testing-library/jest-dom/vitest";

const ragApi = { search: vi.fn() };
vi.mock("../../../services/api", () => ({ default: { rag: ragApi } }));
const openAuthedFile = vi.fn();
const downloadAuthedFile = vi.fn();
vi.mock("../../../hooks/useAuthedFile", () => ({ openAuthedFile, downloadAuthedFile }));
vi.mock("react-hot-toast", () => ({ default: { success: vi.fn(), error: vi.fn() } }));
const translate = (key: string) => key;
vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({ t: translate }),
}));

const { ProjectFileSearch } = await import("./ProjectFileSearch");

beforeEach(() => {
  vi.clearAllMocks();
  ragApi.search.mockResolvedValue({
    query: "rebar", semantic: true, tookMs: 120,
    results: [
      { sourceType: "DOCUMENT", documentId: "doc-1", title: "Structural specs", format: "PDF",
        score: 1.2, matchedTerms: ["rebar"], titleMatch: false, semantic: true,
        snippets: [{ page: 4, snippet: "Rebar spacing shall not exceed 200 mm" }] },
      { sourceType: "INGESTED_FILE", ingestedFileId: "file-9", title: "rebar-schedule.xlsx", format: "XLSX",
        score: 0.9, matchedTerms: ["rebar"], titleMatch: true, semantic: false, snippets: [] },
    ],
  });
});
afterEach(cleanup);

describe("Project-wide AI file search", () => {
  it("lists every file that mentions the term, with the page, and opens it there", async () => {
    render(<ProjectFileSearch projectId="project-1" />);
    await userEvent.type(screen.getByRole("textbox"), "rebar");
    await userEvent.click(screen.getByRole("button", { name: "fileSearch.search" }));

    await waitFor(() => expect(ragApi.search).toHaveBeenCalledWith(
      { projectId: "project-1", query: "rebar" }, expect.any(AbortSignal),
    ));
    expect(await screen.findByText("Structural specs")).toBeInTheDocument();
    expect(screen.getAllByRole("button").some((b) => b.textContent === "rebar-schedule.xlsx")).toBe(true);
    expect(screen.getByText("fileSearch.title_match")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "fileSearch.page" }));
    expect(openAuthedFile).toHaveBeenCalledWith("/documents/doc-1/download", "#page=4");

    await userEvent.click(screen.getAllByRole("button", { name: "fileSearch.download" })[1]);
    expect(downloadAuthedFile).toHaveBeenCalledWith(
      "/projects/project-1/files/file-9/download", "rebar-schedule.xlsx",
    );
  });

  it("says so when nothing matches", async () => {
    ragApi.search.mockResolvedValueOnce({ query: "zzz", semantic: true, tookMs: 5, results: [] });
    render(<ProjectFileSearch projectId="project-1" />);
    await userEvent.type(screen.getByRole("textbox"), "zzz{enter}");
    expect(await screen.findByText("fileSearch.none")).toBeInTheDocument();
  });
});
