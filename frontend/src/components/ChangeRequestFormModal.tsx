import { useState } from "react";

import { api } from "../api/client";
import type { ChangeRequest, Rollout, Team, UserBrief } from "../api/types";
import { useAuth, useCurrentUser } from "../auth/AuthContext";
import { isCsi } from "../lib/format";
import { errorMessage, useApi } from "../lib/useApi";
import { Button, ErrorBanner, Field, Input, Modal, Select, TextArea } from "./ui";

export function ChangeRequestFormModal({
  open,
  onClose,
  onCreated,
  rollouts,
  defaultRolloutId,
}: {
  open: boolean;
  onClose: () => void;
  onCreated: (request: ChangeRequest) => void;
  rollouts: Rollout[];
  defaultRolloutId?: string;
}) {
  const user = useCurrentUser();
  const { meta } = useAuth();
  const csi = isCsi(user.role);
  const teams = useApi(() => (csi ? api.get<Team[]>("/teams/") : Promise.resolve([])), [csi]);
  const people = useApi(() => (csi ? api.get<UserBrief[]>("/users/") : Promise.resolve([])), [csi]);

  const [rolloutId, setRolloutId] = useState(defaultRolloutId ?? "");
  const [requestType, setRequestType] = useState("syllabus_edit");
  const [target, setTarget] = useState("");
  const [description, setDescription] = useState("");
  const [priority, setPriority] = useState("medium");
  const [source, setSource] = useState("university");
  const [currentHours, setCurrentHours] = useState("");
  const [proposedHours, setProposedHours] = useState("");
  const [classroomHours, setClassroomHours] = useState("");
  const [selfLearningHours, setSelfLearningHours] = useState("");
  const [ownerId, setOwnerId] = useState("");
  const [contentId, setContentId] = useState("");
  const [teamIds, setTeamIds] = useState<string[]>([]);
  const [onBehalfOf, setOnBehalfOf] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const isSlot = requestType === "slot_feasibility";
  const splitTotal = Number(classroomHours || 0) + Number(selfLearningHours || 0);
  const splitMismatch = isSlot && classroomHours !== "" && selfLearningHours !== "" && proposedHours !== "" && Math.abs(splitTotal - Number(proposedHours)) > 0.01;
  const reviewable = rollouts.filter((rollout) => ["base_shared", "in_review", "adopted_as_is", "university_approved", "changes_needed"].includes(rollout.status));

  const toggleTeam = (id: string) => setTeamIds((current) => (current.includes(id) ? current.filter((value) => value !== id) : [...current, id]));

  const save = async () => {
    setBusy(true);
    setError(null);
    const payload: Record<string, unknown> = {
      rollout_id: rolloutId,
      request_type: requestType,
      target_module_or_topic: target,
      description,
      priority,
    };
    if (isSlot) {
      Object.assign(payload, {
        current_hours: currentHours || null,
        proposed_hours: proposedHours || null,
        proposed_classroom_hours: classroomHours || null,
        proposed_self_learning_hours: selfLearningHours || null,
      });
    }
    if (csi) {
      Object.assign(payload, {
        source,
        on_behalf_of: onBehalfOf,
        owner_id: ownerId ? Number(ownerId) : undefined,
        assigned_content_id: contentId ? Number(contentId) : undefined,
        involved_team_ids: teamIds.length ? teamIds : undefined,
      });
    }
    try {
      onCreated(await api.post<ChangeRequest>("/change-requests/", payload));
      onClose();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const choices = (name: string) => meta?.enums[name] ?? [];

  return (
    <Modal open={open} title="Log change request" onClose={onClose} wide>
      <div className="space-y-3">
        <ErrorBanner message={error} />
        <Field label="Rollout (university · course · term)">
          <Select
            value={rolloutId}
            onChange={(event) => setRolloutId(event.target.value)}
            placeholder="Select rollout"
            options={reviewable.map((rollout) => ({
              value: rollout.id,
              label: `${rollout.university.code} · ${rollout.course.code} · ${rollout.term.code}`,
            }))}
          />
        </Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Request type">
            <Select value={requestType} onChange={(event) => setRequestType(event.target.value)} options={choices("RequestType")} />
          </Field>
          <Field label="Priority">
            <Select value={priority} onChange={(event) => setPriority(event.target.value)} options={choices("Priority")} />
          </Field>
        </div>
        <Field label="Module / topic">
          <Input value={target} onChange={(event) => setTarget(event.target.value)} placeholder="e.g. Dynamic Programming" />
        </Field>
        <Field label="Description">
          <TextArea rows={4} value={description} onChange={(event) => setDescription(event.target.value)} />
        </Field>
        {isSlot && (
          <div className="rounded-md border border-amber-200 bg-amber-50 p-3">
            <div className="mb-2 text-xs font-semibold text-amber-800">Slot feasibility</div>
            <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
              <Field label="Current hours">
                <Input type="number" min="0" step="0.5" value={currentHours} onChange={(event) => setCurrentHours(event.target.value)} />
              </Field>
              <Field label="Proposed hours">
                <Input type="number" min="0" step="0.5" value={proposedHours} onChange={(event) => setProposedHours(event.target.value)} />
              </Field>
              <Field label="Classroom">
                <Input type="number" min="0" step="0.5" value={classroomHours} onChange={(event) => setClassroomHours(event.target.value)} />
              </Field>
              <Field label="Self-learning">
                <Input type="number" min="0" step="0.5" value={selfLearningHours} onChange={(event) => setSelfLearningHours(event.target.value)} />
              </Field>
            </div>
            {splitMismatch && <p className="mt-2 text-xs text-rose-600">Classroom + self-learning must equal the proposed hours.</p>}
          </div>
        )}
        {csi && (
          <div className="space-y-3 rounded-md border border-slate-200 p-3">
            <div className="grid grid-cols-2 gap-3">
              <Field label="Source">
                <Select value={source} onChange={(event) => setSource(event.target.value)} options={choices("RequestSource")} />
              </Field>
              <Field label="On behalf of">
                <Input value={onBehalfOf} onChange={(event) => setOnBehalfOf(event.target.value)} placeholder="e.g. Dean (AUR)" />
              </Field>
              <Field label="CSI owner">
                <Select
                  value={ownerId}
                  onChange={(event) => setOwnerId(event.target.value)}
                  placeholder="Rollout coordinator"
                  options={(people.data ?? []).filter((person) => person.role === "csi_coordinator").map((person) => ({ value: String(person.id), label: person.full_name }))}
                />
              </Field>
              <Field label="Content assignee">
                <Select
                  value={contentId}
                  onChange={(event) => setContentId(event.target.value)}
                  placeholder="Unassigned"
                  options={(people.data ?? []).filter((person) => person.role === "content").map((person) => ({ value: String(person.id), label: person.full_name }))}
                />
              </Field>
            </div>
            <Field label="Involved teams" hint="Defaults to CSI & Infra + Content.">
              <div className="flex flex-wrap gap-3">
                {(teams.data ?? []).map((team) => (
                  <label key={team.id} className="flex items-center gap-1.5 text-sm">
                    <input type="checkbox" checked={teamIds.includes(team.id)} onChange={() => toggleTeam(team.id)} />
                    {team.name}
                  </label>
                ))}
              </div>
            </Field>
          </div>
        )}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button busy={busy} disabled={!rolloutId || !description.trim() || splitMismatch} onClick={save}>
            Log request
          </Button>
        </div>
      </div>
    </Modal>
  );
}
