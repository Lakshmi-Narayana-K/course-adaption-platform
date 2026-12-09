import { useState } from "react";

import { api } from "../api/client";
import type { ChangeRequest, Rollout, UserBrief } from "../api/types";
import { useAuth, useCan } from "../auth/AuthContext";
import { errorMessage, useApi } from "../lib/useApi";
import { Button, ErrorBanner, Field, Input, Modal, Select, TextArea } from "./ui";

/** Rollouts that still accept requests; a live rollout is frozen. */
const OPEN_FOR_REQUESTS = new Set(["shared", "in_review", "approved"]);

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
  const { meta } = useAuth();
  const can = useCan();
  const actsForOthers = can("act_on_behalf");
  const coordinators = useApi(() => (actsForOthers ? api.get<UserBrief[]>("/users/") : Promise.resolve([])), [actsForOthers]);

  const [rolloutId, setRolloutId] = useState(defaultRolloutId ?? "");
  const [requestType, setRequestType] = useState("syllabus_edit");
  const [target, setTarget] = useState("");
  const [description, setDescription] = useState("");
  const [priority, setPriority] = useState("medium");
  const [ownerId, setOwnerId] = useState("");
  const [onBehalfOf, setOnBehalfOf] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const selectable = rollouts.filter((rollout) => OPEN_FOR_REQUESTS.has(rollout.status));
  const reopens = selectable.find((rollout) => rollout.id === rolloutId)?.status === "approved";

  const save = async () => {
    setBusy(true);
    setError(null);
    const payload: Record<string, unknown> = { rollout_id: rolloutId, request_type: requestType, target_module_or_topic: target, description, priority };
    if (actsForOthers) Object.assign(payload, { on_behalf_of: onBehalfOf, owner_id: ownerId ? Number(ownerId) : undefined });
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
    <Modal open={open} title="Raise change request" onClose={onClose} wide>
      <div className="space-y-3">
        <ErrorBanner message={error} />
        <Field label="Rollout (university · course · term)">
          <Select
            value={rolloutId}
            onChange={(event) => setRolloutId(event.target.value)}
            placeholder="Select rollout"
            options={selectable.map((rollout) => ({ value: rollout.id, label: `${rollout.university.code} · ${rollout.course.code} · ${rollout.term.code}` }))}
          />
        </Field>
        {reopens && <p className="rounded-md bg-amber-50 px-3 py-2 text-xs text-amber-800">This rollout is approved. Raising a request moves it back to In Review.</p>}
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
        {actsForOthers && (
          <div className="grid grid-cols-2 gap-3">
            <Field label="Owner">
              <Select
                value={ownerId}
                onChange={(event) => setOwnerId(event.target.value)}
                placeholder="Rollout coordinator"
                options={(coordinators.data ?? []).map((person) => ({ value: String(person.id), label: person.full_name }))}
              />
            </Field>
            <Field label="On behalf of">
              <Input value={onBehalfOf} onChange={(event) => setOnBehalfOf(event.target.value)} placeholder="e.g. Dean (AUR)" />
            </Field>
          </div>
        )}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button busy={busy} disabled={!rolloutId || !description.trim()} onClick={save}>
            Raise request
          </Button>
        </div>
      </div>
    </Modal>
  );
}
