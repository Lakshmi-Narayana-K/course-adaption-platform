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
    { rollout_id: "r1", university_code: "AUR", course_code: "PY101", status: "university_edits_requested" as const, edit_rounds: 2, version_label: "v3" },
    { rollout_id: "r2", university_code: "MRU", course_code: "DSA201", status: "live" as const, edit_rounds: 0, version_label: "v1" },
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
    expect(links[0]).toHaveTextContent("Edits requestedv3 · 2 edit rounds");
    expect(links[1]).toHaveTextContent("Livev1");
    expect(links[0].className).toContain("bg-amber-200");
    expect(links[1].className).toContain("bg-emerald-300");
    expect(screen.getAllByText("—")).toHaveLength(2);
  });

  it("shows an empty state when the semester has no rollouts", () => {
    render(
      <MemoryRouter>
        <Heatmap heatmap={{ term: null, universities: [], courses: [], cells: [] }} />
      </MemoryRouter>,
    );
    expect(screen.getByText("No rollouts for this semester.")).toBeInTheDocument();
  });
});
