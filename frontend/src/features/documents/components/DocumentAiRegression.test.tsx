// @vitest-environment jsdom
import { cleanup, render, screen, waitFor } from "@testing-library/react";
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
const { DocumentAssistant } = await import("./DocumentAssistant");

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

  it("shows worksheet and cell-range provenance and opens the workbook source", async () => {
    ragApi.query.mockResolvedValue({
      answer: "Foundations cost EUR 120000 [1].", found: true,
      outcome: "SUPPORTED_EXCERPTS", verified: false, chunksUsed: 1,
      citations: [{
        sourceType: "DOCUMENT", documentId: "doc-1", ingestedFileId: null,
        title: "boq.xlsx", page: 2, snippet: "Item=Foundations; Cost=120000",
        sheet: "BOQ", cellRange: "A2:F2",
      }],
    });
    render(<DocumentAssistant
      document={document({ title: "boq.xlsx", detectedFormat: "XLSX" })}
      projectId="project-1"
      isOpen={true}
      onClose={vi.fn()}
    />);
    await waitFor(() => expect(ragApi.getStatus).toHaveBeenCalled());
    const question = await screen.findByLabelText("documentAssistant.question_label");
    await waitFor(() => expect(question).toBeEnabled());
    await userEvent.type(question, "What is the foundations cost?");
    await userEvent.click(screen.getByRole("button", { name: "documentAssistant.ask" }));
    expect(await screen.findByText("BOQ · A2:F2")).toBeInTheDocument();
    await userEvent.click(screen.getByText("BOQ · A2:F2").closest("button")!);
    expect(openAuthedFile).toHaveBeenCalledWith("/documents/doc-1/download", undefined);
  });

  it("queries every authorized indexed source when no document is selected", async () => {
    ragApi.query.mockResolvedValue({
      answer: "The specification requires 35 MPa concrete.", found: true,
      outcome: "SUPPORTED", verified: true, chunksUsed: 1,
      citations: [{
        sourceType: "DOCUMENT", documentId: "doc-2", ingestedFileId: null,
        title: "Structural specification.pdf", page: 14, snippet: "Concrete: 35 MPa",
      }],
    });
    render(<DocumentAssistant document={null} projectId="project-1" isOpen onClose={vi.fn()} />);
    const question = screen.getByLabelText("documentAssistant.question_label");
    expect(question).toBeEnabled();
    await userEvent.type(question, "What concrete strength is required?");
    await userEvent.click(screen.getByRole("button", { name: "documentAssistant.ask" }));
    await waitFor(() => expect(ragApi.query).toHaveBeenCalledWith({
      projectId: "project-1",
      query: "What concrete strength is required?",
      documentId: undefined,
    }));
    await userEvent.click(await screen.findByRole("button", { name: /Structural specification\.pdf/ }));
    expect(openAuthedFile).toHaveBeenCalledWith("/documents/doc-2/download", "#page=14");
    expect(ragApi.getStatus).not.toHaveBeenCalled();
  });
});
