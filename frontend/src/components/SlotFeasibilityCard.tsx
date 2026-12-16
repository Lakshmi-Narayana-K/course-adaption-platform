import { SlidersHorizontal } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";

import { api } from "../api/client";
import type { RolloutDetail, SlotFeasibilityStatus } from "../api/types";
import { useAuth, useCan } from "../auth/AuthContext";
import { cx } from "../lib/tremor/cx";
import { errorMessage } from "../lib/useApi";
import { Badge, Button, Card, ErrorBanner, Field, Input } from "./ui";

const STATUS_STYLE: Record<
  SlotFeasibilityStatus,
  { tone: "emerald" | "amber" | "rose" | "slate"; bar: string }
> = {
  fits: { tone: "emerald", bar: "bg-emerald-500" },
  fits_with_buffer: { tone: "amber", bar: "bg-amber-500" },
  overflow: { tone: "rose", bar: "bg-red-500" },
  estimate_missing: { tone: "slate", bar: "bg-gray-300" },
  unconfigured: { tone: "slate", bar: "bg-gray-300" },
};

const toFieldString = (value: number | null | undefined) =>
  value !== null && value !== undefined ? String(value) : "";

const parseNullableInt = (raw: string): number | null => {
  const trimmed = raw.trim();
  if (!trimmed) return null;
  const parsed = Number.parseInt(trimmed, 10);
  return Number.isNaN(parsed) ? null : Math.max(0, parsed);
};

/** Automated LTP + university term calendar slot feasibility card for internal teams. */
export function SlotFeasibilityCard({
  rollout,
  onChanged,
}: {
  rollout: RolloutDetail;
  onChanged: () => Promise<void>;
}) {
  const can = useCan();
  const { user } = useAuth();
  const feasibility = rollout.slot_feasibility;
  const [editing, setEditing] = useState(false);
  const [requiredInput, setRequiredInput] = useState(toFieldString(rollout.estimated_slots_required));
  const [lectureInput, setLectureInput] = useState(toFieldString(rollout.lecture_classes_per_week));
  const [tutorialInput, setTutorialInput] = useState(toFieldString(rollout.tutorial_classes_per_week));
  const [practiceInput, setPracticeInput] = useState(toFieldString(rollout.practice_classes_per_week));
  const [slotsNoteInput, setSlotsNoteInput] = useState(rollout.available_slots_note ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!feasibility) return null;

  const isCsi = can("manage_rollouts");
  const isCoordinator = rollout.coordinator?.id === user?.id;
  const isContentActive = can("prepare_content") && rollout.status === "with_content_team";
  const canEdit = (isCsi && (can("approve_outgoing") || isCoordinator)) || isContentActive;
  const style = STATUS_STYLE[feasibility.status];
  const ltp = feasibility.ltp;

  const openEditor = () => {
    setRequiredInput(toFieldString(rollout.estimated_slots_required));
    setLectureInput(toFieldString(rollout.lecture_classes_per_week));
    setTutorialInput(toFieldString(rollout.tutorial_classes_per_week));
    setPracticeInput(toFieldString(rollout.practice_classes_per_week));
    setSlotsNoteInput(rollout.available_slots_note ?? "");
    setError(null);
    setEditing(true);
  };

  const resetToCourseDefault = () => {
    setLectureInput("");
    setTutorialInput("");
    setPracticeInput("");
  };

  const save = async () => {
    setBusy(true);
    setError(null);
    try {
      const payload: Record<string, unknown> = {
        estimated_slots_required: parseNullableInt(requiredInput),
      };
      if (isCsi) {
        payload.lecture_classes_per_week = parseNullableInt(lectureInput);
        payload.tutorial_classes_per_week = parseNullableInt(tutorialInput);
        payload.practice_classes_per_week = parseNullableInt(practiceInput);
        payload.available_slots_note = slotsNoteInput.trim();
      }
      await api.patch(`/rollouts/${rollout.id}/slot-planning/`, payload);
      setEditing(false);
      await onChanged();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const totalAvail = feasibility.total_available_slots ?? 0;
  const req = feasibility.required_slots ?? 0;
  const fillPct = totalAvail > 0 ? Math.min(100, Math.round((req / totalAvail) * 100)) : 0;
  const hasLtpInput = Boolean(lectureInput.trim() || tutorialInput.trim() || practiceInput.trim());

  return (
    <Card
      title="Slot feasibility"
      actions={
        canEdit && !editing ? (
          <Button variant="ghost" onClick={openEditor}>
            <SlidersHorizontal className="size-3.5" /> Adjust
          </Button>
        ) : undefined
      }
    >
      <div className="space-y-3 text-sm">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <Badge tone={style.tone}>{feasibility.status_display}</Badge>
          {feasibility.delta !== null && (
            <span
              className={cx(
                "text-xs font-medium",
                feasibility.status === "overflow"
                  ? "text-red-700"
                  : feasibility.status === "fits_with_buffer"
                    ? "text-amber-700"
                    : "text-emerald-700",
              )}
            >
              {feasibility.delta >= 0
                ? `${feasibility.delta} slot${feasibility.delta === 1 ? "" : "s"} spare`
                : `${Math.abs(feasibility.delta)} slot${Math.abs(feasibility.delta) === 1 ? "" : "s"} over`}
            </span>
          )}
        </div>

        {feasibility.status !== "unconfigured" && feasibility.total_available_slots !== null && (
          <div className="space-y-1.5">
            <div className="flex items-baseline justify-between text-xs text-gray-600">
              <span>
                Required: <strong className="text-gray-900">{feasibility.required_slots}</strong>
              </span>
              <span>
                Capacity:{" "}
                <strong className="text-gray-900">{feasibility.base_available_slots}</strong>
                {feasibility.buffer_slots > 0 && (
                  <span className="text-gray-500"> + {feasibility.buffer_slots} buffer</span>
                )}
              </span>
            </div>
            <div className="h-2 w-full overflow-hidden rounded-full bg-gray-100">
              <div
                className={cx("h-full rounded-full transition-all", style.bar)}
                style={{ width: `${fillPct}%` }}
              />
            </div>
          </div>
        )}

        <dl className="grid grid-cols-2 gap-2 rounded-md bg-gray-50 p-2.5 text-xs">
          <div>
            <dt className="flex flex-wrap items-center gap-1 text-gray-400">
              <span>LTP</span>
              {ltp.weekly_total > 0 && (
                <span
                  className={cx(
                    "whitespace-nowrap rounded px-1 py-0.5 text-[10px] font-medium",
                    ltp.source === "university_override"
                      ? "bg-blue-100 text-blue-700"
                      : "bg-gray-200/80 text-gray-600",
                  )}
                >
                  {ltp.source === "university_override" ? `${rollout.university.code} override` : "Default"}
                </span>
              )}
            </dt>
            <dd className="mt-0.5 font-medium text-gray-800">
              {ltp.weekly_total > 0
                ? `${ltp.lecture}-${ltp.tutorial}-${ltp.practice} (${ltp.weekly_total}/wk${ltp.credits ? ` · ${ltp.credits} cr` : ""})`
                : "Not set"}
            </dd>
          </div>
          <div>
            <dt className="text-gray-400">Teaching window</dt>
            <dd className="mt-0.5 font-medium text-gray-800">
              {feasibility.net_teaching_days !== null
                ? `${feasibility.net_teaching_days}d · ${feasibility.teaching_weeks} wks`
                : "No calendar"}
            </dd>
          </div>
          {feasibility.base_available_slots !== null && (
            <div>
              <dt className="text-gray-400">Base slots</dt>
              <dd className="font-medium text-gray-800">{feasibility.base_available_slots}</dd>
            </div>
          )}
          <div>
            <dt className="text-gray-400">Calendar buffer</dt>
            <dd className="font-medium text-gray-800">+{feasibility.buffer_slots}</dd>
          </div>
        </dl>

        {feasibility.missing.length > 0 && (
          <div className="rounded-md bg-amber-50 px-2.5 py-2 text-xs text-amber-800">
            <span className="font-medium">Missing to calculate:</span>{" "}
            {feasibility.missing.map((item, idx) => (
              <span key={item}>
                {idx > 0 && ", "}
                {item === "university_term_calendar" ? (
                  <Link to="/calendars" className="underline">
                    {rollout.university.code} term calendar
                  </Link>
                ) : item === "course_ltp" ? (
                  <Link to={`/courses/${rollout.course.id}`} className="underline">
                    course LTP
                  </Link>
                ) : (
                  "required slots"
                )}
              </span>
            ))}
          </div>
        )}

        {editing && (
          <div className="space-y-3 border-t border-gray-100 pt-3">
            <ErrorBanner message={error} />
            <Field label="Estimated slots required" hint="Total class slots needed for the Prod Sequence.">
              <Input
                aria-label="Estimated slots required"
                type="number"
                min={1}
                max={500}
                placeholder="e.g. 42"
                value={requiredInput}
                onChange={(event) => setRequiredInput(event.target.value)}
              />
            </Field>
            {isCsi && (
              <>
                <div className="space-y-1.5 rounded-md border border-gray-200 bg-gray-50 p-2.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-medium text-gray-700">
                      {rollout.university.code} LTP override (optional)
                    </span>
                    {hasLtpInput && (
                      <button
                        type="button"
                        onClick={resetToCourseDefault}
                        className="text-xs text-blue-600 hover:underline"
                      >
                        Reset to default ({ltp.course_default.lecture}-{ltp.course_default.tutorial}-
                        {ltp.course_default.practice})
                      </button>
                    )}
                  </div>
                  <p className="text-[11px] text-gray-500">
                    Leave blank to inherit the course default ({ltp.course_default.lecture}-
                    {ltp.course_default.tutorial}-{ltp.course_default.practice}).
                  </p>
                  <div className="grid grid-cols-3 gap-2">
                    <Field label="Lecture (L)">
                      <Input
                        aria-label="University Lecture (L)"
                        type="number"
                        min={0}
                        max={20}
                        placeholder={String(ltp.course_default.lecture)}
                        value={lectureInput}
                        onChange={(event) => setLectureInput(event.target.value)}
                      />
                    </Field>
                    <Field label="Tutorial (T)">
                      <Input
                        aria-label="University Tutorial (T)"
                        type="number"
                        min={0}
                        max={20}
                        placeholder={String(ltp.course_default.tutorial)}
                        value={tutorialInput}
                        onChange={(event) => setTutorialInput(event.target.value)}
                      />
                    </Field>
                    <Field label="Practice (P)">
                      <Input
                        aria-label="University Practice (P)"
                        type="number"
                        min={0}
                        max={20}
                        placeholder={String(ltp.course_default.practice)}
                        value={practiceInput}
                        onChange={(event) => setPracticeInput(event.target.value)}
                      />
                    </Field>
                  </div>
                </div>
                <Field label="Slot fit note (optional)">
                  <Input
                    aria-label="Slot fit note"
                    placeholder="e.g. University follows 2-0-2 LTP for this batch"
                    value={slotsNoteInput}
                    onChange={(event) => setSlotsNoteInput(event.target.value)}
                  />
                </Field>
              </>
            )}
            <div className="flex justify-end gap-2">
              <Button variant="secondary" onClick={() => setEditing(false)}>
                Cancel
              </Button>
              <Button busy={busy} onClick={() => void save()}>
                Save slots
              </Button>
            </div>
          </div>
        )}
      </div>
    </Card>
  );
}
