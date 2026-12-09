import { useState } from "react";
import { Link, useParams } from "react-router-dom";

import { api } from "../api/client";
import type { ChangeRequest, CourseVersion, SlaStatus, Team, UserBrief } from "../api/types";
import { useAuth, useCurrentUser } from "../auth/AuthContext";
import { ActivityPanel } from "../components/ActivityPanel";
import { ProgressBar, type ProgressBarProps } from "../components/tremor/ProgressBar";
import { TransitionActions, type TransitionPayload } from "../components/TransitionActions";
import { Badge, Button, Card, ErrorBanner, Field, Input, Modal, PageHeader, Select, SlaPill, Spinner, StatusPill } from "../components/ui";
import { formatDate, formatDateTime, formatDuration, isCsi, labelFor, timeSince } from "../lib/format";
import { errorMessage, useApi } from "../lib/useApi";

const SLA_PROGRESS: Record<SlaStatus, ProgressBarProps["variant"]> = {
  on_track: "success",
  at_risk: "warning",
  breached: "error",
  paused: "neutral",
  met: "success",
};

export function ChangeRequestDetailPage() {
  const { requestId = "" } = useParams();
  const user = useCurrentUser();
  const { meta } = useAuth();
  const request = useApi(() => api.get<ChangeRequest>(`/change-requests/${requestId}/`), [requestId]);
  const [assigning, setAssigning] = useState(false);
  const [activityKey, setActivityKey] = useState(0);

  if (request.loading && !request.data) return <Spinner />;
  if (request.error || !request.data) return <ErrorBanner message={request.error ?? "Request not found."} />;
  const data = request.data;

  const transition = async (payload: TransitionPayload) => {
    await api.post(`/change-requests/${requestId}/transition/`, payload);
    await request.reload();
    setActivityKey((key) => key + 1);
  };

  const slaTotal = data.sla.working_days * 86400;
  const slaUsed = Math.min(100, Math.max(0, ((slaTotal - data.sla.remaining_seconds) / slaTotal) * 100));
  const isSlot = data.request_type === "slot_feasibility";

  return (
    <div className="space-y-6">
      <PageHeader
        title={
          <span className="flex items-center gap-2">
            {data.reference_code}
            <StatusPill status={data.status} label={data.status_display} />
            <SlaPill status={data.sla.status} />
          </span>
        }
        subtitle={
          <Link to={`/rollouts/${data.rollout}`} className="text-blue-600 hover:underline">
            {data.university_code} · {data.course_code} {data.course_title} · {data.term_code}
          </Link>
        }
      />

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-6 lg:col-span-2">
          <Card title={data.request_type_display}>
            {data.target_module_or_topic && <div className="mb-2 text-xs font-medium uppercase text-gray-500">{data.target_module_or_topic}</div>}
            <p className="whitespace-pre-wrap text-sm text-gray-700">{data.description}</p>
            {isSlot && (
              <div className="mt-4 grid grid-cols-2 gap-3 rounded-md bg-amber-50 p-3 text-sm md:grid-cols-4">
                <Metric label="Current hours" value={data.current_hours} />
                <Metric label="Proposed hours" value={data.proposed_hours} />
                <Metric label="Classroom" value={data.proposed_classroom_hours} />
                <Metric label="Self-learning" value={data.proposed_self_learning_hours} />
              </div>
            )}
            {data.resolution_reason && (
              <p className="mt-3 rounded-md bg-gray-50 p-2 text-sm text-gray-600">
                <span className="font-medium">Resolution note:</span> {data.resolution_reason}
              </p>
            )}
          </Card>

          {data.available_actions.length > 0 && (
            <Card title="Move this request">
              <TransitionActions
                actions={data.available_actions}
                onSubmit={transition}
                extraFields={(action) => (action.action === "mark_version_ready" && !data.resolved_in_version ? <ResolvingVersionHint rolloutId={data.rollout} /> : null)}
              />
            </Card>
          )}

          <ActivityPanel key={activityKey} scope={{ change_request: requestId }} universityId={data.university} rolloutId={data.rollout} />
        </div>

        <div className="space-y-6">
          <Card title="SLA">
            <div className="space-y-2 text-sm">
              <ProgressBar
                aria-label="SLA time used"
                value={data.sla.status === "met" ? 100 : slaUsed}
                variant={SLA_PROGRESS[data.sla.status]}
                label={data.sla.status === "met" ? "Met" : `${Math.round(slaUsed)}% used`}
              />
              <Line label="Target" value={`${data.sla.working_days} working days`} />
              <Line label="Due" value={formatDateTime(data.sla.due_at)} />
              <Line label={data.sla.remaining_seconds >= 0 ? "Remaining" : "Overdue by"} value={formatDuration(Math.abs(data.sla.remaining_seconds))} />
              {data.sla.paused_seconds > 0 && <Line label="Paused (with university)" value={formatDuration(data.sla.paused_seconds)} />}
              <Line label="In current status" value={timeSince(data.status_changed_at)} />
            </div>
          </Card>

          <Card title="Ownership" actions={isCsi(user.role) && !meta?.terminal_request_statuses.includes(data.status) && <Button variant="ghost" onClick={() => setAssigning(true)}>Edit</Button>}>
            <div className="space-y-2 text-sm">
              <Line label="CSI owner" value={data.owner?.full_name ?? "—"} />
              <Line label="Content" value={data.assigned_content?.full_name ?? "Unassigned"} />
              <Line label="Priority" value={labelFor(meta, "Priority", data.priority)} />
              <Line label="Due date" value={formatDate(data.due_date)} />
              <div>
                <div className="mb-1 text-gray-500">Involved teams</div>
                <div className="flex flex-wrap gap-1">
                  {data.involved_teams.map((team) => (
                    <Badge key={team.id} tone="indigo">
                      {team.name}
                    </Badge>
                  ))}
                </div>
              </div>
            </div>
          </Card>

          <Card title="Details">
            <div className="space-y-2 text-sm">
              <Line label="Source" value={labelFor(meta, "RequestSource", data.source)} />
              <Line label="Logged by" value={`${data.created_by.full_name}${data.on_behalf_of ? ` for ${data.on_behalf_of}` : ""}`} />
              <Line label="Logged" value={formatDateTime(data.created_at)} />
              <Line label="Rollout status" value={labelFor(meta, "RolloutStatus", data.rollout_status)} />
              <Line
                label="Resolved in"
                value={data.resolved_in_version ? `${data.resolved_in_version.version_label}${data.resolved_in_version.is_deviation_from_base ? " (deviation)" : ""}` : "—"}
              />
            </div>
          </Card>
        </div>
      </div>
      {assigning && <AssignModal request={data} onClose={() => setAssigning(false)} onSaved={() => void request.reload()} />}
    </div>
  );
}

function Metric({ label, value }: { label: string; value: string | null }) {
  return (
    <div>
      <div className="text-xs text-amber-800">{label}</div>
      <div className="font-semibold text-gray-800">{value ?? "—"}</div>
    </div>
  );
}

function Line({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex justify-between gap-3">
      <span className="text-gray-500">{label}</span>
      <span className="text-right text-gray-800">{value}</span>
    </div>
  );
}

function ResolvingVersionHint({ rolloutId }: { rolloutId: string }) {
  const versions = useApi(() => api.get<CourseVersion[]>(`/rollouts/${rolloutId}/versions/`), [rolloutId]);
  const adapted = (versions.data ?? []).filter((version) => !version.is_base);
  return (
    <p className="rounded-md bg-amber-50 p-2 text-xs text-amber-800">
      Attach the updated version from the rollout page ("Attach adapted version") and tick this request.
      {adapted.length > 0 && ` Existing versions: ${adapted.map((version) => version.version_label).join(", ")}.`}
    </p>
  );
}

function AssignModal({ request, onClose, onSaved }: { request: ChangeRequest; onClose: () => void; onSaved: () => void }) {
  const { meta } = useAuth();
  const people = useApi(() => api.get<UserBrief[]>("/users/"), []);
  const teams = useApi(() => api.get<Team[]>("/teams/"), []);
  const [ownerId, setOwnerId] = useState(request.owner ? String(request.owner.id) : "");
  const [contentId, setContentId] = useState(request.assigned_content ? String(request.assigned_content.id) : "");
  const [teamIds, setTeamIds] = useState(request.involved_teams.map((team) => team.id));
  const [priority, setPriority] = useState(request.priority);
  const [dueDate, setDueDate] = useState(request.due_date ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const toggle = (id: string) => setTeamIds((current) => (current.includes(id) ? current.filter((value) => value !== id) : [...current, id]));

  const save = async () => {
    setBusy(true);
    setError(null);
    try {
      await api.patch(`/change-requests/${request.id}/`, {
        owner_id: ownerId ? Number(ownerId) : null,
        assigned_content_id: contentId ? Number(contentId) : null,
        involved_team_ids: teamIds,
        priority,
        due_date: dueDate || null,
      });
      onSaved();
      onClose();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const options = (role: string) => (people.data ?? []).filter((person) => person.role === role).map((person) => ({ value: String(person.id), label: person.full_name }));

  return (
    <Modal open title="Ownership & routing" onClose={onClose}>
      <div className="space-y-3">
        <ErrorBanner message={error} />
        <Field label="CSI owner">
          <Select value={ownerId} onChange={(event) => setOwnerId(event.target.value)} placeholder="Unassigned" options={options("csi_coordinator")} />
        </Field>
        <Field label="Content assignee">
          <Select value={contentId} onChange={(event) => setContentId(event.target.value)} placeholder="Unassigned" options={options("content")} />
        </Field>
        <Field label="Involved teams">
          <div className="flex flex-wrap gap-3">
            {(teams.data ?? []).map((team) => (
              <label key={team.id} className="flex items-center gap-1.5 text-sm">
                <input type="checkbox" checked={teamIds.includes(team.id)} onChange={() => toggle(team.id)} />
                {team.name}
              </label>
            ))}
          </div>
        </Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Priority">
            <Select value={priority} onChange={(event) => setPriority(event.target.value)} options={meta?.enums.Priority ?? []} />
          </Field>
          <Field label="Due date">
            <Input type="date" value={dueDate} onChange={(event) => setDueDate(event.target.value)} />
          </Field>
        </div>
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button busy={busy} onClick={save}>
            Save
          </Button>
        </div>
      </div>
    </Modal>
  );
}
