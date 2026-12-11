import { Check } from "lucide-react";
import { useState } from "react";

import type { ContentStage, RolloutDetail } from "../api/types";
import { formatDateTime } from "../lib/format";
import { cx } from "../lib/tremor/cx";
import { Button, CONTENT_STAGE_LABELS, TextArea } from "./ui";

const STAGES = Object.keys(CONTENT_STAGE_LABELS) as ContentStage[];

/**
 * The content team's sub-steps as one vertical stepper. Members click a stage to move to it (or the
 * current one to post an update); everyone else sees it read-only with the latest note.
 * "Fixing issues" is entered only when CSI sends the rollout back from testing.
 */
export function ContentStageStepper({
  rollout,
  editable,
  busy,
  onSubmit,
}: {
  rollout: RolloutDetail;
  editable: boolean;
  busy: boolean;
  onSubmit: (stage: ContentStage, note: string) => Promise<void>;
}) {
  const current = rollout.content_stage || "course_creation";
  const currentIndex = STAGES.indexOf(current);
  const [selected, setSelected] = useState<ContentStage | null>(null);
  const [note, setNote] = useState("");

  const selectable = (stage: ContentStage) => editable && (stage !== "fixing_issues" || current === "fixing_issues");
  const submit = async () => {
    if (!selected) return;
    await onSubmit(selected, note.trim());
    setSelected(null);
    setNote("");
  };

  return (
    <ol className="relative space-y-1" aria-label="Content stage">
      {STAGES.map((stage, position) => {
        const done = position < currentIndex;
        const active = stage === current;
        const fixing = stage === "fixing_issues";
        const open = selected === stage;
        const clickable = selectable(stage);
        return (
          <li key={stage} aria-current={active ? "step" : undefined}>
            <button
              type="button"
              disabled={!clickable}
              onClick={() => setSelected(open ? null : stage)}
              className={cx(
                "flex w-full items-center gap-2.5 rounded-md px-2 py-1.5 text-left text-sm",
                clickable && "hover:bg-gray-50",
                active && "font-semibold text-gray-900",
                done && "text-gray-600",
                !active && !done && "text-gray-400",
                open && "bg-gray-50",
              )}
            >
              <span
                className={cx(
                  "flex size-5 shrink-0 items-center justify-center rounded-full border-2",
                  active && (fixing ? "border-amber-500 bg-amber-500" : "border-teal-600 bg-teal-600"),
                  done && "border-teal-600 text-teal-600",
                  !active && !done && "border-gray-300",
                )}
              >
                {done ? <Check className="size-3" /> : active ? <span className="size-1.5 rounded-full bg-white" /> : null}
              </span>
              <span className="flex flex-col">
                {CONTENT_STAGE_LABELS[stage]}
                {fixing && !active && <span className="text-[11px] font-normal text-gray-400">Starts when CSI sends it back from sequence & slot review</span>}
              </span>
            </button>
            {active && rollout.content_stage_note && !open && (
              <div className="ml-9 mt-0.5 border-l-2 border-gray-200 pl-2.5 text-xs text-gray-600">
                “{rollout.content_stage_note.note}”
                <div className="mt-0.5 text-gray-400">
                  {rollout.content_stage_note.by.full_name} · {formatDateTime(rollout.content_stage_note.at)}
                </div>
              </div>
            )}
            {open && (
              <div className="ml-9 mt-1 space-y-2">
                <TextArea
                  aria-label="Stage note"
                  rows={2}
                  placeholder={active ? "What's the progress?" : "Note for CSI (optional)"}
                  value={note}
                  onChange={(event) => setNote(event.target.value)}
                  autoFocus
                />
                <div className="flex justify-end gap-2">
                  <Button variant="secondary" onClick={() => setSelected(null)}>
                    Cancel
                  </Button>
                  <Button busy={busy} disabled={active && !note.trim()} onClick={() => void submit()}>
                    {active ? "Post update" : `Move to ${CONTENT_STAGE_LABELS[stage]}`}
                  </Button>
                </div>
              </div>
            )}
          </li>
        );
      })}
    </ol>
  );
}
