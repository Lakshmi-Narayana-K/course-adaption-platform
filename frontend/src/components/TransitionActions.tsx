import { useState } from "react";

import type { AvailableAction } from "../api/types";
import { useCan } from "../auth/AuthContext";
import { errorMessage } from "../lib/useApi";
import { Button, ErrorBanner, Field, Modal, TextArea } from "./ui";

export interface TransitionPayload {
  action: string;
  reason: string;
}

const SECONDARY_ACTIONS = new Set(["request_changes", "request_edits"]);

/** Renders one button per allowed transition; asks for a reason when the workflow requires it. */
export function TransitionActions({
  actions,
  onSubmit,
}: {
  actions: AvailableAction[];
  onSubmit: (payload: TransitionPayload) => Promise<void>;
}) {
  const can = useCan();
  const [pending, setPending] = useState<AvailableAction | null>(null);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!actions.length) return null;

  const open = (action: AvailableAction) => {
    setPending(action);
    setReason("");
    setError(null);
  };

  const submit = async () => {
    if (!pending) return;
    setBusy(true);
    setError(null);
    try {
      await onSubmit({ action: pending.action, reason });
      setPending(null);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const blocked = pending !== null && pending.requires_reason && !reason.trim();

  return (
    <>
      <div className="flex flex-wrap gap-2">
        {actions.map((action) => (
          <Button key={action.action} variant={SECONDARY_ACTIONS.has(action.action) ? "secondary" : "primary"} onClick={() => open(action)}>
            {action.label}
          </Button>
        ))}
      </div>
      <Modal open={pending !== null} title={pending?.label ?? ""} onClose={() => setPending(null)}>
        <div className="space-y-3">
          <ErrorBanner message={error} />
          {pending?.action === "submit_to_csi_head" && !can("approve_outgoing") && (
            <p className="rounded-md bg-violet-50 px-3 py-2 text-sm text-violet-800">The CSI Head reviews this revision. The university sees it only after the Head approves.</p>
          )}
          <Field label={pending?.requires_reason ? "Reason (required)" : "Note (optional)"}>
            <TextArea value={reason} onChange={(event) => setReason(event.target.value)} />
          </Field>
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
