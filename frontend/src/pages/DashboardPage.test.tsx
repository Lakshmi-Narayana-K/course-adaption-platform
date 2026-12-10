import { render, screen, within } from "@testing-library/react";

import { SlaHealth } from "./DashboardPage";

describe("SlaHealth", () => {
  it("lists every open edit SLA state with its count", () => {
    render(<SlaHealth summary={{ on_track: 4, at_risk: 0, breached: 1 }} />);
    const breakdown = within(screen.getByRole("list", { name: "SLA breakdown" }));
    expect(breakdown.getByText("Breached").parentElement).toHaveTextContent("Breached1");
    expect(breakdown.getByText("At risk").parentElement).toHaveTextContent("0");
    expect(breakdown.getByText("On track").parentElement).toHaveTextContent("4");
  });

  it("shows an empty state when nothing is measured", () => {
    render(<SlaHealth summary={{ on_track: 0, at_risk: 0, breached: 0 }} />);
    expect(screen.getByText("No university is waiting on edits.")).toBeInTheDocument();
  });
});
