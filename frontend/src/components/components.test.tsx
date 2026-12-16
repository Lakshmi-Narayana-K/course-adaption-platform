import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, vi } from "vitest";

import type { Permission } from "../api/types";
import { TransitionActions } from "./TransitionActions";
import { SlaPill, StatusPill } from "./ui";

let permissions: Permission[] = ["manage_courses"];

vi.mock("../auth/AuthContext", () => ({
  useCan: () => (permission: Permission) => permissions.includes(permission),
  useAuth: () => ({ meta: null }),
  AuthProvider: ({ children }: { children: ReactNode }) => children,
}));

describe("pills", () => {
  it("renders SLA labels", () => {
    render(<SlaPill status="breached" />);
    expect(screen.getByText("SLA: Breached")).toBeInTheDocument();
  });

  it("renders the detailed rollout status label", () => {
    render(<StatusPill status="university_edits_requested" />);
    expect(screen.getByText("Edits requested by university")).toBeInTheDocument();
  });
});

describe("TransitionActions", () => {
  afterEach(() => vi.unstubAllGlobals());

  const actions = [
    { action: "request_edits", label: "Request Edits", to_state: "university_edits_requested", requires_reason: true },
    { action: "submit_to_csi_head", label: "Ask CSI Head to approve", to_state: "awaiting_csi_head", requires_reason: false },
  ];

  it("asks the university for one or more separate edits", async () => {
    const onSubmit = vi.fn().mockResolvedValue(undefined);
    render(<TransitionActions actions={actions} onSubmit={onSubmit} />);
    fireEvent.click(screen.getByRole("button", { name: "Request Edits" }));
    const confirm = screen.getByRole("button", { name: "Confirm" });
    expect(confirm).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Edit 1"), { target: { value: "Shorter labs" } });
    fireEvent.click(screen.getByRole("button", { name: "Add another edit" }));
    fireEvent.change(screen.getByLabelText("Edit 2"), { target: { value: "Add a capstone" } });
    expect(screen.getByText("2 edits")).toBeInTheDocument();
    fireEvent.click(confirm);
    await waitFor(() => expect(onSubmit).toHaveBeenCalledWith({ action: "request_edits", reason: "", edits: ["Shorter labs", "Add a capstone"] }));
  });

  it("requires a reason when the action needs one", async () => {
    const onSubmit = vi.fn().mockResolvedValue(undefined);
    render(<TransitionActions actions={[{ action: "request_content_fixes", label: "Send back to content team", to_state: "with_content_team", requires_reason: true }]} onSubmit={onSubmit} />);
    fireEvent.click(screen.getByRole("button", { name: "Send back to content team" }));
    const confirm = screen.getByRole("button", { name: "Confirm" });
    expect(confirm).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Reason (required)"), { target: { value: "Lab 2 is empty" } });
    fireEvent.click(confirm);
    await waitFor(() => expect(onSubmit).toHaveBeenCalledWith({ action: "request_content_fixes", reason: "Lab 2 is empty" }));
  });

  it("tells a coordinator the revision waits for the CSI Head", () => {
    render(<TransitionActions actions={actions} onSubmit={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "Ask CSI Head to approve" }));
    expect(screen.getByText(/The rollout waits for the CSI Head/)).toBeInTheDocument();
  });

  it("shows backend errors inside the dialog", async () => {
    const onSubmit = vi.fn().mockRejectedValue(new Error("Action 'Ask CSI Head to approve' is not allowed."));
    render(<TransitionActions actions={actions} onSubmit={onSubmit} />);
    fireEvent.click(screen.getByRole("button", { name: "Ask CSI Head to approve" }));
    fireEvent.click(screen.getByRole("button", { name: "Confirm" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("not allowed");
  });

  it("skips the CSI Head note for the Head", () => {
    permissions = ["approve_outgoing", "manage_courses"];
    render(<TransitionActions actions={actions} onSubmit={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "Ask CSI Head to approve" }));
    expect(screen.queryByText(/The rollout waits for the CSI Head/)).not.toBeInTheDocument();
    permissions = ["manage_courses"];
  });

  it("requires a content team before handing over", async () => {
    const team = { id: "t1", name: "Python team", members: [{ id: 5, username: "demo_content", full_name: "Deepa Rao", email: "", role: "content_team" }] };
    vi.stubGlobal(
      "fetch",
      vi.fn(() =>
        Promise.resolve({
          status: 200,
          ok: true,
          json: () => Promise.resolve([team]),
          text: () => Promise.resolve(JSON.stringify([team])),
        }),
      ),
    );
    const onSubmit = vi.fn().mockResolvedValue(undefined);
    render(<TransitionActions actions={[{ action: "hand_over_to_content", label: "Hand over to content team", to_state: "with_content_team", requires_reason: false }]} onSubmit={onSubmit} />);
    fireEvent.click(screen.getByRole("button", { name: "Hand over to content team" }));
    const confirm = screen.getByRole("button", { name: "Confirm" });
    expect(confirm).toBeDisabled();
    fireEvent.change(await screen.findByLabelText("Content team"), { target: { value: "t1" } });
    expect(screen.getByText("Members: Deepa Rao")).toBeInTheDocument();
    fireEvent.click(confirm);
    await waitFor(() => expect(onSubmit).toHaveBeenCalledWith(expect.objectContaining({ action: "hand_over_to_content", content_team_id: "t1" })));
  });

  it("requires a Prod Sequence link before submitting for CSI review", async () => {
    const onSubmit = vi.fn().mockResolvedValue(undefined);
    render(
      <TransitionActions
        actions={[{ action: "submit_prod_sequence", label: "Submit Prod Sequence", to_state: "csi_sequence_review", requires_reason: false }]}
        onSubmit={onSubmit}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: "Submit Prod Sequence" }));
    const confirm = screen.getByRole("button", { name: "Confirm" });
    expect(confirm).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Prod Sequence link"), {
      target: { value: "https://docs.google.com/spreadsheets/d/seq-1" },
    });
    fireEvent.change(screen.getByLabelText("Estimated slots required"), { target: { value: "42" } });
    fireEvent.click(confirm);
    await waitFor(() =>
      expect(onSubmit).toHaveBeenCalledWith(
        expect.objectContaining({
          action: "submit_prod_sequence",
          prod_sequence_url: "https://docs.google.com/spreadsheets/d/seq-1",
          estimated_slots_required: 42,
        }),
      ),
    );
  });

  it("captures TeachOS reference when Program Ops marks Live", async () => {
    const onSubmit = vi.fn().mockResolvedValue(undefined);
    render(
      <TransitionActions
        actions={[{ action: "mark_loaded_in_teachos", label: "Loaded in TeachOS (Go Live)", to_state: "live", requires_reason: false }]}
        onSubmit={onSubmit}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: "Loaded in TeachOS (Go Live)" }));
    fireEvent.change(screen.getByLabelText("TeachOS reference"), { target: { value: "TeachOS #PY101-CDU" } });
    fireEvent.click(screen.getByRole("button", { name: "Confirm" }));
    await waitFor(() =>
      expect(onSubmit).toHaveBeenCalledWith(
        expect.objectContaining({ action: "mark_loaded_in_teachos", teachos_reference: "TeachOS #PY101-CDU" }),
      ),
    );
  });

  it("renders nothing when no actions are available", () => {
    const { container } = render(<TransitionActions actions={[]} onSubmit={vi.fn()} />);
    expect(container).toBeEmptyDOMElement();
  });
});
