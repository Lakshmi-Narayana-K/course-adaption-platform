import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { vi } from "vitest";

import type { Permission, RolloutDetail, SlotFeasibility } from "../api/types";
import { SlotFeasibilityCard } from "./SlotFeasibilityCard";

let permissions: Permission[] = ["manage_rollouts", "view_internal"];
vi.mock("../auth/AuthContext", () => ({
  useCan: () => (permission: Permission) => permissions.includes(permission),
  useAuth: () => ({ user: { id: 1, full_name: "Test CSI" }, meta: null }),
}));

function makeRollout(feasibility: SlotFeasibility | null, extra: Partial<RolloutDetail> = {}): RolloutDetail {
  return {
    id: "r1",
    university: { id: "u1", code: "CDU", name: "Chaitanya Deemed University" },
    course: { id: "c1", code: "DSA201", title: "Data Structures & Algorithms" },
    term: { id: "t1", code: "2026-ODD", name: "2026 Odd Semester" },
    coordinator: null,
    base_version: { id: "v1", label: "v1", is_base: true, created_at: "2026-07-01T00:00:00Z" },
    current_version: { id: "v1", label: "v1", is_base: true, created_at: "2026-07-01T00:00:00Z" },
    status: "csi_sequence_review",
    status_display: "CSI sequence & slot review",
    status_changed_at: "2026-07-10T00:00:00Z",
    waiting_on: "csi_team",
    is_tentative: false,
    initiated_by_side: "csi",
    initiated_by_side_display: "CSI Team",
    edit_sla: null,
    edits_requested_at: null,
    newer_base_version_number: null,
    raised_at: "2026-07-01T00:00:00Z",
    sent_to_university_at: "2026-07-02T00:00:00Z",
    approved_at: "2026-07-05T00:00:00Z",
    approval_reference_url: "",
    handed_to_content_at: "2026-07-06T00:00:00Z",
    content_team: { id: "ct1", name: "Web & DSA" },
    content_stage: "",
    content_stage_display: "",
    learning_portal_url: "",
    prod_sequence_url: "https://docs.google.com/spreadsheets/d/seq",
    prod_sequence_submitted_at: "2026-07-10T00:00:00Z",
    lecture_classes_per_week: null,
    tutorial_classes_per_week: null,
    practice_classes_per_week: null,
    estimated_slots_required: 46,
    available_slots_note: "",
    slot_summary: null,
    handed_to_program_ops_at: null,
    teachos_loaded_at: null,
    teachos_reference: "",
    live_at: null,
    updated_at: "2026-07-10T00:00:00Z",
    approved_by: null,
    approval_note: "",
    approval_on_behalf_of: "",
    raised_by: { id: 1, username: "csi", full_name: "Priya Sharma", email: "", role: "csi_member" },
    released_version: null,
    available_actions: [],
    versions: [],
    requests: [],
    content_stage_note: null,
    slot_feasibility: feasibility,
    ...extra,
  };
}

describe("SlotFeasibilityCard", () => {
  beforeEach(() => {
    permissions = ["manage_rollouts", "view_internal", "approve_outgoing"];
  });

  it("renders overflow state and lets CSI override university LTP", async () => {
    const fetchMock = vi.fn(() =>
      Promise.resolve({
        status: 200,
        ok: true,
        json: () => Promise.resolve({}),
        text: () => Promise.resolve("{}"),
      }),
    );
    vi.stubGlobal("fetch", fetchMock);
    const onChanged = vi.fn().mockResolvedValue(undefined);
    const rollout = makeRollout(
      {
        status: "overflow",
        status_display: "Exceeds available slots",
        missing: [],
        raw_working_days: 70,
        net_teaching_days: 50,
        teaching_days_per_week: 5,
        teaching_weeks: 10,
        ltp: {
          credits: 4,
          lecture: 2,
          tutorial: 1,
          practice: 1,
          weekly_total: 4,
          source: "course_default",
          course_default: { lecture: 2, tutorial: 1, practice: 1 },
        },
        base_available_slots: 40,
        buffer_slots: 4,
        total_available_slots: 44,
        required_slots: 46,
        delta: -2,
        calendar_id: "cal1",
      },
      {
        coordinator: { id: 1, username: "demo_csi", full_name: "Test CSI", email: "", role: "csi_member" },
      },
    );

    render(
      <MemoryRouter>
        <SlotFeasibilityCard rollout={rollout} onChanged={onChanged} />
      </MemoryRouter>,
    );

    expect(screen.getByText("Exceeds available slots")).toBeInTheDocument();
    expect(screen.getByText("2 slots over")).toBeInTheDocument();
    expect(screen.getByText("2-1-1 (4/wk · 4 cr)")).toBeInTheDocument();
    expect(screen.getByText("Default")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Adjust/i }));
    fireEvent.change(screen.getByLabelText("University Practice (P)"), { target: { value: "2" } });
    fireEvent.click(screen.getByRole("button", { name: "Save slots" }));

    await waitFor(() => expect(onChanged).toHaveBeenCalled());
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toContain("/rollouts/r1/slot-planning/");
    expect(JSON.parse(String(init.body))).toEqual(
      expect.objectContaining({
        estimated_slots_required: 46,
        lecture_classes_per_week: null,
        tutorial_classes_per_week: null,
        practice_classes_per_week: 2,
      }),
    );
  });

  it("links to setup pages when calendar and course LTP are missing", () => {
    const rollout = makeRollout({
      status: "unconfigured",
      status_display: "Calendar or LTP not set",
      missing: ["university_term_calendar", "course_ltp"],
      raw_working_days: null,
      net_teaching_days: null,
      teaching_days_per_week: null,
      teaching_weeks: null,
      ltp: {
        credits: null,
        lecture: 0,
        tutorial: 0,
        practice: 0,
        weekly_total: 0,
        source: "course_default",
        course_default: { lecture: 0, tutorial: 0, practice: 0 },
      },
      base_available_slots: null,
      buffer_slots: 0,
      total_available_slots: null,
      required_slots: null,
      delta: null,
      calendar_id: null,
    });

    render(
      <MemoryRouter>
        <SlotFeasibilityCard rollout={rollout} onChanged={vi.fn()} />
      </MemoryRouter>,
    );

    expect(screen.getByText("Calendar or LTP not set")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "CDU term calendar" })).toHaveAttribute("href", "/calendars");
    expect(screen.getByRole("link", { name: "course LTP" })).toHaveAttribute("href", "/courses/c1");
  });
});
