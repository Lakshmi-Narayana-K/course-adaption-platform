import { Pencil, Send, Upload } from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";

import { api } from "../api/client";
import type { Course, CourseVersion, SlotFitRow, Term, University, UserBrief } from "../api/types";
import { useAuth, useCurrentUser } from "../auth/AuthContext";
import { VersionUploadModal } from "../components/VersionUploadModal";
import {
  ArtifactLink,
  Badge,
  Button,
  Card,
  EmptyState,
  ErrorBanner,
  Field,
  Modal,
  PageHeader,
  Select,
  Spinner,
  StatusPill,
  Table,
  Td,
} from "../components/ui";
import { canManageCourses, formatDateTime, isCsi, labelFor } from "../lib/format";
import { errorMessage, useApi } from "../lib/useApi";
import { CourseFormModal } from "./CoursesPage";

const FIT_TONE = { fits: "emerald", over: "rose", unknown: "slate" } as const;

export function CourseDetailPage() {
  const { courseId = "" } = useParams();
  const user = useCurrentUser();
  const { meta } = useAuth();
  const course = useApi(() => api.get<Course>(`/courses/${courseId}/`), [courseId]);
  const versions = useApi(() => api.get<CourseVersion[]>(`/courses/${courseId}/versions/`), [courseId]);
  const terms = useApi(() => api.get<Term[]>("/terms/"), []);
  const [termId, setTermId] = useState("");
  const internal = user.role !== "university_user" && user.role !== "instructor_validator";
  const slotFit = useApi(
    () => (internal ? api.get<{ rows: SlotFitRow[]; base_content_hours: string; term: Term | null }>(`/courses/${courseId}/slot-fit/`, { term: termId }) : Promise.resolve(null)),
    [courseId, termId, internal],
  );
  const [uploading, setUploading] = useState(false);
  const [editing, setEditing] = useState(false);
  const [sharing, setSharing] = useState<CourseVersion | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  if (course.loading && !course.data) return <Spinner />;
  if (course.error || !course.data) return <ErrorBanner message={course.error ?? "Course not found."} />;

  const publish = async (version: CourseVersion) => {
    setActionError(null);
    try {
      await api.post(`/versions/${version.id}/publish/`);
      await versions.reload();
    } catch (err) {
      setActionError(errorMessage(err));
    }
  };

  const baseVersions = versions.data?.filter((version) => version.is_base) ?? [];
  const adaptedVersions = versions.data?.filter((version) => !version.is_base) ?? [];

  return (
    <div className="space-y-6">
      <PageHeader
        title={`${course.data.code} · ${course.data.title}`}
        subtitle={course.data.description}
        actions={
          canManageCourses(user.role) && (
            <>
              <Button variant="secondary" onClick={() => setEditing(true)}>
                <Pencil className="h-4 w-4" /> Edit
              </Button>
              <Button onClick={() => setUploading(true)}>
                <Upload className="h-4 w-4" /> Upload base version
              </Button>
            </>
          )
        }
      />
      <ErrorBanner message={actionError} />

      <Card title="Base versions">
        {versions.loading && !versions.data ? (
          <Spinner />
        ) : baseVersions.length ? (
          <Table headers={["Version", "Status", "Hours", "Artifact", "Changelog", "Created", ""]}>
            {baseVersions.map((version) => (
              <tr key={version.id}>
                <Td className="font-medium">{version.version_label}</Td>
                <Td>
                  <Badge tone={version.publish_status === "published" ? "emerald" : "amber"}>{version.publish_status}</Badge>
                </Td>
                <Td>
                  {version.content_hours} + {version.self_learning_hours} SL
                </Td>
                <Td>
                  <ArtifactLink url={version.artifact_url} fileUrl={version.artifact_file_url} fileName={version.artifact_original_name} />
                </Td>
                <Td className="max-w-xs text-xs text-slate-500">{version.changelog || "—"}</Td>
                <Td className="text-xs text-slate-500">
                  {formatDateTime(version.created_at)} · {version.created_by.full_name}
                </Td>
                <Td>
                  {version.publish_status === "draft" && canManageCourses(user.role) && (
                    <Button variant="secondary" onClick={() => void publish(version)}>
                      Publish
                    </Button>
                  )}
                  {version.publish_status === "published" && isCsi(user.role) && (
                    <Button onClick={() => setSharing(version)}>
                      <Send className="h-4 w-4" /> Share
                    </Button>
                  )}
                </Td>
              </tr>
            ))}
          </Table>
        ) : (
          <EmptyState>No base versions yet.</EmptyState>
        )}
      </Card>

      {internal && (
        <Card
          title="Slot fit by university"
          actions={
            <Select
              aria-label="Term"
              value={termId}
              onChange={(event) => setTermId(event.target.value)}
              options={(terms.data ?? []).map((term) => ({ value: term.id, label: term.code }))}
              placeholder="Latest term"
              className="w-40"
            />
          }
        >
          {slotFit.data?.rows.length ? (
            <Table headers={["University", "Allotted", "Content", "Fit", "Rollout"]}>
              {slotFit.data.rows.map((row) => (
                <tr key={row.university_id}>
                  <Td className="font-medium">{row.university_code}</Td>
                  <Td>{row.allotted_hours ?? "—"}</Td>
                  <Td>{row.content_hours}</Td>
                  <Td>
                    <Badge tone={FIT_TONE[row.fit_status]}>{row.fit_status === "over" ? "Over slot" : row.fit_status === "fits" ? "Fits" : "No slot info"}</Badge>
                  </Td>
                  <Td>
                    {row.rollout_id && row.rollout_status ? (
                      <Link to={`/rollouts/${row.rollout_id}`}>
                        <StatusPill status={row.rollout_status} label={labelFor(meta, "RolloutStatus", row.rollout_status)} />
                      </Link>
                    ) : (
                      <span className="text-xs text-slate-400">Not shared</span>
                    )}
                  </Td>
                </tr>
              ))}
            </Table>
          ) : (
            <EmptyState>No universities for this term.</EmptyState>
          )}
        </Card>
      )}

      <Card title="University versions">
        {adaptedVersions.length ? (
          <Table headers={["University", "Term", "Version", "Deviation", "Artifact", "Created"]}>
            {adaptedVersions.map((version) => (
              <tr key={version.id}>
                <Td className="font-medium">{version.university_code}</Td>
                <Td>{version.term_code}</Td>
                <Td>
                  {version.version_label}
                  {version.parent_version_label && <span className="text-xs text-slate-400"> (from {version.parent_version_label})</span>}
                </Td>
                <Td>{version.is_deviation_from_base ? <Badge tone="rose">Deviation</Badge> : "—"}</Td>
                <Td>
                  <ArtifactLink url={version.artifact_url} fileUrl={version.artifact_file_url} fileName={version.artifact_original_name} />
                </Td>
                <Td className="text-xs text-slate-500">{formatDateTime(version.created_at)}</Td>
              </tr>
            ))}
          </Table>
        ) : (
          <EmptyState>No university-specific versions yet.</EmptyState>
        )}
      </Card>

      <VersionUploadModal
        open={uploading}
        mode="base"
        endpoint={`/courses/${courseId}/versions/`}
        onClose={() => setUploading(false)}
        onSaved={() => void versions.reload()}
      />
      {editing && <CourseFormModal open course={course.data} onClose={() => setEditing(false)} onSaved={() => void course.reload()} />}
      {sharing && (
        <ShareModal
          version={sharing}
          terms={terms.data ?? []}
          onClose={() => setSharing(null)}
          onShared={() => {
            setSharing(null);
            void slotFit.reload();
          }}
        />
      )}
    </div>
  );
}

function ShareModal({ version, terms, onClose, onShared }: { version: CourseVersion; terms: Term[]; onClose: () => void; onShared: () => void }) {
  const universities = useApi(() => api.get<University[]>("/universities/"), []);
  const coordinators = useApi(() => api.get<UserBrief[]>("/users/", { role: "csi_coordinator" }), []);
  const [termId, setTermId] = useState(terms[0]?.id ?? "");
  const [selected, setSelected] = useState<string[]>([]);
  const [coordinatorId, setCoordinatorId] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const toggle = (id: string) => setSelected((current) => (current.includes(id) ? current.filter((value) => value !== id) : [...current, id]));

  const share = async () => {
    setBusy(true);
    setError(null);
    try {
      await api.post("/rollouts/", {
        base_version_id: version.id,
        term_id: termId,
        university_ids: selected,
        coordinator_id: coordinatorId ? Number(coordinatorId) : null,
      });
      onShared();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal open title={`Share ${version.course_code} ${version.version_label}`} onClose={onClose}>
      <div className="space-y-3">
        <ErrorBanner message={error} />
        <Field label="Term">
          <Select value={termId} onChange={(event) => setTermId(event.target.value)} options={terms.map((term) => ({ value: term.id, label: `${term.code} · ${term.name}` }))} />
        </Field>
        <Field label="Universities">
          <div className="space-y-1 rounded-md border border-slate-200 p-2">
            {(universities.data ?? []).map((university) => (
              <label key={university.id} className="flex items-center gap-2 text-sm">
                <input type="checkbox" checked={selected.includes(university.id)} onChange={() => toggle(university.id)} />
                {university.code} · {university.name}
                {!university.portal_login_enabled && <Badge>No portal</Badge>}
              </label>
            ))}
          </div>
        </Field>
        <Field label="CSI coordinator" hint="Defaults to each university's default coordinator.">
          <Select
            value={coordinatorId}
            onChange={(event) => setCoordinatorId(event.target.value)}
            options={(coordinators.data ?? []).map((person) => ({ value: String(person.id), label: person.full_name }))}
            placeholder="University default"
          />
        </Field>
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button busy={busy} disabled={!termId || !selected.length} onClick={share}>
            Share
          </Button>
        </div>
      </div>
    </Modal>
  );
}
