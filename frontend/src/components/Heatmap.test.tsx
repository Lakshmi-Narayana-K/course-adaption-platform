import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";

import { Heatmap } from "./Heatmap";

const heatmap = {
  term: { id: "t1", code: "2026-ODD", name: "Odd 2026" },
  universities: [
    { code: "AUR", name: "Aurora" },
    { code: "MRU", name: "Malla Reddy" },
  ],
  courses: [
    { code: "PY101", title: "Python" },
    { code: "DSA201", title: "DSA" },
  ],
  cells: [
    { rollout_id: "r1", university_code: "AUR", course_code: "PY101", status: "conflict_review", open_requests: 2, is_deviation: true },
    { rollout_id: "r2", university_code: "MRU", course_code: "DSA201", status: "closed", open_requests: 0, is_deviation: false },
  ],
};

describe("Heatmap", () => {
  it("renders one linked cell per rollout and placeholders for gaps", () => {
    render(
      <MemoryRouter>
        <Heatmap heatmap={heatmap} />
      </MemoryRouter>,
    );
    expect(screen.getByRole("grid", { name: "Rollout heatmap for 2026-ODD" })).toBeInTheDocument();
    const links = screen.getAllByRole("link");
    expect(links.map((link) => link.getAttribute("href"))).toEqual(["/rollouts/r1", "/rollouts/r2"]);
    expect(links[0]).toHaveTextContent("2 open · Δ");
    expect(links[0].className).toContain("bg-rose-300");
    expect(screen.getAllByText("—")).toHaveLength(2);
  });

  it("shows an empty state when the term has no rollouts", () => {
    render(
      <MemoryRouter>
        <Heatmap heatmap={{ term: null, universities: [], courses: [], cells: [] }} />
      </MemoryRouter>,
    );
    expect(screen.getByText("No rollouts for this term.")).toBeInTheDocument();
  });
});
