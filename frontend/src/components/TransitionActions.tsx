import { useState, type ReactNode } from "react";

import type { AvailableAction } from "../api/types";
import { useCan } from "../auth/AuthContext";
import { errorMessage } from "../lib/useApi";
import { Button, ErrorBanner, Field, Input, Modal, TextArea } from "./ui";

export interface TransitionPayload {
  action: string;
  reason: string;
  on_behalf_of: string;
}

const SECONDARY_ACTIONS = new Set(["reject", "request_changes", "send_back", "send_back_share"]);

/** Renders one button per allowed transition; asks for a reason when the workflow requires it. */
export function TransitionActions({
  actions,
  onSubmit,
  extraFields,
  canConfirm,
}: {
  actions: AvailableAction[];
  onSubmit: (payload: TransitionPayload) => Promise<void>;
  extraFields?: (action: AvailableAction) => ReactNode;
  canConfirm?: (action: AvailableAction) => boolean;
}) {
  const can = useCan();
  const [pending, setPending] = useState<AvailableAction | null>(null);
  const [reason, setReason] = useState("");
  const [onBehalfOf, setOnBehalfOf] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!actions.length) return null;

  const open = (action: AvailableAction) => {
    setPending(action);
    setReason("");
    setOnBehalfOf("");
    setError(null);
  };

  const submit = async () => {
    if (!pending) return;
    setBusy(true);
    setError(null);
    try {
      await onSubmit({ action: pending.action, reason, on_behalf_of: onBehalfOf });
      setPending(null);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const blocked = pending !== null && ((pending.requires_reason && !reason.trim()) || (canConfirm ? !canConfirm(pending) : false));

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
          {pending?.needs_head_approval && (
            <p className="rounded-md bg-violet-50 px-3 py-2 text-sm text-violet-800">This goes to the CSI Head for approval. The university is told only after the Head approves.</p>
          )}
          {pending && extraFields?.(pending)}
          <Field label={pending?.requires_reason ? "Reason (required)" : "Note (optional)"}>
            <TextArea value={reason} onChange={(event) => setReason(event.target.value)} />
          </Field>
          {can("act_on_behalf") && (
            <Field label="On behalf of (optional)" hint="When you are recording this for a university contact.">
              <Input value={onBehalfOf} onChange={(event) => setOnBehalfOf(event.target.value)} placeholder="e.g. Dean (CDU)" />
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
