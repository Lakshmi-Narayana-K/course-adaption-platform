import { CheckCircle2, Circle, Plus, ShieldCheck, Upload } from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";

import { api, toFormData } from "../api/client";
import type { Approval, ChangeRequest, Contact, CourseLink, CourseVersion, RolloutDetail, ValidationFeedback } from "../api/types";
import { useAuth, useCurrentUser } from "../auth/AuthContext";
import { ActivityPanel } from "../components/ActivityPanel";
import { ChangeRequestFormModal } from "../components/ChangeRequestFormModal";
import { ProgressBar } from "../components/tremor/ProgressBar";
import { TransitionActions, type TransitionPayload } from "../components/TransitionActions";
import { VersionUploadModal } from "../components/VersionUploadModal";
import {
  ArtifactLink,
  Badge,
  Button,
  Card,
  EmptyState,
  ErrorBanner,
  Field,
  Input,
  Modal,
  PageHeader,
  Select,
  SlaPill,
  Spinner,
  StatusPill,
  Table,
  Td,
  TextArea,
} from "../components/ui";
import { formatDateTime, isCsi, labelFor, timeSince } from "../lib/format";
import { errorMessage, useApi } from "../lib/useApi";

const CHECKLIST: { key: keyof RolloutDetail; label: string }[] = [
  { key: "checklist_syllabus_aligned", label: "Syllabus & course requirements aligned" },
  { key: "checklist_changes_implemented", label: "Requested changes implemented" },
  { key: "checklist_approvals_received", label: "University approvals received" },
  { key: "checklist_course_links_available", label: "Course links available" },
];

export function RolloutDetailPage() {
  const { rolloutId = "" } = useParams();
  const user = useCurrentUser();
  const { meta } = useAuth();
  const rollout = useApi(() => api.get<RolloutDetail>(`/rollouts/${rolloutId}/`), [rolloutId]);
  const approvals = useApi(() => api.get<Approval[]>(`/rollouts/${rolloutId}/approvals/`), [rolloutId]);
  const versions = useApi(() => api.get<CourseVersion[]>(`/rollouts/${rolloutId}/versions/`), [rolloutId]);
  const validations = useApi(() => api.get<ValidationFeedback[]>(`/rollouts/${rolloutId}/validations/`), [rolloutId]);
  const requests = useApi(() => api.get<ChangeRequest[]>("/change-requests/", { rollout: rolloutId }), [rolloutId]);
  const [modal, setModal] = useState<"approval" | "version" | "request" | "validation" | null>(null);

  if (rollout.loading && !rollout.data) return <Spinner />;
  if (rollout.error || !rollout.data) return <ErrorBanner message={rollout.error ?? "Rollout not found."} />;
  const data = rollout.data;

  const reloadAll = () => {
    void rollout.reload();
    void approvals.reload();
    void versions.reload();
    void validations.reload();
    void requests.reload();
  };

  const transition = async (payload: TransitionPayload) => {
    await api.post(`/rollouts/${rolloutId}/transition/`, payload);
    reloadAll();
  };

  const csi = isCsi(user.role);
  const canRecordApproval = csi || user.role === "university_user";
  const canAttachVersion = (csi || user.role === "content") && data.status === "in_review";
  const canValidate = (csi || user.role === "instructor_validator") && data.status === "instructor_validation";
  const canLogRequest = (csi || user.role === "university_user") && ["base_shared", "in_review", "adopted_as_is", "university_approved", "changes_needed"].includes(data.status);
  const openRequests = (requests.data ?? []).filter((request) => !meta?.terminal_request_statuses.includes(request.status));

  return (
    <div className="space-y-6">
      <PageHeader
        title={`${data.university.code} · ${data.course.code} · ${data.term.code}`}
        subtitle={`${data.course.title} for ${data.university.name}`}
        actions={
          <>
            <StatusPill status={data.status} label={labelFor(meta, "RolloutStatus", data.status)} />
            <span className="text-xs text-gray-500">for {timeSince(data.status_changed_at)}</span>
          </>
        }
      />

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-6 lg:col-span-2">
          <Card title="Next steps">
            <div className="space-y-3">
              <TransitionActions actions={data.available_actions} onSubmit={transition} />
              <div className="flex flex-wrap gap-2">
                {canLogRequest && (
                  <Button variant="secondary" onClick={() => setModal("request")}>
                    <Plus className="h-4 w-4" /> Log change request
                  </Button>
                )}
                {canAttachVersion && (
                  <Button variant="secondary" onClick={() => setModal("version")}>
                    <Upload className="h-4 w-4" /> Attach adapted version
                  </Button>
                )}
                {canRecordApproval && data.status !== "closed" && (
                  <Button variant="secondary" onClick={() => setModal("approval")}>
                    <ShieldCheck className="h-4 w-4" /> Record approval
                  </Button>
                )}
                {canValidate && <Button onClick={() => setModal("validation")}>Submit instructor validation</Button>}
              </div>
              {data.status === "conflict_review" && (
                <p className="rounded-md bg-rose-50 p-3 text-sm text-rose-700">
                  Instructor feedback conflicts with the university-approved version. Resolve with stakeholders: keep the approval (back to validation) or require a syllabus change (re-approval needed).
                </p>
              )}
              {data.conflict_resolution_notes && <p className="text-xs text-gray-500">Last conflict resolution: {data.conflict_resolution_notes}</p>}
              {data.skip_instructor_validation && <p className="text-xs text-gray-500">Instructor validation skipped: {data.skip_validation_reason}</p>}
              {!data.available_actions.length && !canLogRequest && !canAttachVersion && !canValidate && <p className="text-sm text-gray-500">No actions available for your role right now.</p>}
            </div>
          </Card>

          <Card title={`Change requests (${requests.data?.length ?? 0})`}>
            {requests.data?.length ? (
              <Table headers={["Ref", "Type", "Status", "SLA", "Owner", "Updated"]}>
                {requests.data.map((request) => (
                  <tr key={request.id} className="hover:bg-gray-50">
                    <Td>
                      <Link to={`/requests/${request.id}`} className="font-medium text-blue-600 hover:underline">
                        {request.reference_code}
                      </Link>
                    </Td>
                    <Td>{request.request_type_display}</Td>
                    <Td>
                      <StatusPill status={request.status} label={request.status_display} />
                    </Td>
                    <Td>
                      <SlaPill status={request.sla.status} />
                    </Td>
                    <Td>{request.owner?.full_name ?? "—"}</Td>
                    <Td className="text-xs text-gray-500">{formatDateTime(request.updated_at)}</Td>
                  </tr>
                ))}
              </Table>
            ) : (
              <EmptyState>No change requests logged.</EmptyState>
            )}
          </Card>

          <Card title="Version history">
            {versions.data?.length ? (
              <Table headers={["Version", "Scope", "Deviation", "Artifact", "Created"]}>
                {versions.data.map((version) => (
                  <tr key={version.id}>
                    <Td className="font-medium">
                      {version.version_label}
                      {version.id === data.active_version.id && (
                        <span className="ml-1">
                          <Badge tone="indigo">Active</Badge>
                        </span>
                      )}
                    </Td>
                    <Td>{version.is_base ? "Base (pinned)" : `${version.university_code} · ${version.term_code}`}</Td>
                    <Td>{version.is_deviation_from_base ? <span title={version.deviation_summary}><Badge tone="rose">Deviation</Badge></span> : "—"}</Td>
                    <Td>
                      <ArtifactLink url={version.artifact_url} fileUrl={version.artifact_file_url} fileName={version.artifact_original_name} />
                    </Td>
                    <Td className="text-xs text-gray-500">
                      {formatDateTime(version.created_at)} · {version.created_by.full_name}
                    </Td>
                  </tr>
                ))}
              </Table>
            ) : (
              <EmptyState>No versions.</EmptyState>
            )}
          </Card>

          <Card title="Instructor validation">
            {validations.data?.length ? (
              <ul className="space-y-2 text-sm">
                {validations.data.map((feedback) => (
                  <li key={feedback.id} className="rounded-md border border-gray-200 p-3">
                    <div className="flex flex-wrap items-center gap-2 text-xs text-gray-500">
                      <StatusPill status={feedback.outcome === "approved" ? "validated" : feedback.outcome === "changes_needed" ? "changes_needed" : "conflict_review"} label={labelFor(meta, "ValidationOutcome", feedback.outcome)} />
                      <span className="font-medium text-gray-800">{feedback.validator.full_name}</span>
                      {feedback.campus_name && <span>{feedback.campus_name}</span>}
                      <span>on {feedback.version_label}</span>
                      {feedback.is_non_syllabus_fix && <Badge>Non-syllabus fix</Badge>}
                      <span>{formatDateTime(feedback.created_at)}</span>
                    </div>
                    {feedback.notes && <p className="mt-1 text-gray-700">{feedback.notes}</p>}
                  </li>
                ))}
              </ul>
            ) : (
              <EmptyState>No validation feedback yet.</EmptyState>
            )}
          </Card>

          <ActivityPanel scope={{ rollout: rolloutId, rollout_only: "true" }} universityId={data.university.id} rolloutId={rolloutId} />
        </div>

        <div className="space-y-6">
          <Card title="Details">
            <dl className="space-y-2 text-sm">
              <Row label="Coordinator" value={data.coordinator?.full_name ?? "—"} />
              <Row label="Base version" value={data.base_version.version_label} />
              <Row label="Active version" value={data.active_version.version_label} />
              <Row label="Shared" value={`${formatDateTime(data.shared_at)} by ${data.shared_by.full_name}`} />
              {data.closed_at && <Row label="Closed" value={formatDateTime(data.closed_at)} />}
              <Row label="BOS required" value={data.requires_bos_approval ? "Yes" : "No"} />
            </dl>
          </Card>

          <ChecklistCard rollout={data} editable={csi && data.status !== "closed"} onSaved={() => void rollout.reload()} />

          <Card title="Approvals">
            <div className="mb-3 flex flex-wrap gap-2 text-xs">
              <Badge tone={data.signoff.university_signoff ? "emerald" : "amber"}>University sign-off {data.signoff.university_signoff ? "✓" : "pending"}</Badge>
              {data.requires_bos_approval && <Badge tone={data.signoff.bos ? "emerald" : "amber"}>BOS {data.signoff.bos ? "✓" : "pending"}</Badge>}
            </div>
            {approvals.data?.length ? (
              <ul className="space-y-2 text-sm">
                {approvals.data.map((approval) => (
                  <li key={approval.id} className="rounded-md border border-gray-200 p-2">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-medium">{approval.approval_type_display}</span>
                      <Badge tone={approval.decision === "approved" ? "emerald" : approval.decision === "pending" ? "amber" : "rose"}>{approval.decision.replace("_", " ")}</Badge>
                    </div>
                    <div className="text-xs text-gray-500">
                      {approval.approver_name} · {approval.version_label} · {formatDateTime(approval.decided_at)}
                    </div>
                    <div className="text-xs text-gray-500">
                      Recorded by {approval.recorded_by.full_name}
                      {approval.on_behalf_of && ` on behalf of ${approval.on_behalf_of}`}
                    </div>
                    {(approval.evidence_url || approval.evidence_file_url) && <ArtifactLink url={approval.evidence_url} fileUrl={approval.evidence_file_url} fileName="Evidence" />}
                  </li>
                ))}
              </ul>
            ) : (
              <EmptyState>No approvals recorded.</EmptyState>
            )}
          </Card>
        </div>
      </div>

      {modal === "approval" && <ApprovalModal rollout={data} versions={versions.data ?? []} onClose={() => setModal(null)} onSaved={reloadAll} />}
      <VersionUploadModal open={modal === "version"} mode="adapted" endpoint={`/rollouts/${rolloutId}/versions/`} openRequests={openRequests.filter((request) => ["logged", "with_content", "updated_version_ready"].includes(request.status))} onClose={() => setModal(null)} onSaved={reloadAll} />
      {modal === "request" && <ChangeRequestFormModal open rollouts={[data]} defaultRolloutId={data.id} onClose={() => setModal(null)} onCreated={reloadAll} />}
      {modal === "validation" && <ValidationModal rolloutId={rolloutId} onClose={() => setModal(null)} onSaved={reloadAll} />}
    </div>
  );
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex justify-between gap-3">
      <dt className="text-gray-500">{label}</dt>
      <dd className="text-right text-gray-800">{value}</dd>
    </div>
  );
}

function ChecklistCard({ rollout, editable, onSaved }: { rollout: RolloutDetail; editable: boolean; onSaved: () => void }) {
  const [links, setLinks] = useState<CourseLink[]>(rollout.course_links_json);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const save = async (patch: Record<string, unknown>) => {
    setBusy(true);
    setError(null);
    try {
      await api.patch(`/rollouts/${rollout.id}/`, patch);
      onSaved();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const done = CHECKLIST.filter(({ key }) => Boolean(rollout[key])).length;

  return (
    <Card title="Completion checklist">
      <div className="space-y-3">
        <ErrorBanner message={error} />
        <ProgressBar aria-label="Checklist progress" value={done} max={CHECKLIST.length} variant={done === CHECKLIST.length ? "success" : "default"} label={`${done}/${CHECKLIST.length}`} />
        <ul className="space-y-2 text-sm">
          {CHECKLIST.map(({ key, label }) => {
            const checked = Boolean(rollout[key]);
            return (
              <li key={key}>
                <button
                  type="button"
                  disabled={!editable || busy}
                  onClick={() => void save({ [key]: !checked })}
                  className="flex items-center gap-2 text-left disabled:cursor-default"
                >
                  {checked ? <CheckCircle2 className="h-4 w-4 text-emerald-600" /> : <Circle className="h-4 w-4 text-gray-300" />}
                  <span className={checked ? "text-gray-800" : "text-gray-500"}>{label}</span>
                </button>
              </li>
            );
          })}
        </ul>
        <div>
          <div className="mb-1 text-xs font-semibold text-gray-600">Course links</div>
          {editable ? (
            <div className="space-y-2">
              {links.map((link, index) => (
                <div key={index} className="flex gap-2">
                  <Input aria-label="Link label" placeholder="Label" value={link.label} onChange={(event) => setLinks(links.map((item, i) => (i === index ? { ...item, label: event.target.value } : item)))} />
                  <Input aria-label="Link URL" placeholder="https://" value={link.url} onChange={(event) => setLinks(links.map((item, i) => (i === index ? { ...item, url: event.target.value } : item)))} />
                </div>
              ))}
              <div className="flex gap-2">
                <Button variant="ghost" onClick={() => setLinks([...links, { label: "", url: "" }])}>
                  <Plus className="h-4 w-4" /> Add link
                </Button>
                <Button variant="secondary" busy={busy} onClick={() => void save({ course_links_json: links.filter((link) => link.url.trim()) })}>
                  Save links
                </Button>
              </div>
            </div>
          ) : rollout.course_links_json.length ? (
            <ul className="space-y-1 text-sm">
              {rollout.course_links_json.map((link) => (
                <li key={link.url}>
                  <a href={link.url} target="_blank" rel="noreferrer" className="text-blue-600 hover:underline">
                    {link.label || link.url}
                  </a>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-xs text-gray-400">No links yet.</p>
          )}
        </div>
        {rollout.status === "validated" && rollout.completion_blockers.length > 0 && (
          <div className="rounded-md bg-amber-50 p-2 text-xs text-amber-800">
            <div className="font-semibold">Before closing:</div>
            <ul className="list-disc pl-4">
              {rollout.completion_blockers.map((blocker) => (
                <li key={blocker}>{blocker}</li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </Card>
  );
}

function ApprovalModal({ rollout, versions, onClose, onSaved }: { rollout: RolloutDetail; versions: CourseVersion[]; onClose: () => void; onSaved: () => void }) {
  const user = useCurrentUser();
  const { meta } = useAuth();
  const contacts = useApi(() => api.get<Contact[]>("/contacts/", { university: rollout.university.id }), [rollout.university.id]);
  const [approvalType, setApprovalType] = useState("university_academic");
  const [decision, setDecision] = useState("approved");
  const [versionId, setVersionId] = useState(rollout.active_version.id);
  const [contactId, setContactId] = useState("");
  const [approverName, setApproverName] = useState("");
  const [evidenceUrl, setEvidenceUrl] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [notes, setNotes] = useState("");
  const [onBehalfOf, setOnBehalfOf] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const save = async () => {
    setBusy(true);
    setError(null);
    try {
      await api.post(
        `/rollouts/${rollout.id}/approvals/`,
        toFormData({
          approval_type: approvalType,
          decision,
          course_version_id: versionId,
          approver_contact_id: contactId,
          approver_name: approverName,
          evidence_url: evidenceUrl,
          evidence_file: file,
          notes,
          on_behalf_of: onBehalfOf,
        }),
      );
      onSaved();
      onClose();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal open title="Record approval" onClose={onClose}>
      <div className="space-y-3">
        <ErrorBanner message={error} />
        <div className="grid grid-cols-2 gap-3">
          <Field label="Type">
            <Select value={approvalType} onChange={(event) => setApprovalType(event.target.value)} options={meta?.enums.ApprovalType ?? []} />
          </Field>
          <Field label="Decision">
            <Select value={decision} onChange={(event) => setDecision(event.target.value)} options={meta?.enums.ApprovalDecision ?? []} />
          </Field>
        </div>
        <Field label="Version approved">
          <Select value={versionId} onChange={(event) => setVersionId(event.target.value)} options={versions.map((version) => ({ value: version.id, label: `${version.version_label}${version.is_base ? " (base)" : ""}` }))} />
        </Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Approver contact">
            <Select value={contactId} onChange={(event) => setContactId(event.target.value)} placeholder="Not in directory" options={(contacts.data ?? []).map((contact) => ({ value: contact.id, label: `${contact.name} (${contact.designation_display})` }))} />
          </Field>
          <Field label="Approver name">
            <Input value={approverName} onChange={(event) => setApproverName(event.target.value)} placeholder="If not in directory" />
          </Field>
        </div>
        <Field label="Evidence link">
          <Input type="url" value={evidenceUrl} onChange={(event) => setEvidenceUrl(event.target.value)} placeholder="Email thread, BOS minutes…" />
        </Field>
        <Field label="Evidence file">
          <input type="file" aria-label="Evidence file" onChange={(event) => setFile(event.target.files?.[0] ?? null)} className="text-sm" />
        </Field>
        <Field label="Notes">
          <TextArea value={notes} onChange={(event) => setNotes(event.target.value)} />
        </Field>
        {isCsi(user.role) && (
          <Field label="On behalf of">
            <Input value={onBehalfOf} onChange={(event) => setOnBehalfOf(event.target.value)} />
          </Field>
        )}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button busy={busy} onClick={save}>
            Record
          </Button>
        </div>
      </div>
    </Modal>
  );
}

function ValidationModal({ rolloutId, onClose, onSaved }: { rolloutId: string; onClose: () => void; onSaved: () => void }) {
  const { meta } = useAuth();
  const [outcome, setOutcome] = useState("approved");
  const [notes, setNotes] = useState("");
  const [nonSyllabus, setNonSyllabus] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const save = async () => {
    setBusy(true);
    setError(null);
    try {
      await api.post(`/rollouts/${rolloutId}/validations/`, { outcome, notes, is_non_syllabus_fix: nonSyllabus });
      onSaved();
      onClose();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal open title="Instructor validation" onClose={onClose}>
      <div className="space-y-3">
        <ErrorBanner message={error} />
        <Field label="Outcome">
          <Select value={outcome} onChange={(event) => setOutcome(event.target.value)} options={meta?.enums.ValidationOutcome ?? []} />
        </Field>
        <Field label={outcome === "approved" ? "Notes (optional)" : "What needs to change? (required)"}>
          <TextArea rows={4} value={notes} onChange={(event) => setNotes(event.target.value)} />
        </Field>
        {outcome === "changes_needed" && (
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={nonSyllabus} onChange={(event) => setNonSyllabus(event.target.checked)} />
            Non-syllabus fix only (no university re-approval needed)
          </label>
        )}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button busy={busy} disabled={outcome !== "approved" && !notes.trim()} onClick={save}>
            Submit
          </Button>
        </div>
      </div>
    </Modal>
  );
}
