// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import "@testing-library/jest-dom/vitest";

import type { Document } from "../../../types/document";

const ragApi = {
  getStatus: vi.fn(),
  indexDocument: vi.fn(),
  query: vi.fn(),
};
vi.mock("../../../services/api", () => ({ default: { rag: ragApi } }));
vi.mock("../../../components/shared/CommunicationActions", () => ({
  CommunicationActions: () => null,
}));
vi.mock("./DocumentPartySharing", () => ({ DocumentPartySharing: () => null }));
const openAuthedFile = vi.fn();
vi.mock("../../../hooks/useAuthedFile", () => ({ openAuthedFile }));
vi.mock("react-hot-toast", () => ({ default: { success: vi.fn(), error: vi.fn() } }));
const translate = (key: string) => key;
vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({ t: translate }),
}));

const { DocumentList } = await import("./DocumentList");

const document = (overrides: Partial<Document>): Document => ({
  id: "doc-1", projectId: "project-1", uploadedById: "user-1",
  title: "Document", documentType: "other", downloadUrl: "/download",
  version: 1, createdAt: "2026-01-01T00:00:00Z", updatedAt: "2026-01-01T00:00:00Z",
  ...overrides,
});

beforeEach(() => {
  vi.clearAllMocks();
  ragApi.getStatus.mockResolvedValue({
    documentId: "doc-1", status: "READY", pageCount: 4, chunkCount: 8,
    indexedAt: "2026-01-01T00:00:00Z", error: null,
  });
});

afterEach(cleanup);

describe("Document AI format support", () => {
  it("offers Ask AI for PDF and XLSX, but not unsupported DOCX", async () => {
    const onAskAI = vi.fn();
    render(<DocumentList documents={[
      document({ id: "pdf", title: "spec.pdf", detectedFormat: "PDF" }),
      document({ id: "xlsx", title: "boq.xlsx", detectedFormat: "XLSX" }),
      document({ id: "docx", title: "notes.docx", detectedFormat: "DOCX" }),
    ]} isLoading={false} onAskAI={onAskAI} />);

    const buttons = screen.getAllByRole("button", { name: "documentList.ask_ai" });
    expect(buttons).toHaveLength(2);
    await userEvent.click(buttons[1]);
    expect(onAskAI).toHaveBeenCalledWith(expect.objectContaining({ id: "xlsx" }));
  });
});
