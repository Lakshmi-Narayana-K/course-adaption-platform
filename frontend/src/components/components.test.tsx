import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { vi } from "vitest";

import type { Permission } from "../api/types";
import { TransitionActions } from "./TransitionActions";
import { SlaPill, StatusPill } from "./ui";

let permissions: Permission[] = ["act_on_behalf", "work_request"];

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

  it("renders a status with a humanized fallback label", () => {
    render(<StatusPill status="sent_for_review" />);
    expect(screen.getByText("Sent For Review")).toBeInTheDocument();
  });
});

describe("TransitionActions", () => {
  const actions = [
    { action: "reject", label: "Reject", to_state: "rejection_pending", requires_reason: true, needs_head_approval: true },
    { action: "send_for_review", label: "Send For Review", to_state: "sent_for_review", requires_reason: false, needs_head_approval: false },
  ];

  it("requires a reason before confirming a reason-gated action", async () => {
    const onSubmit = vi.fn().mockResolvedValue(undefined);
    render(<TransitionActions actions={actions} onSubmit={onSubmit} />);
    fireEvent.click(screen.getByRole("button", { name: "Reject" }));
    const confirm = screen.getByRole("button", { name: "Confirm" });
    expect(confirm).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Reason (required)"), { target: { value: "Out of scope" } });
    fireEvent.change(screen.getByPlaceholderText("e.g. Dean (CDU)"), { target: { value: "Dean A" } });
    fireEvent.click(confirm);
    await waitFor(() => expect(onSubmit).toHaveBeenCalledWith({ action: "reject", reason: "Out of scope", on_behalf_of: "Dean A" }));
  });

  it("says when the action waits for the CSI Head", () => {
    render(<TransitionActions actions={actions} onSubmit={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "Reject" }));
    expect(screen.getByText(/goes to the CSI Head for approval/)).toBeInTheDocument();
  });

  it("blocks confirmation until extra fields are ready", () => {
    render(<TransitionActions actions={actions} onSubmit={vi.fn()} extraFields={() => <p>Pick a version</p>} canConfirm={() => false} />);
    fireEvent.click(screen.getByRole("button", { name: "Send For Review" }));
    expect(screen.getByText("Pick a version")).toBeInTheDocument();
    expect(screen.queryByText(/goes to the CSI Head/)).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Confirm" })).toBeDisabled();
  });

  it("shows backend errors inside the dialog", async () => {
    const onSubmit = vi.fn().mockRejectedValue(new Error("Resolve or reject the open change requests before approving."));
    render(<TransitionActions actions={actions} onSubmit={onSubmit} />);
    fireEvent.click(screen.getByRole("button", { name: "Send For Review" }));
    fireEvent.click(screen.getByRole("button", { name: "Confirm" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("open change requests");
  });

  it("hides on-behalf-of without the act_on_behalf permission", () => {
    permissions = ["review_request"];
    render(<TransitionActions actions={actions} onSubmit={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "Reject" }));
    expect(screen.queryByPlaceholderText("e.g. Dean (CDU)")).not.toBeInTheDocument();
    permissions = ["act_on_behalf", "work_request"];
  });

  it("renders nothing when no actions are available", () => {
    const { container } = render(<TransitionActions actions={[]} onSubmit={vi.fn()} />);
    expect(container).toBeEmptyDOMElement();
  });
});
