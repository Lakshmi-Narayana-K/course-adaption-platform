import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";

import type { CourseVersion } from "../api/types";
import { DocumentViewer } from "./DocumentViewer";

const renderAsync = vi.fn(async (_blob: Blob, container: HTMLElement) => {
  container.innerHTML = "<p>Rendered Word content</p>";
});
vi.mock("docx-preview", () => ({ renderAsync: (...args: Parameters<typeof renderAsync>) => renderAsync(...args) }));

const author = { id: 1, username: "csi", full_name: "Priya Sharma", email: "", role: "csi_member" as const };

function version(label: string, overrides: Partial<CourseVersion> = {}): CourseVersion {
  return {
    id: label,
    course: "c1",
    course_code: "PY101",
    rollout: "r1",
    university_code: "AUR",
    version_number: Number(label.slice(1)),
    label,
    is_base: false,
    artifact_url: "",
    artifact_file_url: `/api/v1/versions/${label}/document/`,
    artifact_original_name: `PY101-${label}.docx`,
    notes: `Notes for ${label}`,
    created_by: author,
    created_at: "2026-12-01T10:00:00Z",
    review_status: "approved",
    review_status_display: "Approved",
    reviewed_by: null,
    reviewed_at: null,
    review_note: "",
    ...overrides,
  };
}

const versions = [
  version("v2"),
  version("v1", { artifact_file_url: "", artifact_original_name: "", artifact_url: "https://docs.google.com/document/d/doc1/edit" }),
];

describe("DocumentViewer", () => {
  beforeEach(() => {
    renderAsync.mockClear();
    vi.stubGlobal("fetch", vi.fn(async () => new Response(new Blob(["docx"]), { status: 200 })));
  });

  afterEach(() => vi.unstubAllGlobals());

  it("renders a Word document fetched with the session", async () => {
    render(<DocumentViewer versions={versions} openId="v2" onClose={vi.fn()} />);
    expect(await screen.findByText("Rendered Word content")).toBeInTheDocument();
    expect(fetch).toHaveBeenCalledWith("/api/v1/versions/v2/document/", expect.anything());
    expect(screen.getByRole("button", { name: /Download/ })).toBeInTheDocument();
    expect(screen.getByText("What changed: Notes for v2")).toBeInTheDocument();
  });

  it("embeds Google Docs through their preview URL", () => {
    render(<DocumentViewer versions={versions} openId="v1" onClose={vi.fn()} />);
    expect(screen.getByTitle("Google document AUR v1")).toHaveAttribute("src", "https://docs.google.com/document/d/doc1/preview");
    expect(screen.getByRole("link", { name: /Open in Google/ })).toHaveAttribute("href", versions[1].artifact_url);
  });

  it("compares two versions side by side", async () => {
    render(<DocumentViewer versions={versions} openId="v2" initialCompareId="v1" onClose={vi.fn()} />);
    const left = within(screen.getByRole("region", { name: "Document AUR v2" }));
    const right = within(screen.getByRole("region", { name: "Document AUR v1" }));
    expect(await left.findByText("Rendered Word content")).toBeInTheDocument();
    expect(right.getByTitle("Google document AUR v1")).toBeInTheDocument();

    fireEvent.change(screen.getByRole("combobox", { name: "Compare with" }), { target: { value: "" } });
    await waitFor(() => expect(screen.queryByRole("region", { name: "Document AUR v1" })).not.toBeInTheDocument());
  });

  it("shows an error when the file is out of scope", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response("", { status: 404 })));
    render(<DocumentViewer versions={versions} openId="v2" onClose={vi.fn()} />);
    expect(await screen.findByText("This file is not available to you.")).toBeInTheDocument();
  });

  it("closes on Escape", () => {
    const onClose = vi.fn();
    render(<DocumentViewer versions={versions} openId="v2" onClose={onClose} />);
    fireEvent.keyDown(window, { key: "Escape" });
    expect(onClose).toHaveBeenCalled();
  });
});
