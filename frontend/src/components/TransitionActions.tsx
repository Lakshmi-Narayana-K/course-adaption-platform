import { useState, type ReactNode } from "react";

import type { AvailableAction } from "../api/types";
import { useCurrentUser } from "../auth/AuthContext";
import { errorMessage } from "../lib/useApi";
import { Button, ErrorBanner, Field, Input, Modal, TextArea } from "./ui";

export interface TransitionPayload {
  action: string;
  reason: string;
  on_behalf_of: string;
}

const DANGER_ACTIONS = new Set(["decline", "withdraw", "request_more_changes", "return_to_content", "conflict_requires_change"]);

/** Renders one button per allowed transition; asks for a reason when the workflow requires it. */
export function TransitionActions({
  actions,
  onSubmit,
  extraFields,
}: {
  actions: AvailableAction[];
  onSubmit: (payload: TransitionPayload) => Promise<void>;
  extraFields?: (action: AvailableAction) => ReactNode;
}) {
  const user = useCurrentUser();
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

  return (
    <>
      <div className="flex flex-wrap gap-2">
        {actions.map((action) => (
          <Button key={action.action} variant={DANGER_ACTIONS.has(action.action) ? "secondary" : "primary"} onClick={() => open(action)}>
            {action.label}
          </Button>
        ))}
      </div>
      <Modal open={pending !== null} title={pending?.label ?? ""} onClose={() => setPending(null)}>
        <div className="space-y-3">
          <ErrorBanner message={error} />
          <Field label={pending?.requires_reason ? "Reason (required)" : "Note (optional)"}>
            <TextArea value={reason} onChange={(event) => setReason(event.target.value)} />
          </Field>
          {user.role === "csi_coordinator" && (
            <Field label="On behalf of (optional)" hint="Record the university or team member this action represents.">
              <Input value={onBehalfOf} onChange={(event) => setOnBehalfOf(event.target.value)} placeholder="e.g. Dean (CDU)" />
            </Field>
          )}
          {pending && extraFields?.(pending)}
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setPending(null)}>
              Cancel
            </Button>
            <Button busy={busy} disabled={pending?.requires_reason && !reason.trim()} onClick={submit}>
              Confirm
            </Button>
          </div>
        </div>
      </Modal>
    </>
  );
}
