import { CheckCircle2, Clock, Undo2, University } from "lucide-react";
import { motion } from "motion/react";
import { useState } from "react";

import type { EditSla, RequestRound } from "../api/types";
import { formatDateTime, timeSince } from "../lib/format";
import { Collapse, DisclosureButton, EASE_OUT } from "../lib/motion";
import { cx } from "../lib/tremor/cx";
import { SlaPill } from "./ui";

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

/**
 * What was asked for, pinned above everything else while it is still being worked on, with
 * the earlier rounds folded underneath.
 */
export function RequestBanner({ rounds, universityCode, internal, editSla }: { rounds: RequestRound[]; universityCode: string; internal: boolean; editSla: EditSla | null }) {
  const [showEarlier, setShowEarlier] = useState(false);
  if (!rounds.length) return null;
  const [latest, ...rest] = rounds;
  const active = latest.state !== "addressed";
  const earlier = active ? rest : rounds;

  return (
    <div className="space-y-2">
      {active && <ActiveRequest round={latest} universityCode={universityCode} internal={internal} editSla={editSla} />}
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
                  <div className="min-w-0">
                    <div className="text-xs text-gray-500">
                      <span className="font-medium text-gray-800">{requester(round, universityCode, internal)}</span> asked {formatDateTime(round.requested_at)}
                      {round.version && ` on ${round.version}`}
                      {round.addressed_at && ` · addressed ${formatDateTime(round.addressed_at)}`}
                      {round.addressed_version && ` in ${round.addressed_version}`}
                    </div>
                    <p className="mt-0.5 whitespace-pre-wrap text-gray-700">{round.reason}</p>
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

function ActiveRequest({ round, universityCode, internal, editSla }: { round: RequestRound; universityCode: string; internal: boolean; editSla: EditSla | null }) {
  const fromUniversity = round.requested_by === "university";
  const who = requester(round, universityCode, internal);
  const title = fromUniversity ? `${who} requested edits` : round.requested_by === "csi_team" ? "CSI sent it back to the content team" : "CSI Head requested changes";
  const nextStep = fromUniversity
    ? internal
      ? round.state === "with_csi_head"
        ? "The revision is with the CSI Head. The university sees it once it's approved."
        : "Update the document to address this, then send the revision to the university (or ask the CSI Head first)."
      : "CSI is revising the document. You'll be notified when the revision is ready."
    : round.requested_by === "csi_team"
      ? "Fix what was found in testing, then hand it back to CSI with the beta link."
      : "Update the document to address this, then ask the CSI Head again.";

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
      <blockquote className={cx("mx-4 mb-3 rounded-md border-l-4 bg-white px-4 py-3 text-sm text-gray-900 shadow-sm", fromUniversity ? "border-amber-400" : "border-orange-400")}>
        <p className="whitespace-pre-wrap">{round.reason}</p>
      </blockquote>
      <p className="px-4 pb-3 text-xs text-gray-600">{nextStep}</p>
    </motion.section>
  );
}
