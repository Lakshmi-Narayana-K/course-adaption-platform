import { ExternalLink, KeyRound } from "lucide-react";
import { useState } from "react";

import { api } from "../api/client";
import type { ContentStage, RolloutDetail } from "../api/types";
import { useCan } from "../auth/AuthContext";
import { formatDateTime, timeSince } from "../lib/format";
import { errorMessage } from "../lib/useApi";
import { Button, Card, ErrorBanner, Field, Select, TextArea } from "./ui";

const STAGES: { value: ContentStage; label: string }[] = [
  { value: "course_creation", label: "Course creation" },
  { value: "content_loading", label: "Content loading" },
  { value: "fixing_issues", label: "Fixing issues from testing" },
];

/** Internal view of the content phase: who has it, what they're doing, and the beta to test. */
export function ContentPanel({ rollout, onChanged }: { rollout: RolloutDetail; onChanged: () => Promise<void> }) {
  const can = useCan();
  const [stage, setStage] = useState<string>(rollout.content_stage || "");
  const [note, setNote] = useState("");
  const [access, setAccess] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  if (!rollout.content_team) return null;
  const canUpdateStage = can("prepare_content") && rollout.status === "with_content_team";

  const run = async (work: () => Promise<void>) => {
    setBusy(true);
    setError(null);
    try {
      await work();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const updateStage = () =>
    run(async () => {
      await api.post(`/rollouts/${rollout.id}/content-stage/`, { stage, note });
      setNote("");
      await onChanged();
    });

  const reveal = () =>
    run(async () => {
      const data = await api.get<{ beta_access: string }>(`/rollouts/${rollout.id}/beta-access/`);
      setAccess(data.beta_access);
    });

  return (
    <Card title="Content team">
      <div className="space-y-3 text-sm">
        <ErrorBanner message={error} />
        <div>
          <div className="font-medium text-gray-900">{rollout.content_team.name}</div>
          <div className="text-xs text-gray-500">
            Handed over {formatDateTime(rollout.handed_to_content_at)}
            {rollout.status === "with_content_team" && ` · with them for ${timeSince(rollout.status_changed_at)}`}
          </div>
        </div>
        {rollout.status === "with_content_team" && rollout.content_stage_display && (
          <div>
            <span className="text-xs uppercase tracking-wide text-gray-400">Stage</span>
            <div className="text-gray-800">{rollout.content_stage_display}</div>
          </div>
        )}
        {canUpdateStage && (
          <div className="space-y-2 rounded-md border border-gray-100 p-3">
            <Field label="Update stage">
              <Select aria-label="Content stage" value={stage} onChange={(event) => setStage(event.target.value)} options={STAGES} />
            </Field>
            <Field label="Note for CSI (optional)">
              <TextArea aria-label="Stage note" rows={2} value={note} onChange={(event) => setNote(event.target.value)} />
            </Field>
            <div className="flex justify-end">
              <Button busy={busy} disabled={!stage || (stage === rollout.content_stage && !note.trim())} onClick={() => void updateStage()}>
                Update stage
              </Button>
            </div>
          </div>
        )}
        {rollout.beta_url && (
          <div className="space-y-1.5">
            <span className="text-xs uppercase tracking-wide text-gray-400">Beta for testing</span>
            <a href={rollout.beta_url} target="_blank" rel="noreferrer noopener" className="flex items-center gap-1 break-all text-blue-600 hover:underline">
              {rollout.beta_url} <ExternalLink className="size-3.5 shrink-0" />
            </a>
            {rollout.ready_for_testing_at && <div className="text-xs text-gray-500">Handed back {formatDateTime(rollout.ready_for_testing_at)}</div>}
            {access !== null ? (
              <pre className="whitespace-pre-wrap break-words rounded-md bg-gray-50 px-3 py-2 font-mono text-xs text-gray-800">{access}</pre>
            ) : rollout.can_reveal_beta_access ? (
              <Button variant="secondary" busy={busy} onClick={() => void reveal()}>
                <KeyRound className="size-4" /> Show test access
              </Button>
            ) : (
              rollout.has_beta_access && <p className="text-xs text-gray-500">Test access is visible only to the coordinator and the content team.</p>
            )}
          </div>
        )}
      </div>
    </Card>
  );
}
