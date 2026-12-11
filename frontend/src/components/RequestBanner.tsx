import { Check, CheckCircle2, Circle, Clock, Plus, Undo2, University } from "lucide-react";
import { motion } from "motion/react";
import { useState } from "react";

import { api } from "../api/client";
import type { EditSla, RequestRound, RequestedEdit } from "../api/types";
import { formatDateTime, timeSince } from "../lib/format";
import { Collapse, DisclosureButton, EASE_OUT } from "../lib/motion";
import { cx } from "../lib/tremor/cx";
import { errorMessage } from "../lib/useApi";
import { EditPointsField, filledEdits } from "./EditPointsField";
import { Button, ErrorBanner, Modal, SlaPill } from "./ui";

const STATE_TEXT: Record<RequestRound["state"], string> = {
  open: "Open",
  with_csi_head: "Revision with the CSI Head",
  addressed: "Addressed",
};

function requester(round: RequestRound, universityCode: string, internal: boolean): string {
  if (round.requested_by === "csi_head") return "CSI Head";
  if (round.requested_by === "csi_team") return "CSI";
  return internal ? universityCode : "You";
}

function doneCount(round: RequestRound) {
  return round.edits.filter((edit) => edit.done).length;
}

/** "2 of 3 done" for CSI while revising, and for everyone once the revision is sent. */
function progressText(round: RequestRound) {
  if (!round.edits.length || round.edits[0].done === null) return null;
  const done = doneCount(round);
  return round.state === "addressed" ? `${done} of ${round.edits.length} addressed` : `${done} of ${round.edits.length} done`;
}

export interface RequestBannerProps {
  rounds: RequestRound[];
  universityCode: string;
  internal: boolean;
  editSla: EditSla | null;
  rolloutId: string;
  /** CSI may tick edits off while revising. */
  canMarkEdits: boolean;
  /** The university may add edits to its open request. */
  canAddEdits: boolean;
  onChanged: () => Promise<void>;
}

/**
 * What was asked for, pinned above everything else while it is still being worked on, with
 * the earlier rounds folded underneath.
 */
export function RequestBanner(props: RequestBannerProps) {
  const { rounds, universityCode, internal } = props;
  const [showEarlier, setShowEarlier] = useState(false);
  if (!rounds.length) return null;
  const [latest, ...rest] = rounds;
  const active = latest.state !== "addressed";
  // CSI's note to the content team doesn't hide the university's beta changes it passes on.
  const openBeta = active ? rest.find((round) => round.about === "beta" && round.state !== "addressed") : undefined;
  const earlier = (active ? rest : rounds).filter((round) => round !== openBeta);

  return (
    <div className="space-y-2">
      {active && <ActiveRequest round={latest} {...props} />}
      {openBeta && <ActiveRequest round={openBeta} {...props} />}
      {earlier.length > 0 && (
        <div className="rounded-lg border border-gray-200 bg-white px-4 py-2">
          <DisclosureButton open={showEarlier} onToggle={() => setShowEarlier((value) => !value)}>
            {active ? "Earlier requests" : "Past requests"} ({earlier.length})
          </DisclosureButton>
          <Collapse open={showEarlier}>
            <ol className="mt-2 space-y-2 pb-1">
              {earlier.map((round) => (
                <li key={round.id} className="flex gap-3 rounded-md bg-gray-50 px-3 py-2 text-sm">
                  <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-emerald-600" />
                  <div className="min-w-0 flex-1">
                    <div className="text-xs text-gray-500">
                      <span className="font-medium text-gray-800">{requester(round, universityCode, internal)}</span> asked {formatDateTime(round.requested_at)}
                      {round.version && ` on ${round.version}`}
                      {round.addressed_at && ` · addressed ${formatDateTime(round.addressed_at)}`}
                      {round.addressed_version && ` in ${round.addressed_version}`}
                      {progressText(round) && ` · ${progressText(round)}`}
                    </div>
                    {round.edits.length ? <EditList round={round} /> : <p className="mt-0.5 whitespace-pre-wrap text-gray-700">{round.reason}</p>}
                  </div>
                </li>
              ))}
            </ol>
          </Collapse>
        </div>
      )}
    </div>
  );
}

function EditList({ round, onToggle, busyId }: { round: RequestRound; onToggle?: (edit: RequestedEdit) => void; busyId?: string | null }) {
  return (
    <ol className="mt-1 space-y-1">
      {round.edits.map((edit, index) => (
        <li key={edit.id} className="flex items-start gap-2 text-sm">
          {onToggle ? (
            <input
              type="checkbox"
              aria-label={`Mark edit ${index + 1} done`}
              checked={Boolean(edit.done)}
              disabled={busyId === edit.id}
              onChange={() => onToggle(edit)}
              className="mt-1 size-4 shrink-0 rounded border-gray-300 text-emerald-600"
            />
          ) : edit.done === null ? (
            <span className="mt-0.5 w-4 shrink-0 text-right text-xs font-medium text-gray-500">{index + 1}.</span>
          ) : edit.done ? (
            <Check className="mt-0.5 size-4 shrink-0 text-emerald-600" aria-label="Done" />
          ) : (
            <Circle className="mt-0.5 size-4 shrink-0 text-gray-300" aria-label="Not done" />
          )}
          <span className={cx("min-w-0 whitespace-pre-wrap", edit.done ? "text-gray-500" : "text-gray-900")}>
            {edit.description}
            {edit.added_later && <span className="ml-2 rounded bg-amber-100 px-1.5 py-0.5 text-[11px] font-medium text-amber-800">Added later</span>}
            {round.state === "addressed" && edit.done === false && <span className="ml-2 text-xs text-gray-500">Not addressed</span>}
          </span>
        </li>
      ))}
    </ol>
  );
}

function ActiveRequest({ round, universityCode, internal, editSla, rolloutId, canMarkEdits, canAddEdits, onChanged }: RequestBannerProps & { round: RequestRound }) {
  const [busyId, setBusyId] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const [newEdits, setNewEdits] = useState<string[]>([""]);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const fromUniversity = round.requested_by === "university";
  const aboutBeta = round.about === "beta";
  const who = requester(round, universityCode, internal);
  const count = round.edits.length;
  const title = fromUniversity
    ? aboutBeta
      ? `${who} requested ${count > 1 ? `${count} changes` : "changes"} to the beta`
      : `${who} requested ${count > 1 ? `${count} edits` : "edits"}`
    : round.requested_by === "csi_team"
      ? "CSI sent it back to the content team"
      : "CSI Head requested changes";
  const nextStep = aboutBeta
    ? internal
      ? "CSI replies to the university in the comments and passes these to the content team. Tick each change once it's fixed; the university sees what was addressed when the beta is shared again."
      : "CSI is working on your changes with the content team. You'll be notified when the updated beta is shared."
    : fromUniversity
    ? internal
      ? round.state === "with_csi_head"
        ? "The revision is with the CSI Head. The university sees it once it's approved."
        : "Tick each edit as you make it, then send the revision to the university (or ask the CSI Head first)."
      : "CSI is revising the document. You'll see which edits were made when the revision is ready."
    : round.requested_by === "csi_team"
      ? "Fix what was found, then push it to beta or production again."
      : "Update the document to address this, then ask the CSI Head again.";
  const progress = progressText(round);

  const toggle = async (edit: RequestedEdit) => {
    setBusyId(edit.id);
    setError(null);
    try {
      await api.post(`/rollouts/${rolloutId}/edits/${edit.id}/`, { done: !edit.done });
      await onChanged();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusyId(null);
    }
  };

  const addEdits = async () => {
    setSaving(true);
    setError(null);
    try {
      await api.post(`/rollouts/${rolloutId}/edits/`, { edits: filledEdits(newEdits) });
      setAdding(false);
      setNewEdits([""]);
      await onChanged();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setSaving(false);
    }
  };

  return (
    <motion.section
      initial={{ opacity: 0, y: -8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.3, ease: EASE_OUT }}
      aria-label="Requested changes"
      className={cx("overflow-hidden rounded-lg border shadow-sm", fromUniversity ? "border-amber-200 bg-amber-50/70" : "border-orange-200 bg-orange-50/70")}
    >
      <div className="flex flex-wrap items-start justify-between gap-3 p-4">
        <div className="flex min-w-0 gap-3">
          <span className={cx("mt-0.5 flex size-9 shrink-0 items-center justify-center rounded-full", fromUniversity ? "bg-amber-100 text-amber-700" : "bg-orange-100 text-orange-700")}>
            {fromUniversity ? <University className="size-4" /> : <Undo2 className="size-4" />}
          </span>
          <div className="min-w-0">
            <h2 className="text-sm font-semibold text-gray-900">{title}</h2>
            <p className="text-xs text-gray-600">
              {round.requested_by_user.full_name} · {formatDateTime(round.requested_at)} ({timeSince(round.requested_at)} ago)
              {round.version && <> · on {round.version}</>}
            </p>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2 text-xs">
          {progress && <span className="rounded-full bg-emerald-100 px-2 py-0.5 font-medium text-emerald-800">{progress}</span>}
          <span className={cx("inline-flex items-center gap-1 rounded-full px-2 py-0.5 font-medium", round.state === "with_csi_head" ? "bg-violet-100 text-violet-800" : "bg-white text-gray-700 ring-1 ring-gray-200")}>
            <Clock className="size-3" /> {STATE_TEXT[round.state]}
          </span>
          {fromUniversity && editSla && (
            <span className="flex items-center gap-1.5 text-gray-600">
              <SlaPill status={editSla.status} /> due {formatDateTime(editSla.due_at)}
            </span>
          )}
        </div>
      </div>
      {error && (
        <div className="mx-4 mb-2">
          <ErrorBanner message={error} />
        </div>
      )}
      <div className={cx("mx-4 mb-3 rounded-md border-l-4 bg-white px-4 py-3 text-sm text-gray-900 shadow-sm", fromUniversity ? "border-amber-400" : "border-orange-400")}>
        {round.edits.length ? <EditList round={round} onToggle={canMarkEdits ? (edit) => void toggle(edit) : undefined} busyId={busyId} /> : <p className="whitespace-pre-wrap">{round.reason}</p>}
        {canAddEdits && fromUniversity && (
          <div className="mt-3">
            <Button variant="secondary" onClick={() => setAdding(true)}>
              <Plus className="size-4" /> Add more edits
            </Button>
          </div>
        )}
      </div>
      <p className="px-4 pb-3 text-xs text-gray-600">{nextStep}</p>
      <Modal open={adding} title="Add more edits" onClose={() => setAdding(false)} wide>
        <div className="space-y-3">
          <p className="rounded-md bg-blue-50 px-3 py-2 text-sm text-blue-800">These are added to your open request. CSI is notified and includes them in the same revision.</p>
          <EditPointsField edits={newEdits} onChange={setNewEdits} />
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setAdding(false)}>
              Cancel
            </Button>
            <Button busy={saving} disabled={!filledEdits(newEdits).length} onClick={() => void addEdits()}>
              Add edits
            </Button>
          </div>
        </div>
      </Modal>
    </motion.section>
  );
}
