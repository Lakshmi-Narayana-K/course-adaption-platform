import { ExternalLink, Pencil } from "lucide-react";
import { useState } from "react";

import { api } from "../api/client";
import type { ContentStage, RolloutDetail } from "../api/types";
import { useCan } from "../auth/AuthContext";
import { formatDateTime, timeSince } from "../lib/format";
import { errorMessage } from "../lib/useApi";
import { ContentStageStepper } from "./ContentStage";
import { Button, Card, ErrorBanner, Field, Input } from "./ui";

/** Internal view of the content phase: assigned team, stage stepper, learning.ccbp link, and Prod Sequence. */
export function ContentPanel({ rollout, onChanged }: { rollout: RolloutDetail; onChanged: () => Promise<void> }) {
  const can = useCan();
  const [busy, setBusy] = useState(false);
  const [editingLinks, setEditingLinks] = useState(false);
  const [learningUrl, setLearningUrl] = useState(rollout.learning_portal_url ?? "");
  const [prodSeqUrl, setProdSeqUrl] = useState(rollout.prod_sequence_url ?? "");
  const [error, setError] = useState<string | null>(null);
  if (!rollout.content_team) return null;

  const canUpdateStage = can("prepare_content") && rollout.status === "with_content_team";
  const canEditLinks = can("manage_rollouts") || canUpdateStage;

  const updateStage = async (stage: ContentStage, note: string) => {
    setBusy(true);
    setError(null);
    try {
      await api.post(`/rollouts/${rollout.id}/content-stage/`, { stage, note });
      await onChanged();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const openLinksEditor = () => {
    setLearningUrl(rollout.learning_portal_url ?? "");
    setProdSeqUrl(rollout.prod_sequence_url ?? "");
    setError(null);
    setEditingLinks(true);
  };

  const saveLinks = async () => {
    setBusy(true);
    setError(null);
    try {
      await api.patch(`/rollouts/${rollout.id}/`, {
        learning_portal_url: learningUrl.trim(),
        prod_sequence_url: prodSeqUrl.trim(),
      });
      setEditingLinks(false);
      await onChanged();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card
      title="Content & Prod Sequence"
      actions={
        canEditLinks && !editingLinks ? (
          <Button variant="ghost" onClick={openLinksEditor}>
            <Pencil className="size-3.5" /> Links
          </Button>
        ) : undefined
      }
    >
      <div className="space-y-3 text-sm">
        <ErrorBanner message={error} />
        <div>
          <div className="font-medium text-gray-900">{rollout.content_team.name}</div>
          <div className="text-xs text-gray-500">
            Handed over {formatDateTime(rollout.handed_to_content_at)}
            {rollout.status === "with_content_team" && ` · with them for ${timeSince(rollout.status_changed_at)}`}
          </div>
        </div>
        {rollout.status === "with_content_team" && (
          <ContentStageStepper rollout={rollout} editable={canUpdateStage} busy={busy} onSubmit={updateStage} />
        )}
        {editingLinks && (
          <div className="space-y-2.5 border-t border-gray-100 pt-3">
            <Field label="learning.ccbp course link">
              <Input
                aria-label="learning.ccbp course link"
                type="url"
                placeholder="https://learning.ccbp.in/course/…"
                value={learningUrl}
                onChange={(event) => setLearningUrl(event.target.value)}
              />
            </Field>
            <Field label="Prod Sequence sheet link">
              <Input
                aria-label="Prod Sequence sheet link"
                type="url"
                placeholder="https://docs.google.com/spreadsheets/d/…"
                value={prodSeqUrl}
                onChange={(event) => setProdSeqUrl(event.target.value)}
              />
            </Field>
            <div className="flex justify-end gap-2">
              <Button variant="secondary" onClick={() => setEditingLinks(false)}>
                Cancel
              </Button>
              <Button busy={busy} onClick={() => void saveLinks()}>
                Save links
              </Button>
            </div>
          </div>
        )}
        {(rollout.learning_portal_url || rollout.prod_sequence_url) && (
          <div className="space-y-2.5 border-t border-gray-100 pt-3">
            {rollout.learning_portal_url && (
              <div>
                <div className="text-xs font-medium uppercase tracking-wide text-gray-500">learning.ccbp</div>
                <a
                  href={rollout.learning_portal_url}
                  target="_blank"
                  rel="noreferrer noopener"
                  className="mt-0.5 flex items-center gap-1 break-all text-blue-600 hover:underline"
                >
                  {rollout.learning_portal_url} <ExternalLink className="size-3.5 shrink-0" />
                </a>
              </div>
            )}
            {rollout.prod_sequence_url && (
              <div>
                <div className="flex items-baseline justify-between gap-2">
                  <span className="text-xs font-medium uppercase tracking-wide text-gray-500">Prod Sequence</span>
                  {rollout.prod_sequence_submitted_at && (
                    <span className="text-xs text-gray-400">{formatDateTime(rollout.prod_sequence_submitted_at)}</span>
                  )}
                </div>
                <a
                  href={rollout.prod_sequence_url}
                  target="_blank"
                  rel="noreferrer noopener"
                  className="mt-0.5 flex items-center gap-1 break-all text-blue-600 hover:underline"
                >
                  {rollout.prod_sequence_url} <ExternalLink className="size-3.5 shrink-0" />
                </a>
              </div>
            )}
            {(rollout.estimated_slots_required || rollout.available_slots_note) && (
              <div className="flex flex-wrap gap-3 pt-1 text-xs text-gray-600">
                {rollout.estimated_slots_required && (
                  <span>
                    Estimated slots: <strong className="text-gray-900">{rollout.estimated_slots_required}</strong>
                  </span>
                )}
                {rollout.available_slots_note && (
                  <span>
                    Slot fit note: <strong className="text-gray-900">{rollout.available_slots_note}</strong>
                  </span>
                )}
              </div>
            )}
          </div>
        )}
      </div>
    </Card>
  );
}

/** Internal view of the Program Ops / TeachOS loading stage. */
export function ProgramOpsPanel({ rollout }: { rollout: RolloutDetail }) {
  if (!rollout.handed_to_program_ops_at && !rollout.teachos_loaded_at) return null;
  return (
    <Card title="Program Ops · TeachOS">
      <dl className="space-y-2 text-sm">
        {rollout.handed_to_program_ops_at && (
          <div>
            <dt className="text-xs uppercase tracking-wide text-gray-400">Handed to Program Ops</dt>
            <dd className="mt-0.5 text-gray-800">
              {formatDateTime(rollout.handed_to_program_ops_at)}
              {rollout.status === "with_program_ops" && (
                <span className="text-xs text-gray-500"> · waiting {timeSince(rollout.status_changed_at)}</span>
              )}
            </dd>
          </div>
        )}
        {rollout.available_slots_note && (
          <div>
            <dt className="text-xs uppercase tracking-wide text-gray-400">CSI slot note</dt>
            <dd className="mt-0.5 text-gray-800">{rollout.available_slots_note}</dd>
          </div>
        )}
        {rollout.teachos_loaded_at && (
          <div>
            <dt className="text-xs uppercase tracking-wide text-gray-400">Loaded in TeachOS</dt>
            <dd className="mt-0.5 text-gray-800">{formatDateTime(rollout.teachos_loaded_at)}</dd>
          </div>
        )}
        {rollout.teachos_reference && (
          <div>
            <dt className="text-xs uppercase tracking-wide text-gray-400">TeachOS reference</dt>
            <dd className="mt-0.5 font-mono text-xs text-gray-800">{rollout.teachos_reference}</dd>
          </div>
        )}
      </dl>
    </Card>
  );
}
