import { fireEvent, render, screen, within } from "@testing-library/react";
import { useState } from "react";

import type { University } from "../api/types";
import { UniversityPicker } from "./UniversityPicker";

function university(code: string, location: string, overrides: Partial<University> = {}): University {
  return {
    id: code,
    program: "p1",
    name: `${code} University`,
    code,
    location,
    portal_login_enabled: true,
    default_coordinator: { id: 1, username: "csi", full_name: "Priya Sharma", email: "", role: "csi_member" },
    ...overrides,
  };
}

const universities = [university("AUR", "Hyderabad"), university("MRU", "Hyderabad"), university("SVU", "Tirupati"), university("CDU", "Chennai")];

function Harness({ shared = [] as string[] }) {
  const [selected, setSelected] = useState<string[]>([]);
  return <UniversityPicker universities={universities} alreadyShared={new Set(shared)} selected={selected} onChange={setSelected} />;
}

const list = () => within(screen.getByRole("list", { name: "Universities" }));

describe("UniversityPicker", () => {
  it("filters by location and bulk-selects only what is shown", () => {
    render(<Harness />);
    fireEvent.change(screen.getByLabelText("Search universities"), { target: { value: "hyderabad" } });
    expect(list().getAllByRole("checkbox")).toHaveLength(2);

    fireEvent.click(screen.getByRole("button", { name: "Select all shown (2)" }));
    expect(screen.getByText("2 selected")).toBeInTheDocument();
    const chips = within(screen.getByLabelText("Selected universities"));
    expect(chips.getByText("AUR")).toBeInTheDocument();
    expect(chips.getByText("MRU")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Remove AUR" }));
    expect(screen.getByText("1 selected")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Clear" }));
    expect(screen.getByText("0 selected")).toBeInTheDocument();
  });

  it("collapses universities already shared for the semester", () => {
    render(<Harness shared={["AUR", "SVU"]} />);
    expect(list().getAllByRole("checkbox")).toHaveLength(2);
    fireEvent.click(screen.getByRole("button", { name: /2 already shared for this semester/ }));
    expect(screen.getByText("AUR, SVU")).toBeInTheDocument();
  });

  it("says when nothing matches", () => {
    render(<Harness />);
    fireEvent.change(screen.getByLabelText("Search universities"), { target: { value: "mumbai" } });
    expect(screen.getByText("No university matches your search.")).toBeInTheDocument();
  });
});
