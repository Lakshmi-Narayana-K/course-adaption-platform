import { fireEvent, render, screen, within } from "@testing-library/react";

import type { CourseVersion } from "../api/types";
import { VersionBadge, VersionTimeline } from "./VersionTimeline";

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
    artifact_url: `https://docs.google.com/document/d/${label}/edit`,
    artifact_file_url: "",
    artifact_original_name: "",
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

describe("VersionTimeline", () => {
  const versions = [version("v3"), version("v2"), version("v1", { id: "base", rollout: null, is_base: true })];

  it("shows the current version and folds older ones away", () => {
    render(<VersionTimeline versions={versions} onView={vi.fn()} />);
    expect(screen.getByText("Current")).toBeInTheDocument();
    expect(screen.getByText("Notes for v3")).toBeInTheDocument();
    expect(screen.queryByRole("list", { name: "Older versions" })).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Show 2 older versions" }));
    const older = within(screen.getByRole("list", { name: "Older versions" }));
    expect(older.getByText("AUR v2")).toBeInTheDocument();
    expect(older.getByText("Base v1")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Hide older versions" })).toHaveAttribute("aria-expanded", "true");
  });

  it("expands an older version to its details", () => {
    render(<VersionTimeline versions={versions} onView={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "Show 2 older versions" }));
    expect(screen.queryByText("Notes for v2")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /^AUR v2/ }));
    expect(screen.getByText("Notes for v2")).toBeInTheDocument();
  });

  it("opens the chosen version's document", () => {
    const onView = vi.fn();
    render(<VersionTimeline versions={versions} onView={onView} />);
    fireEvent.click(screen.getByRole("button", { name: "View document" }));
    expect(onView).toHaveBeenCalledWith(versions[0]);
  });

  it("keeps Current on the approved base while a newer upload waits for the CSI Head", () => {
    const bases = [
      version("v2", { id: "b2", rollout: null, is_base: true, review_status: "awaiting_csi_head" }),
      version("v1", { id: "b1", rollout: null, is_base: true }),
    ];
    render(<VersionTimeline versions={bases} onView={vi.fn()} />);
    expect(screen.getByText("Awaiting CSI Head approval")).toBeInTheDocument();
    const current = screen.getByText("Current").parentElement as HTMLElement;
    expect(within(current).getByText("Base v1")).toBeInTheDocument();
  });

  it("shows why the CSI Head sent a base version back", () => {
    const bases = [
      version("v2", { id: "b2", rollout: null, is_base: true, review_status: "changes_requested", review_note: "Add pytest" }),
      version("v1", { id: "b1", rollout: null, is_base: true }),
    ];
    render(<VersionTimeline versions={bases} onView={vi.fn()} />);
    expect(screen.getByText("Changes requested by CSI Head")).toBeInTheDocument();
    expect(screen.getByText("Add pytest")).toBeInTheDocument();
  });

  it("renders an empty state without versions", () => {
    render(<VersionTimeline versions={[]} emptyText="No base version uploaded yet." onView={vi.fn()} />);
    expect(screen.getByText("No base version uploaded yet.")).toBeInTheDocument();
  });
});

describe("VersionBadge", () => {
  it("previews the version on hover", () => {
    render(<VersionBadge version={{ id: "b", label: "v1", is_base: true, created_at: "2026-12-01T10:00:00Z" }} />);
    expect(screen.getByText("Base v1")).toBeInTheDocument();
    fireEvent.mouseEnter(screen.getByText("Base v1"));
    expect(screen.getByRole("tooltip")).toHaveTextContent("NIAT base curriculum");
  });
});
