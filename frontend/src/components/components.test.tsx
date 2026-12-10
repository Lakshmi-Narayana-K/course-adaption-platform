import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { vi } from "vitest";

import type { Permission } from "../api/types";
import { TransitionActions } from "./TransitionActions";
import { SlaPill, StatusPill } from "./ui";

let permissions: Permission[] = ["act_on_behalf", "manage_courses"];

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
  const actions = [
    { action: "request_edits", label: "Request Edits", to_state: "university_edits_requested", requires_reason: true, needs_on_behalf_of: true },
    { action: "submit_to_csi_head", label: "Submit to CSI Head", to_state: "awaiting_csi_head", requires_reason: false, needs_on_behalf_of: false },
  ];

  it("requires a reason and the contact when CSI records a university decision", async () => {
    const onSubmit = vi.fn().mockResolvedValue(undefined);
    render(<TransitionActions actions={actions} onSubmit={onSubmit} />);
    fireEvent.click(screen.getByRole("button", { name: "Request Edits" }));
    const confirm = screen.getByRole("button", { name: "Confirm" });
    fireEvent.change(screen.getByLabelText("Reason (required)"), { target: { value: "Shorter labs" } });
    expect(confirm).toBeDisabled();
    fireEvent.change(screen.getByPlaceholderText("e.g. Dean (CDU)"), { target: { value: "Dean A" } });
    fireEvent.click(confirm);
    await waitFor(() => expect(onSubmit).toHaveBeenCalledWith({ action: "request_edits", reason: "Shorter labs", on_behalf_of: "Dean A" }));
  });

  it("tells a coordinator the revision waits for the CSI Head", () => {
    render(<TransitionActions actions={actions} onSubmit={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "Submit to CSI Head" }));
    expect(screen.getByText(/The CSI Head reviews this revision/)).toBeInTheDocument();
    expect(screen.queryByPlaceholderText("e.g. Dean (CDU)")).not.toBeInTheDocument();
  });

  it("shows backend errors inside the dialog", async () => {
    const onSubmit = vi.fn().mockRejectedValue(new Error("Action 'Submit to CSI Head' is not allowed."));
    render(<TransitionActions actions={actions} onSubmit={onSubmit} />);
    fireEvent.click(screen.getByRole("button", { name: "Submit to CSI Head" }));
    fireEvent.click(screen.getByRole("button", { name: "Confirm" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("not allowed");
  });

  it("skips the CSI Head note for the Head", () => {
    permissions = ["approve_outgoing", "manage_courses"];
    render(<TransitionActions actions={actions} onSubmit={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "Submit to CSI Head" }));
    expect(screen.queryByText(/The CSI Head reviews this revision/)).not.toBeInTheDocument();
    permissions = ["act_on_behalf", "manage_courses"];
  });

  it("renders nothing when no actions are available", () => {
    const { container } = render(<TransitionActions actions={[]} onSubmit={vi.fn()} />);
    expect(container).toBeEmptyDOMElement();
  });
});
