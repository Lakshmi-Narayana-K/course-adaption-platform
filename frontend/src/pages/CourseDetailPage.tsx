import { Pencil, Send, Upload } from "lucide-react";
import { motion } from "motion/react";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";

import { api } from "../api/client";
import type { Course, CourseVersion, Rollout, Term, University, UserBrief } from "../api/types";
import { useCan } from "../auth/AuthContext";
import { DocumentViewer } from "../components/DocumentViewer";
import { VersionBadge, VersionTimeline } from "../components/VersionTimeline";
import { VersionUploadModal } from "../components/VersionUploadModal";
import { Badge, Button, Card, EmptyState, ErrorBanner, Field, Modal, PageHeader, Select, Spinner, StatusPill, Table, Td } from "../components/ui";
import { formatDateTime } from "../lib/format";
import { staggerIn } from "../lib/motion";
import { errorMessage, useApi } from "../lib/useApi";
import { CourseFormModal } from "./CoursesPage";

export function CourseDetailPage() {
  const { courseId = "" } = useParams();
  const can = useCan();
  const course = useApi(() => api.get<Course>(`/courses/${courseId}/`), [courseId]);
  const baseVersions = useApi(() => api.get<CourseVersion[]>(`/courses/${courseId}/versions/`, { scope: "base" }), [courseId]);
  const rollouts = useApi(() => api.get<Rollout[]>("/rollouts/", { course: courseId }), [courseId]);
  const [uploading, setUploading] = useState(false);
  const [editing, setEditing] = useState(false);
  const [sharing, setSharing] = useState(false);
  const [viewingId, setViewingId] = useState<string | null>(null);

  if (course.loading && !course.data) return <Spinner />;
  if (course.error || !course.data) return <ErrorBanner message={course.error ?? "Course not found."} />;
  const latestBase = course.data.latest_base_version;

  return (
    <div className="space-y-6">
      <PageHeader
        title={`${course.data.code} · ${course.data.title}`}
        subtitle={course.data.description}
        actions={
          <>
            {can("manage_courses") && (
              <>
                <Button variant="secondary" onClick={() => setEditing(true)}>
                  <Pencil className="h-4 w-4" /> Edit
                </Button>
                <Button variant="secondary" onClick={() => setUploading(true)}>
                  <Upload className="h-4 w-4" /> Upload base version
                </Button>
              </>
            )}
            {can("manage_rollouts") && (
              <Button disabled={!latestBase} onClick={() => setSharing(true)} title={latestBase ? undefined : "Upload a base version first"}>
                <Send className="h-4 w-4" /> Share with universities
              </Button>
            )}
          </>
        }
      />

      <div className="grid gap-6 lg:grid-cols-5">
        <Card title="Base document versions" className="lg:col-span-2">
          {baseVersions.loading && !baseVersions.data ? <Spinner /> : <VersionTimeline versions={baseVersions.data ?? []} emptyText="No base version uploaded yet." onView={(version) => setViewingId(version.id)} />}
        </Card>

        <Card title={`Rollouts (${rollouts.data?.length ?? 0})`} className="lg:col-span-3">
          {rollouts.data?.length ? (
            <Table headers={["University", "Term", "Status", "Current version", "Open requests"]}>
              {rollouts.data.map((rollout, index) => (
                <motion.tr key={rollout.id} {...staggerIn(index)} className="hover:bg-gray-50">
                  <Td>
                    <Link to={`/rollouts/${rollout.id}`} className="font-medium text-blue-600 hover:underline">
                      {rollout.university.code}
                    </Link>
                  </Td>
                  <Td>{rollout.term.code}</Td>
                  <Td>
                    <StatusPill status={rollout.status} label={rollout.status_display} />
                  </Td>
                  <Td>
                    <span className="flex flex-wrap items-center gap-1.5">
                      <VersionBadge version={rollout.current_version} />
                      {rollout.newer_base_version_number && <Badge tone="amber">Behind Base v{rollout.newer_base_version_number}</Badge>}
                    </span>
                  </Td>
                  <Td>{rollout.open_request_count || "—"}</Td>
                </motion.tr>
              ))}
            </Table>
          ) : (
            <EmptyState>Not shared with any university yet.</EmptyState>
          )}
        </Card>
      </div>

      <DocumentViewer versions={baseVersions.data ?? []} openId={viewingId} onClose={() => setViewingId(null)} />
      <VersionUploadModal
        open={uploading}
        title={`Upload base version for ${course.data.code}`}
        hint="Base versions are the NIAT curriculum. New shares start from the latest base. Rollouts already shared keep their own document and are flagged 'Behind' until CSI uploads a merged version."
        endpoint={`/courses/${courseId}/versions/`}
        onClose={() => setUploading(false)}
        onSaved={() => void Promise.all([baseVersions.reload(), course.reload()])}
      />
      {editing && <CourseFormModal open course={course.data} onClose={() => setEditing(false)} onSaved={() => void course.reload()} />}
      {sharing && latestBase && (
        <ShareModal
          course={course.data}
          existing={rollouts.data ?? []}
          onClose={() => setSharing(false)}
          onShared={() => {
            setSharing(false);
            void rollouts.reload();
          }}
        />
      )}
    </div>
  );
}

function ShareModal({ course, existing, onClose, onShared }: { course: Course; existing: Rollout[]; onClose: () => void; onShared: () => void }) {
  const universities = useApi(() => api.get<University[]>("/universities/"), []);
  const terms = useApi(() => api.get<Term[]>("/terms/"), []);
  const coordinators = useApi(() => api.get<UserBrief[]>("/users/"), []);
  const [termId, setTermId] = useState("");
  const [selected, setSelected] = useState<string[]>([]);
  const [coordinatorId, setCoordinatorId] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const today = new Date().toISOString().slice(0, 10);
  const currentTerm = terms.data?.find((term) => term.start_date <= today && today <= term.end_date) ?? terms.data?.[0];
  const activeTerm = termId || currentTerm?.id || "";
  const alreadyShared = new Set(existing.filter((rollout) => rollout.term.id === activeTerm).map((rollout) => rollout.university.id));
  const toggle = (id: string) => setSelected((current) => (current.includes(id) ? current.filter((value) => value !== id) : [...current, id]));

  const share = async () => {
    setBusy(true);
    setError(null);
    try {
      await api.post("/rollouts/", {
        course_id: course.id,
        term_id: activeTerm,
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
    <Modal open title={`Share ${course.code} ${course.latest_base_version?.label ?? ""}`} onClose={onClose}>
      <div className="space-y-3">
        <ErrorBanner message={error} />
        <p className="text-xs text-gray-500">Each university gets its own rollout, starting from the latest base version ({formatDateTime(course.latest_base_version?.created_at)}).</p>
        <Field label="Term">
          <Select
            value={activeTerm}
            onChange={(event) => {
              setTermId(event.target.value);
              setSelected([]);
            }}
            options={(terms.data ?? []).map((term) => ({ value: term.id, label: `${term.code} · ${term.name}` }))}
          />
        </Field>
        <Field label="Universities">
          <div className="space-y-1 rounded-md border border-gray-200 p-2">
            {(universities.data ?? []).map((university) => {
              const shared = alreadyShared.has(university.id);
              return (
                <label key={university.id} className={`flex items-center gap-2 text-sm ${shared ? "text-gray-400" : ""}`}>
                  <input type="checkbox" disabled={shared} checked={shared || selected.includes(university.id)} onChange={() => toggle(university.id)} />
                  {university.code} · {university.name}
                  {shared && <Badge>Already shared</Badge>}
                  {!university.portal_login_enabled && <Badge tone="amber">No portal: CSI acts on behalf</Badge>}
                </label>
              );
            })}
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
          <Button busy={busy} disabled={!activeTerm || !selected.length} onClick={share}>
            Share
          </Button>
        </div>
      </div>
    </Modal>
  );
}
