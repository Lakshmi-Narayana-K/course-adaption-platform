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
  beta_url?: string;
  beta_access?: string;
  prod_url?: string;
  prod_access?: string;
  edits?: string[];
}

const PUSH_ACTIONS = new Set(["ready_for_testing", "push_to_production"]);
const EDIT_POINT_ACTIONS = new Set(["request_edits", "request_beta_changes"]);
const SECONDARY_ACTIONS = new Set(["request_changes", "request_edits", "request_content_fixes", "submit_to_csi_head", "request_beta_changes", "record_beta_approval"]);

const HINTS: Record<string, string> = {
  submit_to_csi_head: "The rollout waits for the CSI Head. The university sees the revision only after the Head approves.",
  hand_over_to_content: "Only the chosen team's members see this rollout. They build the content from the approved document and hand it back for testing.",
  ready_for_testing: "CSI tests the beta. Logins are stored encrypted and shown only to the coordinator and your team.",
  push_to_production: "CSI checks the course on production and marks it Live. Production logins are shared with CSI, and with the university once it's live.",
  share_beta_with_university: "The university gets the beta link and logins. They approve it or request changes; production waits for their approval.",
  approve_beta: "The content team can then push it to production. CSI checks it there before it goes live.",
  request_beta_changes: "CSI receives these, replies in the comments and passes them on to the content team. You'll see what was addressed when the updated beta is shared.",
  record_beta_approval: "Use when the university approved the beta outside the platform. Say who approved and how; the university sees this note.",
  request_content_fixes: "Only the content team and CSI see this note. The university's own points stay attached for the content team.",
  go_live: "Mark Live once the production check is done. The university sees the production link and logins from then on.",
};

/** Renders one button per allowed transition; asks for a reason, team or beta link when needed. */
export function TransitionActions({
  actions,
  onSubmit,
  warnings = {},
  defaultReasons = {},
}: {
  actions: AvailableAction[];
  onSubmit: (payload: TransitionPayload) => Promise<void>;
  /** Shown in the dialog of the matching action without blocking it. */
  warnings?: Record<string, string>;
  /** Pre-filled, editable reason of the matching action. */
  defaultReasons?: Record<string, string>;
}) {
  const can = useCan();
  const [pending, setPending] = useState<AvailableAction | null>(null);
  const [reason, setReason] = useState("");
  const [teamId, setTeamId] = useState("");
  const [edits, setEdits] = useState<string[]>([""]);
  const [envUrl, setEnvUrl] = useState("");
  const [envAccess, setEnvAccess] = useState("");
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
    setReason(defaultReasons[next.action] ?? "");
    setTeamId("");
    setEnvUrl("");
    setEnvAccess("");
    setEdits([""]);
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
        ...(action === "ready_for_testing" && { beta_url: envUrl.trim(), beta_access: envAccess }),
        ...(action === "push_to_production" && { prod_url: envUrl.trim(), prod_access: envAccess }),
        ...(EDIT_POINT_ACTIONS.has(action ?? "") && { edits: filledEdits(edits) }),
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
    ((EDIT_POINT_ACTIONS.has(action ?? "") ? !filledEdits(edits).length : pending.requires_reason && !reason.trim()) || (action === "hand_over_to_content" && !teamId) || (PUSH_ACTIONS.has(action ?? "") && !envUrl.trim()));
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
      <Modal open={pending !== null} title={pending?.label ?? ""} onClose={() => setPending(null)} wide={EDIT_POINT_ACTIONS.has(action ?? "")}>
        <div className="space-y-3">
          <ErrorBanner message={error} />
          {hint && <p className="rounded-md bg-blue-50 px-3 py-2 text-sm text-blue-800">{hint}</p>}
          {action && warnings[action] && <p className="rounded-md bg-amber-50 px-3 py-2 text-sm text-amber-800">{warnings[action]}</p>}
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
          {PUSH_ACTIONS.has(action ?? "") && (
            <>
              <Field label={action === "push_to_production" ? "Production link (required)" : "Beta link (required)"}>
                <Input
                  aria-label={action === "push_to_production" ? "Production link" : "Beta link"}
                  type="url"
                  placeholder="https://"
                  value={envUrl}
                  onChange={(event) => setEnvUrl(event.target.value)}
                />
              </Field>
              <Field label="Logins (optional)" hint="Logins or passwords CSI needs to test. Leave empty to keep what was shared before.">
                <TextArea aria-label="Test access" value={envAccess} onChange={(event) => setEnvAccess(event.target.value)} autoComplete="off" />
              </Field>
            </>
          )}
          {EDIT_POINT_ACTIONS.has(action ?? "") ? (
            <EditPointsField edits={edits} onChange={setEdits} />
          ) : (
            <Field label={pending?.requires_reason ? "Reason (required)" : "Note (optional)"}>
              <TextArea value={reason} onChange={(event) => setReason(event.target.value)} />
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
