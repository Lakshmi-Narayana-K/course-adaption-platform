import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { vi } from "vitest";

import type { AuthUser } from "../api/types";
import { TransitionActions } from "./TransitionActions";
import { SlaPill, StatusPill } from "./ui";

const csiUser = { id: 1, username: "csi", full_name: "Priya", email: "", role: "csi_coordinator", role_display: "CSI", team: null, program: null, university: null, campus: null, is_read_only: false } as AuthUser;
let currentUser: AuthUser = csiUser;

vi.mock("../auth/AuthContext", () => ({
  useCurrentUser: () => currentUser,
  useAuth: () => ({ user: currentUser, meta: null }),
  AuthProvider: ({ children }: { children: ReactNode }) => children,
}));

describe("pills", () => {
  it("renders SLA labels", () => {
    render(<SlaPill status="breached" />);
    expect(screen.getByText("SLA: Breached")).toBeInTheDocument();
  });

  it("renders a status with a humanized fallback label", () => {
    render(<StatusPill status="conflict_review" />);
    expect(screen.getByText("Conflict Review")).toBeInTheDocument();
  });
});

describe("TransitionActions", () => {
  const actions = [
    { action: "decline", label: "Decline", to_state: "declined", requires_reason: true },
    { action: "route_to_content", label: "Route to Content", to_state: "with_content", requires_reason: false },
  ];

  it("requires a reason before confirming a reason-gated action", async () => {
    const onSubmit = vi.fn().mockResolvedValue(undefined);
    render(<TransitionActions actions={actions} onSubmit={onSubmit} />);
    fireEvent.click(screen.getByRole("button", { name: "Decline" }));
    const confirm = screen.getByRole("button", { name: "Confirm" });
    expect(confirm).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Reason (required)"), { target: { value: "Out of scope" } });
    fireEvent.change(screen.getByPlaceholderText("e.g. Dean (CDU)"), { target: { value: "Dean A" } });
    fireEvent.click(confirm);
    await waitFor(() => expect(onSubmit).toHaveBeenCalledWith({ action: "decline", reason: "Out of scope", on_behalf_of: "Dean A" }));
  });

  it("shows backend errors inside the dialog", async () => {
    const onSubmit = vi.fn().mockRejectedValue(new Error("Cannot close: Add at least one course link."));
    render(<TransitionActions actions={actions} onSubmit={onSubmit} />);
    fireEvent.click(screen.getByRole("button", { name: "Route to Content" }));
    fireEvent.click(screen.getByRole("button", { name: "Confirm" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Add at least one course link");
  });

  it("hides on-behalf-of for non-CSI roles", () => {
    currentUser = { ...csiUser, role: "university_user" };
    render(<TransitionActions actions={actions} onSubmit={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "Decline" }));
    expect(screen.queryByPlaceholderText("e.g. Dean (CDU)")).not.toBeInTheDocument();
    currentUser = csiUser;
  });

  it("renders nothing when no actions are available", () => {
    const { container } = render(<TransitionActions actions={[]} onSubmit={vi.fn()} />);
    expect(container).toBeEmptyDOMElement();
  });
});
