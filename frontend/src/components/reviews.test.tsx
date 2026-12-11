import { fireEvent, render, screen, waitFor, waitForElementToBeRemoved } from "@testing-library/react";
import { vi } from "vitest";

import { api } from "../api/client";
import type { RequestRound, Term } from "../api/types";
import { RequestBanner } from "./RequestBanner";
import { SemesterPicker } from "./SemesterPicker";
import { SidePanelToggle, useSidePanel } from "./SidePanelLayout";

const head = { id: 1, username: "head", full_name: "Anitha Reddy", email: "", role: "csi_admin" as const };
const dean = { id: 2, username: "dean", full_name: "Suresh Kumar", email: "", role: "university_admin" as const };

function round(overrides: Partial<RequestRound>): RequestRound {
  return {
    id: "r1",
    requested_by: "university",
    about: "document",
    requested_by_user: dean,
    requested_at: "2026-12-08T10:00:00Z",
    reason: "Swap AWS for Azure",
    version: "Base v1",
    state: "open",
    addressed_at: null,
    addressed_version: null,
    edits: [],
    ...overrides,
  };
}

const props = { rolloutId: "ro1", canMarkEdits: false, canAddEdits: false, onChanged: () => Promise.resolve() };
const edit = (id: string, description: string, done: boolean | null, added_later = false) => ({ id, description, added_later, done, done_at: null, done_by: null });

describe("RequestBanner", () => {
  it("pins the open request above everything with who asked and on which version", () => {
    render(<RequestBanner {...props} rounds={[round({}), round({ id: "r0", requested_by: "csi_head", requested_by_user: head, reason: "Add a lab", state: "addressed" })]} universityCode="MRU" internal editSla={{ status: "breached", due_at: "2026-12-10T10:00:00Z", remaining_seconds: -10 }} />);
    expect(screen.getByRole("heading", { name: "MRU requested edits" })).toBeInTheDocument();
    expect(screen.getByText("Swap AWS for Azure")).toBeInTheDocument();
    expect(screen.getByText(/on Base v1/)).toBeInTheDocument();
    expect(screen.getByText("SLA: Breached")).toBeInTheDocument();
    expect(screen.queryByText("Add a lab")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Earlier requests (1)" }));
    expect(screen.getByText("Add a lab")).toBeInTheDocument();
  });

  it("speaks to the university in the first person", () => {
    render(<RequestBanner {...props} rounds={[round({})]} universityCode="MRU" internal={false} editSla={null} />);
    expect(screen.getByRole("heading", { name: "You requested edits" })).toBeInTheDocument();
    expect(screen.getByText(/CSI is revising the document/)).toBeInTheDocument();
  });

  it("folds addressed rounds away when nothing is open", () => {
    render(<RequestBanner {...props} rounds={[round({ state: "addressed", addressed_version: "v2" })]} universityCode="MRU" internal editSla={null} />);
    expect(screen.queryByRole("region", { name: "Requested changes" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Past requests (1)" })).toBeInTheDocument();
  });

  it("lets CSI tick each requested edit", async () => {
    const post = vi.spyOn(api, "post").mockResolvedValue({});
    const onChanged = vi.fn().mockResolvedValue(undefined);
    const edits = [edit("e1", "Shorter labs", false), edit("e2", "Add a capstone", true, true)];
    render(<RequestBanner {...props} canMarkEdits onChanged={onChanged} rounds={[round({ edits })]} universityCode="MRU" internal editSla={null} />);
    expect(screen.getByRole("heading", { name: "MRU requested 2 edits" })).toBeInTheDocument();
    expect(screen.getByText("1 of 2 done")).toBeInTheDocument();
    expect(screen.getByText("Added later")).toBeInTheDocument();
    fireEvent.click(screen.getByLabelText("Mark edit 1 done"));
    await waitFor(() => expect(post).toHaveBeenCalledWith("/rollouts/ro1/edits/e1/", { done: true }));
    expect(onChanged).toHaveBeenCalled();
    post.mockRestore();
  });

  it("shows the university which edits were addressed once the revision arrives", () => {
    const edits = [edit("e1", "Shorter labs", true), edit("e2", "Add a capstone", false)];
    render(<RequestBanner {...props} rounds={[round({ edits, state: "addressed", addressed_version: "v2" })]} universityCode="MRU" internal={false} editSla={null} />);
    fireEvent.click(screen.getByRole("button", { name: "Past requests (1)" }));
    expect(screen.getByText(/1 of 2 addressed/)).toBeInTheDocument();
    expect(screen.getByText("Not addressed")).toBeInTheDocument();
  });

  it("lets the university add more edits to its open request", async () => {
    const post = vi.spyOn(api, "post").mockResolvedValue({});
    render(<RequestBanner {...props} canAddEdits rounds={[round({ edits: [edit("e1", "Shorter labs", null)] })]} universityCode="MRU" internal={false} editSla={null} />);
    fireEvent.click(screen.getByRole("button", { name: "Add more edits" }));
    fireEvent.change(screen.getByLabelText("Edit 1"), { target: { value: "Add a capstone" } });
    fireEvent.click(screen.getByRole("button", { name: "Add another edit" }));
    fireEvent.change(screen.getByLabelText("Edit 2"), { target: { value: "Week 3 quiz" } });
    fireEvent.click(screen.getByRole("button", { name: "Add edits" }));
    await waitFor(() => expect(post).toHaveBeenCalledWith("/rollouts/ro1/edits/", { edits: ["Add a capstone", "Week 3 quiz"] }));
    post.mockRestore();
  });

  it("renders nothing without requests", () => {
    const { container } = render(<RequestBanner {...props} rounds={[]} universityCode="MRU" internal editSla={null} />);
    expect(container).toBeEmptyDOMElement();
  });
});

const semesters: Term[] = [
  { id: "t1", program: "p", code: "2026-ODD", name: "Odd Semester 2026", start_date: "2026-07-01", end_date: "2026-11-30" },
  { id: "t2", program: "p", code: "2027-EVEN", name: "Even Semester 2027", start_date: "2027-01-05", end_date: "2027-05-30" },
];

describe("SemesterPicker", () => {
  it("filters the shared semesters word by word as you type", async () => {
    render(<SemesterPicker semesters={semesters} value="t1" onChange={vi.fn()} onCreated={vi.fn()} />);
    fireEvent.change(screen.getByLabelText("Search semesters"), { target: { value: "even 27" } });
    await waitForElementToBeRemoved(() => screen.queryByText("Odd Semester 2026"));
    expect(screen.getByRole("option", { name: /Even Semester 2027/ })).toBeInTheDocument();
  });

  it("creates a semester that isn't there yet", async () => {
    const created = { ...semesters[0], id: "t3", code: "SUMMER-2027", name: "Summer 2027" };
    const post = vi.spyOn(api, "post").mockResolvedValue(created);
    const onCreated = vi.fn();
    render(<SemesterPicker semesters={semesters} value="" onChange={vi.fn()} onCreated={onCreated} />);
    fireEvent.change(screen.getByLabelText("Search semesters"), { target: { value: "Summer 2027" } });
    fireEvent.click(screen.getByRole("button", { name: /Create semester “Summer 2027”/ }));
    fireEvent.change(screen.getByLabelText("Starts"), { target: { value: "2027-06-01" } });
    fireEvent.change(screen.getByLabelText("Ends"), { target: { value: "2027-07-31" } });
    fireEvent.click(screen.getByRole("button", { name: "Create semester" }));
    await waitFor(() => expect(onCreated).toHaveBeenCalledWith(created));
    expect(post).toHaveBeenCalledWith("/terms/", { name: "Summer 2027", start_date: "2027-06-01", end_date: "2027-07-31" });
  });

  it("doesn't offer to create a semester that already exists", () => {
    render(<SemesterPicker semesters={semesters} value="" onChange={vi.fn()} onCreated={vi.fn()} />);
    fireEvent.change(screen.getByLabelText("Search semesters"), { target: { value: "odd semester 2026" } });
    expect(screen.queryByRole("button", { name: /Create semester/ })).not.toBeInTheDocument();
  });
});

function PanelHarness() {
  const [open, setOpen] = useSidePanel();
  return <SidePanelToggle open={open} onToggle={() => setOpen(!open)} />;
}

describe("useSidePanel", () => {
  it("remembers the choice and closes on Escape", () => {
    const { unmount } = render(<PanelHarness />);
    const toggle = screen.getByRole("button", { name: "Activity" });
    expect(toggle).toHaveAttribute("aria-pressed", "true");
    fireEvent.keyDown(window, { key: "Escape" });
    expect(toggle).toHaveAttribute("aria-pressed", "false");
    unmount();
    render(<PanelHarness />);
    expect(screen.getByRole("button", { name: "Activity" })).toHaveAttribute("aria-pressed", "false");
  });
});

describe("RequestBanner beta changes", () => {
  it("keeps the university's open beta changes pinned under CSI's note to the content team", () => {
    const beta = round({ id: "b1", about: "beta", reason: "", edits: [edit("e1", "Lab 2 has no data", true), edit("e2", "Typo on slide 4", false)] });
    const fixes = round({ id: "f1", requested_by: "csi_team", requested_by_user: head, reason: "The university asked for: lab 2 data", version: null });
    render(<RequestBanner {...props} rounds={[fixes, beta]} universityCode="MRU" internal editSla={null} />);
    expect(screen.getByText("CSI sent it back to the content team")).toBeInTheDocument();
    expect(screen.getByText("MRU requested 2 changes to the beta")).toBeInTheDocument();
    expect(screen.getByText("1 of 2 done")).toBeInTheDocument();
    expect(screen.queryByText(/Earlier requests/)).not.toBeInTheDocument();
  });

  it("tells the university CSI is on its beta changes", () => {
    render(<RequestBanner {...props} rounds={[round({ about: "beta", edits: [edit("e1", "Lab 2 has no data", null)] })]} universityCode="MRU" internal={false} editSla={null} />);
    expect(screen.getByText("You requested changes to the beta")).toBeInTheDocument();
    expect(screen.getByText(/notified when the updated beta is shared/)).toBeInTheDocument();
  });
});
