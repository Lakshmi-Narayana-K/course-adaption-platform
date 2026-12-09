import type { Meta } from "../api/types";
import { formatDuration, humanize, isInternal, labelFor, timeSince } from "./format";

const meta = {
  enums: { RolloutStatus: [{ value: "in_review", label: "In Review" }] },
  terminal_request_statuses: [],
  workflows: { rollout: [], change_request: [] },
} as Meta;

describe("format helpers", () => {
  it("formats durations at a sensible granularity", () => {
    expect(formatDuration(90)).toBe("1m");
    expect(formatDuration(3 * 3600 + 120)).toBe("3h 2m");
    expect(formatDuration(2 * 86400 + 5 * 3600)).toBe("2d 5h");
    expect(formatDuration(-3600)).toBe("-1h 0m");
    expect(formatDuration(null)).toBe("—");
  });

  it("computes time since a timestamp", () => {
    const now = new Date("2026-07-10T12:00:00Z");
    expect(timeSince("2026-07-10T10:00:00Z", now)).toBe("2h 0m");
  });

  it("uses enum labels from meta and falls back to humanized values", () => {
    expect(labelFor(meta, "RolloutStatus", "in_review")).toBe("In Review");
    expect(labelFor(meta, "RolloutStatus", "conflict_review")).toBe("Conflict Review");
    expect(labelFor(meta, "RolloutStatus", null)).toBe("—");
    expect(humanize("sent_to_university")).toBe("Sent To University");
  });

  it("knows which roles are internal", () => {
    expect(isInternal("leadership")).toBe(true);
    expect(isInternal("university_user")).toBe(false);
    expect(isInternal("instructor_validator")).toBe(false);
  });
});
