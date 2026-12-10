import { useEffect, useState } from "react";

import { api } from "../api/client";
import type { AvailableAction, ContentTeam } from "../api/types";
import { useCan } from "../auth/AuthContext";
import { errorMessage } from "../lib/useApi";
import { Button, ErrorBanner, Field, Input, Modal, Select, TextArea } from "./ui";

export interface TransitionPayload {
  action: string;
  reason: string;
  content_team_id?: string;
  beta_url?: string;
  beta_access?: string;
}

const SECONDARY_ACTIONS = new Set(["request_changes", "request_edits", "request_content_fixes", "submit_to_csi_head"]);

const HINTS: Record<string, string> = {
  submit_to_csi_head: "The rollout waits for the CSI Head. The university sees the revision only after the Head approves.",
  hand_over_to_content: "Only the chosen team's members see this rollout. They build the content from the approved document and hand it back for testing.",
  ready_for_testing: "CSI tests the beta. Access details are stored encrypted and shown only to the coordinator and your team.",
  share_beta_with_university: "Record that the university is reviewing the beta (shared outside the platform). Their portal keeps showing their approval until Live.",
  go_live: "Mark Live once testing is done, and the university has confirmed if it reviewed the beta.",
};

/** Renders one button per allowed transition; asks for a reason, team or beta link when needed. */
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
  const [teamId, setTeamId] = useState("");
  const [betaUrl, setBetaUrl] = useState("");
  const [betaAccess, setBetaAccess] = useState("");
  const [teams, setTeams] = useState<ContentTeam[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const action = pending?.action;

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
    setReason("");
    setTeamId("");
    setBetaUrl("");
    setBetaAccess("");
    setError(null);
  };

  const submit = async () => {
    if (!pending) return;
    setBusy(true);
    setError(null);
    try {
      await onSubmit({
        action: pending.action,
        reason,
        ...(action === "hand_over_to_content" && { content_team_id: teamId }),
        ...(action === "ready_for_testing" && { beta_url: betaUrl.trim(), beta_access: betaAccess }),
      });
      setPending(null);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const blocked =
    pending !== null &&
    ((pending.requires_reason && !reason.trim()) || (action === "hand_over_to_content" && !teamId) || (action === "ready_for_testing" && !betaUrl.trim()));
  const team = teams?.find((item) => item.id === teamId);
  const hint = action && (action !== "submit_to_csi_head" || !can("approve_outgoing")) ? HINTS[action] : undefined;

  return (
    <>
      <div className="flex flex-wrap gap-2">
        {actions.map((item) => (
          <Button key={item.action} variant={SECONDARY_ACTIONS.has(item.action) ? "secondary" : "primary"} onClick={() => open(item)}>
            {item.label}
          </Button>
        ))}
      </div>
      <Modal open={pending !== null} title={pending?.label ?? ""} onClose={() => setPending(null)}>
        <div className="space-y-3">
          <ErrorBanner message={error} />
          {hint && <p className="rounded-md bg-blue-50 px-3 py-2 text-sm text-blue-800">{hint}</p>}
          {action === "hand_over_to_content" && (
            <Field label="Content team (required)" hint={team ? `Members: ${team.members.map((member) => member.full_name).join(", ") || "none yet"}` : undefined}>
              <Select
                aria-label="Content team"
                value={teamId}
                onChange={(event) => setTeamId(event.target.value)}
                placeholder={teams ? "Choose a team" : "Loading teams…"}
                options={(teams ?? []).map((item) => ({ value: item.id, label: item.name }))}
              />
            </Field>
          )}
          {action === "ready_for_testing" && (
            <>
              <Field label="Beta link (required)">
                <Input aria-label="Beta link" type="url" placeholder="https://" value={betaUrl} onChange={(event) => setBetaUrl(event.target.value)} />
              </Field>
              <Field label="Test access (optional)" hint="Logins or passwords CSI needs. Leave empty to keep what was shared before.">
                <TextArea aria-label="Test access" value={betaAccess} onChange={(event) => setBetaAccess(event.target.value)} autoComplete="off" />
              </Field>
            </>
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
