// @vitest-environment jsdom
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { VoiceCommand } from "../../../types/voice";

const navigate = vi.fn();
const voiceApi = {
  history: vi.fn(),
  saveUpdate: vi.fn(),
  createSiteReportDraft: vi.fn(),
};

vi.mock("../../../services/api", () => ({ default: { voice: voiceApi } }));
vi.mock("react-router-dom", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-router-dom")>()),
  useNavigate: () => navigate,
}));
vi.mock("react-hot-toast", () => ({ default: { success: vi.fn(), error: vi.fn() } }));
vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({ t: (key: string) => key }),
}));

const update = (overrides: Partial<VoiceCommand> = {}): VoiceCommand => ({
  id: "voice-1", projectId: "project-1", userId: "user-1",
  user: { id: "user-1", fullName: "Site Engineer" },
  rawTranscript: "Second floor reinforcement finished",
  normalizedTranscript: "Second floor reinforcement finished",
  status: "COMPLETED", rowVersion: 2, isSavedUpdate: false,
  actionDrafts: [], clarifications: [], createdAt: "2026-11-11T08:00:00Z",
  ...overrides,
});

const { VoiceUpdatesHistory } = await import("./VoiceUpdatesHistory");

describe("Voice Updates history", () => {
  beforeEach(() => {
    voiceApi.history.mockReset(); voiceApi.saveUpdate.mockReset();
    voiceApi.createSiteReportDraft.mockReset(); navigate.mockReset();
    voiceApi.history.mockResolvedValue({ items: [update()], page: 1, pageSize: 50, total: 1 });
  });
  afterEach(() => cleanup());

  it("shows durable author, transcript, and processing state", async () => {
    render(<VoiceUpdatesHistory projectId="project-1" />);
    expect(await screen.findByText("Site Engineer")).toBeTruthy();
    expect(screen.getByText("Second floor reinforcement finished")).toBeTruthy();
    expect(voiceApi.history).toHaveBeenCalledWith("project-1");
  });

  it("saves a corrected transcript with optimistic row versioning", async () => {
    const user = userEvent.setup();
    voiceApi.saveUpdate.mockResolvedValue(update({
      normalizedTranscript: "First floor reinforcement finished",
      rowVersion: 3, isSavedUpdate: true, updateCategory: "PROGRESS_UPDATE",
    }));
    render(<VoiceUpdatesHistory projectId="project-1" />);
    await user.click(await screen.findByRole("button", { name: "voiceUpdates.review" }));
    const transcript = screen.getByRole("textbox", { name: "voiceUpdates.transcript" });
    await user.clear(transcript); await user.type(transcript, "First floor reinforcement finished");
    await user.selectOptions(screen.getByRole("combobox", { name: "voiceUpdates.category" }), "PROGRESS_UPDATE");
    await user.click(screen.getByRole("button", { name: "voiceUpdates.save" }));

    await waitFor(() => expect(voiceApi.saveUpdate).toHaveBeenCalledWith("voice-1", {
      transcript: "First floor reinforcement finished", category: "PROGRESS_UPDATE", rowVersion: 2,
    }));
  });

  it("opens the normal Site Reports route after idempotent draft creation", async () => {
    const user = userEvent.setup();
    voiceApi.history.mockResolvedValue({ items: [update({ isSavedUpdate: true, providerMetadata: { offeredActions: ["CREATE_SITE_REPORT_DRAFT"] } })], page: 1, pageSize: 50, total: 1 });
    voiceApi.createSiteReportDraft.mockResolvedValue({ id: "report-1", projectId: "project-1" });
    render(<VoiceUpdatesHistory projectId="project-1" />);
    await user.click(await screen.findByRole("button", { name: "voiceUpdates.createReport" }));
    await waitFor(() => expect(voiceApi.createSiteReportDraft).toHaveBeenCalledTimes(1));
    expect(navigate).toHaveBeenCalledWith("/projects/project-1/site-reports?reportId=report-1&edit=1");
  });
});
