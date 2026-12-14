import { SlidersHorizontal } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";

import { api } from "../api/client";
import type { RolloutDetail, SlotFeasibilityStatus } from "../api/types";
import { useCan } from "../auth/AuthContext";
import { cx } from "../lib/tremor/cx";
import { errorMessage } from "../lib/useApi";
import { Badge, Button, Card, ErrorBanner, Field, Input } from "./ui";

const STATUS_STYLE: Record<
  SlotFeasibilityStatus,
  { tone: "emerald" | "amber" | "rose" | "slate"; bar: string; summary: string }
> = {
  fits: { tone: "emerald", bar: "bg-emerald-500", summary: "Fits within base semester slots" },
  fits_with_buffer: { tone: "amber", bar: "bg-amber-500", summary: "Requires buffer slots to fit" },
  overflow: { tone: "rose", bar: "bg-red-500", summary: "Exceeds available slots — trim content or negotiate buffer" },
  unconfigured: { tone: "slate", bar: "bg-gray-300", summary: "Configure calendar, course LDP, or slot estimate" },
};

/** Automated LDP + university term calendar slot feasibility card for internal teams. */
export function SlotFeasibilityCard({
  rollout,
  onChanged,
}: {
  rollout: RolloutDetail;
  onChanged: () => Promise<void>;
}) {
  const can = useCan();
  const feasibility = rollout.slot_feasibility;
  const [editing, setEditing] = useState(false);
  const [requiredInput, setRequiredInput] = useState(
    rollout.estimated_slots_required !== null ? String(rollout.estimated_slots_required) : "",
  );
  const [extraBufferInput, setExtraBufferInput] = useState(String(rollout.extra_buffer_slots ?? 0));
  const [slotsNoteInput, setSlotsNoteInput] = useState(rollout.available_slots_note ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!feasibility) return null;

  const isCsi = can("manage_rollouts");
  const isContentActive = can("prepare_content") && rollout.status === "with_content_team";
  const canEdit = isCsi || isContentActive;
  const style = STATUS_STYLE[feasibility.status];

  const openEditor = () => {
    setRequiredInput(
      rollout.estimated_slots_required !== null ? String(rollout.estimated_slots_required) : "",
    );
    setExtraBufferInput(String(rollout.extra_buffer_slots ?? 0));
    setSlotsNoteInput(rollout.available_slots_note ?? "");
    setError(null);
    setEditing(true);
  };

  const save = async () => {
    setBusy(true);
    setError(null);
    try {
      const payload: Record<string, unknown> = {
        estimated_slots_required: requiredInput.trim()
          ? Number.parseInt(requiredInput.trim(), 10)
          : null,
      };
      if (isCsi) {
        payload.extra_buffer_slots = Math.max(0, Number.parseInt(extraBufferInput.trim(), 10) || 0);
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
  const ldp = feasibility.course_ldp;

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
                Required:{" "}
                <strong className="text-gray-900">{feasibility.required_slots}</strong>
                {feasibility.required_source === "course_default" && (
                  <span className="text-gray-400"> (course default)</span>
                )}
              </span>
              <span>
                Capacity:{" "}
                <strong className="text-gray-900">{feasibility.base_available_slots}</strong>
                {feasibility.total_buffer_slots > 0 && (
                  <span className="text-gray-500"> + {feasibility.total_buffer_slots} buffer</span>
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
            <dt className="text-gray-400">Course LDP</dt>
            <dd className="font-medium text-gray-800">
              {feasibility.weekly_ldp_classes > 0
                ? `${ldp.lecture}-${ldp.theory}-${ldp.practice} (${feasibility.weekly_ldp_classes}/wk${ldp.credits ? ` · ${ldp.credits} cr` : ""})`
                : "Not set"}
            </dd>
          </div>
          <div>
            <dt className="text-gray-400">Teaching window</dt>
            <dd className="font-medium text-gray-800">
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
            <dt className="text-gray-400">Buffer slots</dt>
            <dd className="font-medium text-gray-800">
              +{feasibility.calendar_buffer_slots} cal
              {feasibility.rollout_buffer_slots > 0 ? ` +${feasibility.rollout_buffer_slots} extra` : ""}
            </dd>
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
                ) : item === "course_ldp" ? (
                  <Link to={`/courses/${rollout.course.id}`} className="underline">
                    course LDP
                  </Link>
                ) : (
                  "required slots"
                )}
              </span>
            ))}
          </div>
        )}

        {editing && (
          <div className="space-y-2.5 border-t border-gray-100 pt-3">
            <ErrorBanner message={error} />
            <Field label="Estimated slots required" hint="Leave blank to fall back to course default.">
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
                <Field label="Extra buffer slots (this course)" hint="Negotiated extra classes on top of the term calendar buffer.">
                  <Input
                    aria-label="Extra buffer slots"
                    type="number"
                    min={0}
                    max={100}
                    value={extraBufferInput}
                    onChange={(event) => setExtraBufferInput(event.target.value)}
                  />
                </Field>
                <Field label="Slot fit note (optional)">
                  <Input
                    aria-label="Slot fit note"
                    placeholder="e.g. Dean approved 2 extra Saturday labs"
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
