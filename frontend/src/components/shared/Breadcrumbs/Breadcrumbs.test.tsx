// @vitest-environment jsdom

import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import "@testing-library/jest-dom/vitest";

const location = { pathname: "/" };
vi.mock("react-router-dom", () => ({
  useLocation: () => location,
  Link: ({ children, to }: { children: React.ReactNode; to: string }) => (
    <a href={to}>{children}</a>
  ),
}));

const PROJECT = "3563ff46-fb97-47b7-a5ae-2eeb8bafbe34";
const workspace = {
  isProjectWorkspace: true,
  projectId: PROJECT as string | undefined,
  project: { name: "Residential Complex C" },
  portfolioPath: "/projects",
  path: (module: string) => `/projects/${PROJECT}/${module || "dashboard"}`,
};
vi.mock("../../../features/projects/context/ProjectWorkspaceContext", () => ({
  useProjectWorkspace: () => workspace,
}));

const translate = (key: string) => key;
vi.mock("react-i18next", () => ({ useTranslation: () => ({ t: translate }) }));

const { Breadcrumbs } = await import("./Breadcrumbs");

const at = (pathname: string) => {
  location.pathname = pathname;
  render(<Breadcrumbs />);
  const nav = screen.getByRole("navigation");
  return nav.textContent?.trim() ?? "";
};

afterEach(() => {
  cleanup();
  workspace.projectId = PROJECT;
  workspace.isProjectWorkspace = true;
});

describe("Breadcrumbs", () => {
  it("names a module longer than the fallback", () => {
    expect(at(`/projects/${PROJECT}/site-visits`)).toContain("nav.siteVisits");
  });

  it("names a module shorter than the fallback", () => {
    const trail = at(`/projects/${PROJECT}/tasks`);
    expect(trail).toContain("nav.tasks");
    expect(trail).not.toContain("nav.projectOverview");
  });

  it("names a module exactly the fallback's length", () => {
    expect(at(`/projects/${PROJECT}/milestones`)).toContain("nav.milestones");
  });

  it("still names the dashboard on the dashboard", () => {
    expect(at(`/projects/${PROJECT}/dashboard`)).toContain("nav.projectOverview");
  });

  it("falls back to the dashboard at the workspace root", () => {
    expect(at(`/projects/${PROJECT}`)).toContain("nav.projectOverview");
  });

  it("shows the record id on a deep link", () => {
    expect(at(`/projects/${PROJECT}/tasks/abcd1234-5678`)).toContain("abcd1234-567");
  });

  it("survives a retired role-prefixed URL", () => {
    expect(at(`/project-manager/projects/${PROJECT}/site-reports`))
      .toContain("nav.siteReports");
  });

  it("renders an unmapped module by its own name rather than a wrong one", () => {
    expect(at(`/projects/${PROJECT}/something-new`)).toContain("something new");
  });

  it("names the portfolio page outside a project workspace", () => {
    workspace.isProjectWorkspace = false;
    workspace.projectId = undefined;
    expect(at("/projects")).toBe("nav.projects");
  });

  it("renders nothing for a portfolio page it does not know", () => {
    workspace.isProjectWorkspace = false;
    workspace.projectId = undefined;
    location.pathname = "/somewhere/unlisted";
    const { container } = render(<Breadcrumbs />);
    expect(container).toBeEmptyDOMElement();
  });
});
