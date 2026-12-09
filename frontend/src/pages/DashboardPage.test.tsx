import { render, screen, within } from "@testing-library/react";

import { SlaHealth } from "./DashboardPage";

describe("SlaHealth", () => {
  it("lists every SLA state with its count", () => {
    render(<SlaHealth summary={{ on_track: 4, at_risk: 2, breached: 1, paused: 3, met: 0 }} />);
    const breakdown = within(screen.getByRole("list", { name: "SLA breakdown" }));
    expect(breakdown.getByText("Breached").parentElement).toHaveTextContent("Breached1");
    expect(breakdown.getByText("Paused (with university)").parentElement).toHaveTextContent("3");
    expect(breakdown.getByText("Met").parentElement).toHaveTextContent("0");
  });

  it("shows an empty state when nothing is measured", () => {
    render(<SlaHealth summary={{ on_track: 0, at_risk: 0, breached: 0, paused: 0, met: 0 }} />);
    expect(screen.getByText("No requests to measure yet.")).toBeInTheDocument();
  });
});
