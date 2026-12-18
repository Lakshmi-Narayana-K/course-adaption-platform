import { useEffect, useState } from "react";

import { api } from "../api/client";
import type { AvailableAction, ContentTeam } from "../api/types";
import { useCan } from "../auth/AuthContext";
import { errorMessage } from "../lib/useApi";
import { EditPointsField, filledEdits } from "./EditPointsField";
import { Button, ErrorBanner, Field, Input, Modal, Select, TextArea } from "./ui";

export interface TransitionPayload {
  action: string;
  reason: string;
  content_team_id?: string;
  approval_reference_url?: string;
  bos_meeting_date?: string;
  bos_resolution_reference?: string;
  bos_minutes_url?: string;
  learning_portal_url?: string;
  prod_sequence_url?: string;
  estimated_slots_required?: number;
  available_slots_note?: string;
  teachos_reference?: string;
  edits?: string[];
  resend_same_version?: boolean;
}

const EDIT_POINT_ACTIONS = new Set(["request_edits"]);
const SECONDARY_ACTIONS = new Set([
  "request_changes",
  "request_edits",
  "request_content_fixes",
  "submit_to_csi_head",
  "return_to_csi",
]);

const HINTS: Record<string, string> = {
  submit_to_csi_head: "The rollout waits for the CSI Head. The university sees the document only after the Head approves.",
  send_to_university: "Sends the current course document to the university's professionals for review.",
  hand_over_to_content:
    "Only the chosen content team sees this rollout. They build and load the course on learning.ccbp, then submit the Prod Sequence sheet.",
  submit_prod_sequence:
    "Submits the Prod Sequence Google Sheet and rough slot estimate to CSI so they can verify slot fit before handing over to Program Ops.",
  request_content_fixes:
    "Sends the rollout back to the content team to trim slots or adjust content. Only internal teams see this note.",
  hand_over_to_program_ops:
    "Hands the verified Prod Sequence over to Program Ops so they can load it into TeachOS via the Campus Admin Portal.",
  return_to_csi: "Returns the rollout to CSI sequence review if slots or calendar dates need adjustment before loading.",
  mark_loaded_in_teachos:
    "Marks the course Live after the Prod Sequence is loaded into TeachOS and instructors are aligned. The university is notified that it is live.",
};

/** Renders one button per allowed transition; asks for a reason, team, Prod Sequence link, or TeachOS reference when needed. */
export function TransitionActions({
  actions,
  onSubmit,
  warnings = {},
  defaultReasons = {},
  initialLearningPortalUrl = "",
  initialProdSequenceUrl = "",
  initialEstimatedSlots = null,
  initialAvailableSlotsNote = "",
  rolloutStatus = "",
  slotStatus = "",
  dialogContext = "",
  disabledActions = {},
  onSuccess,
}: {
  actions: AvailableAction[];
  onSubmit: (payload: TransitionPayload) => Promise<void>;
  onSuccess?: (action: string, label: string) => void;
  /** Shown in the dialog of the matching action without blocking it. */
  warnings?: Record<string, string>;
  /** Pre-filled, editable reason of the matching action. */
  defaultReasons?: Record<string, string>;
  initialLearningPortalUrl?: string;
  initialProdSequenceUrl?: string;
  initialEstimatedSlots?: number | null;
  initialAvailableSlotsNote?: string;
  rolloutStatus?: string;
  slotStatus?: string;
  /** Appended to modal title so dialogs name the course/version (#9, #16). */
  dialogContext?: string;
  /** Map of action -> disable reason; disables the button and shows title (#12). */
  disabledActions?: Record<string, string>;
}) {
  const can = useCan();
  const [pending, setPending] = useState<AvailableAction | null>(null);
  const [reason, setReason] = useState("");
  const [teamId, setTeamId] = useState("");
  const [edits, setEdits] = useState<string[]>([""]);
  const [approvalRefUrl, setApprovalRefUrl] = useState("");
  const [bosMeetingDate, setBosMeetingDate] = useState("");
  const [bosResolutionRef, setBosResolutionRef] = useState("");
  const [bosMinutesUrl, setBosMinutesUrl] = useState("");
  const [learningPortalUrl, setLearningPortalUrl] = useState("");
  const [prodSequenceUrl, setProdSequenceUrl] = useState("");
  const [estimatedSlots, setEstimatedSlots] = useState("");
  const [availableSlotsNote, setAvailableSlotsNote] = useState("");
  const [teachosReference, setTeachosReference] = useState("");
  const [resendSame, setResendSame] = useState(false);
  const [teams, setTeams] = useState<ContentTeam[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const action = pending?.action;
  const todayIso = new Date().toISOString().slice(0, 10);

  const clearErrors = (field?: string) => {
    setError(null);
    if (field) {
      setFieldErrors((prev) => {
        if (!prev[field]) return prev;
        const next = { ...prev };
        delete next[field];
        return next;
      });
    } else {
      setFieldErrors({});
    }
  };

  useEffect(() => {
    if (action !== "hand_over_to_content" || teams) return;
    api
      .get<ContentTeam[]>("/content-teams/")
      .then(setTeams)
      .catch((err) => setError(errorMessage(err)));
  }, [action, teams]);

  if (!actions.length) return null;

  const open = (next: AvailableAction) => {
    setPending(next);
    setReason(defaultReasons[next.action] ?? "");
    setTeamId("");
    setApprovalRefUrl("");
    setBosMeetingDate("");
    setBosResolutionRef("");
    setBosMinutesUrl("");
    setLearningPortalUrl(initialLearningPortalUrl);
    setProdSequenceUrl(initialProdSequenceUrl);
    setEstimatedSlots(initialEstimatedSlots ? String(initialEstimatedSlots) : "");
    setAvailableSlotsNote(initialAvailableSlotsNote);
    setTeachosReference("");
    setResendSame(false);
    setEdits([""]);
    setError(null);
    setFieldErrors({});
  };

  const submit = async () => {
    if (!pending) return;
    setError(null);
    const nextFieldErrors: Record<string, string> = {};
    const parsedSlots = estimatedSlots.trim() ? Number(estimatedSlots.trim()) : undefined;
    if (action === "submit_prod_sequence") {
      if (!prodSequenceUrl.trim().includes("docs.google.com/spreadsheets")) {
        nextFieldErrors.prod_sequence_url = "Prod Sequence link must be a docs.google.com/spreadsheets URL.";
      }
      if (!estimatedSlots.trim() || !Number.isInteger(parsedSlots) || (parsedSlots ?? 0) < 1) {
        nextFieldErrors.estimated_slots_required = "Estimated slots must be a whole number of 1 or more.";
      }
    }
    if (action === "approve" && bosMeetingDate && bosMeetingDate > todayIso) {
      nextFieldErrors.bos_meeting_date = "BoS meeting date must be today or earlier.";
    }
    if (Object.keys(nextFieldErrors).length > 0) {
      setFieldErrors(nextFieldErrors);
      return;
    }
    setBusy(true);
    try {
      const { action: submittedAction, label: submittedLabel } = pending;
      await onSubmit({
        action: pending.action,
        reason,
        ...(action === "approve" && {
          ...(approvalRefUrl.trim() && { approval_reference_url: approvalRefUrl.trim() }),
          ...(bosMeetingDate.trim() && { bos_meeting_date: bosMeetingDate.trim() }),
          ...(bosResolutionRef.trim() && { bos_resolution_reference: bosResolutionRef.trim() }),
          ...(bosMinutesUrl.trim() && { bos_minutes_url: bosMinutesUrl.trim() }),
        }),
        ...(action === "hand_over_to_content" && { content_team_id: teamId }),
        ...(action === "submit_prod_sequence" && {
          prod_sequence_url: prodSequenceUrl.trim(),
          ...(learningPortalUrl.trim() && { learning_portal_url: learningPortalUrl.trim() }),
          ...(parsedSlots !== undefined && Number.isFinite(parsedSlots) && parsedSlots >= 1
            ? { estimated_slots_required: parsedSlots }
            : {}),
        }),
        ...(action === "submit_to_csi_head" && resendSame && { resend_same_version: true }),
        ...(action === "hand_over_to_program_ops" &&
          availableSlotsNote.trim() && { available_slots_note: availableSlotsNote.trim() }),
        ...(action === "mark_loaded_in_teachos" && { teachos_reference: teachosReference.trim() }),
        ...(EDIT_POINT_ACTIONS.has(action ?? "") && { edits: filledEdits(edits) }),
        ...(action === "send_to_university" && resendSame && { resend_same_version: true }),
      });
      onSuccess?.(submittedAction, submittedLabel);
      setPending(null);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const blocked =
    pending !== null &&
    ((EDIT_POINT_ACTIONS.has(action ?? "")
      ? !filledEdits(edits).length
      : pending.requires_reason && !reason.trim()) ||
      (action === "hand_over_to_content" && !teamId) ||
      (action === "submit_prod_sequence" && !prodSequenceUrl.trim()) ||
      (action === "mark_loaded_in_teachos" && !teachosReference.trim()) ||
      (action === "hand_over_to_program_ops" &&
        (slotStatus === "overflow" ? !reason.trim() : !initialEstimatedSlots)) ||
      (action === "send_to_university" &&
        rolloutStatus === "university_edits_requested" &&
        resendSame &&
        !reason.trim()) ||
      (action === "submit_to_csi_head" &&
        rolloutStatus === "university_edits_requested" &&
        resendSame &&
        !reason.trim()));
  const team = teams?.find((item) => item.id === teamId);
  const overflowHandover = action === "hand_over_to_program_ops" && slotStatus === "overflow";
  const hint = action && (action !== "submit_to_csi_head" || !can("approve_outgoing")) ? HINTS[action] : undefined;

  return (
    <>
      <div className="flex flex-wrap gap-2">
        {actions.map((item) => {
          const disableReason = disabledActions[item.action];
          return (
            <Button
              key={item.action}
              variant={SECONDARY_ACTIONS.has(item.action) ? "secondary" : "primary"}
              disabled={Boolean(disableReason)}
              title={disableReason}
              onClick={() => open(item)}
            >
              {item.label}
            </Button>
          );
        })}
      </div>
      <Modal
        open={pending !== null}
        title={pending ? (dialogContext ? `${pending.label} — ${dialogContext}` : pending.label) : ""}
        onClose={() => setPending(null)}
        wide={EDIT_POINT_ACTIONS.has(action ?? "")}
      >
        <div className="space-y-3">
          <ErrorBanner message={error} />
          {hint && <p className="rounded-md bg-blue-50 px-3 py-2 text-sm text-blue-800">{hint}</p>}
          {action && warnings[action] && (
            <p className="rounded-md bg-amber-50 px-3 py-2 text-sm text-amber-800">{warnings[action]}</p>
          )}
          {action === "approve" && (
            <>
              <Field label="Approval / BoS reference link (optional)" hint="Link to signed BoS minutes, email approval, or Drive folder.">
                <Input
                  aria-label="Approval reference link"
                  type="url"
                  placeholder="https://drive.google.com/…"
                  value={approvalRefUrl}
                  onChange={(event) => setApprovalRefUrl(event.target.value)}
                />
              </Field>
              <Field label="BoS meeting date (optional)" error={fieldErrors.bos_meeting_date}>
                <Input
                  aria-label="BoS meeting date"
                  type="date"
                  max={todayIso}
                  value={bosMeetingDate}
                  onChange={(event) => {
                    setBosMeetingDate(event.target.value);
                    clearErrors("bos_meeting_date");
                  }}
                />
              </Field>
              <Field label="BoS resolution reference (optional)" hint="e.g. BoS/2026/odd/14">
                <Input
                  aria-label="BoS resolution reference"
                  value={bosResolutionRef}
                  onChange={(event) => setBosResolutionRef(event.target.value)}
                />
              </Field>
              <Field label="BoS minutes URL (optional)">
                <Input
                  aria-label="BoS minutes URL"
                  type="url"
                  placeholder="https://…"
                  value={bosMinutesUrl}
                  onChange={(event) => setBosMinutesUrl(event.target.value)}
                />
              </Field>
            </>
          )}
          {action === "hand_over_to_content" && (
            <Field
              label="Content team (required)"
              hint={team ? `Members: ${team.members.map((member) => member.full_name).join(", ") || "none yet"}` : undefined}
            >
              <Select
                aria-label="Content team"
                value={teamId}
                onChange={(event) => setTeamId(event.target.value)}
                placeholder={teams ? "Choose a team" : "Loading teams…"}
                options={(teams ?? []).map((item) => ({ value: item.id, label: item.name }))}
              />
            </Field>
          )}
          {action === "submit_prod_sequence" && (
            <>
              <Field label="learning.ccbp course link (optional)" hint="Link to the course loaded on learning.ccbp.">
                <Input
                  aria-label="learning.ccbp link"
                  type="url"
                  placeholder="https://learning.ccbp.in/course/…"
                  value={learningPortalUrl}
                  onChange={(event) => setLearningPortalUrl(event.target.value)}
                />
              </Field>
              <Field label="Prod Sequence Google Sheet link (required)" error={fieldErrors.prod_sequence_url}>
                <Input
                  aria-label="Prod Sequence link"
                  type="url"
                  placeholder="https://docs.google.com/spreadsheets/d/…"
                  value={prodSequenceUrl}
                  onChange={(event) => {
                    setProdSequenceUrl(event.target.value);
                    clearErrors("prod_sequence_url");
                  }}
                />
              </Field>
              <Field
                label="Estimated slots required (required)"
                hint="Whole number of 1 or more for CSI to check against the university's semester calendar."
                error={fieldErrors.estimated_slots_required}
              >
                <Input
                  aria-label="Estimated slots required"
                  type="number"
                  min={1}
                  step={1}
                  placeholder="e.g. 42"
                  value={estimatedSlots}
                  onChange={(event) => {
                    setEstimatedSlots(event.target.value);
                    clearErrors("estimated_slots_required");
                  }}
                />
              </Field>
            </>
          )}
          {action === "hand_over_to_program_ops" && !initialEstimatedSlots && slotStatus !== "overflow" && (
            <p className="rounded-md bg-amber-50 px-3 py-2 text-sm text-amber-900">
              Add an estimated slot count on the Prod Sequence before handing over to Program Ops.
            </p>
          )}
          {action === "hand_over_to_program_ops" && (
            <>
              {overflowHandover && (
                <p className="rounded-md bg-rose-50 px-3 py-2 text-sm text-rose-900">
                  The Prod Sequence needs more slots than the calendar allows. You must explain why Program Ops
                  should still load this course.
                </p>
              )}
              <Field label="Available slots note (optional)" hint="Record the semester slot fit check for Program Ops.">
                <Input
                  aria-label="Available slots note"
                  placeholder="e.g. 45 slots available, 3 buffer"
                  value={availableSlotsNote}
                  onChange={(event) => setAvailableSlotsNote(event.target.value)}
                />
              </Field>
            </>
          )}
          {(action === "send_to_university" || action === "submit_to_csi_head") &&
            rolloutStatus === "university_edits_requested" && (
            <label className="flex items-start gap-2 text-sm text-gray-700">
              <input
                type="checkbox"
                className="mt-1"
                checked={resendSame}
                onChange={(event) => {
                  setResendSame(event.target.checked);
                  clearErrors();
                }}
              />
              <span>Send the same document again (requires a reason below)</span>
            </label>
          )}
          {action === "mark_loaded_in_teachos" && (
            <Field label="TeachOS / Campus Admin Portal reference (required)">
              <Input
                aria-label="TeachOS reference"
                placeholder="e.g. TeachOS #PY101-CDU-2026"
                value={teachosReference}
                onChange={(event) => setTeachosReference(event.target.value)}
              />
            </Field>
          )}
          {EDIT_POINT_ACTIONS.has(action ?? "") ? (
            <EditPointsField edits={edits} onChange={setEdits} />
          ) : (
            <Field
              label={
                pending?.requires_reason || overflowHandover || resendSame
                  ? "Reason (required)"
                  : "Note (optional)"
              }
            >
              <TextArea
                value={reason}
                onChange={(event) => {
                  setReason(event.target.value);
                  clearErrors();
                }}
              />
            </Field>
          )}
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setPending(null)}>
              Cancel
            </Button>
            <Button busy={busy} disabled={blocked} onClick={submit}>
              Confirm
            </Button>
          </div>
        </div>
      </Modal>
    </>
  );
}
