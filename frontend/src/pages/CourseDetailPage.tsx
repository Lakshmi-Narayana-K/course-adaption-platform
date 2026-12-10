import { Pencil, Send, Upload } from "lucide-react";
import { motion } from "motion/react";
import { useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";

import { api } from "../api/client";
import type { Course, CourseVersion, Rollout, Term, University } from "../api/types";
import { useCan } from "../auth/AuthContext";
import { ActivityPanel } from "../components/ActivityPanel";
import { DocumentViewer } from "../components/DocumentViewer";
import { UniversityPicker } from "../components/UniversityPicker";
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
                <Send className="h-4 w-4" /> {can("approve_outgoing") ? "Send to universities" : "Raise for approval"}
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
            <Table headers={["University", "Term", "Status", "Current version"]}>
              {rollouts.data.map((rollout, index) => (
                <motion.tr key={rollout.id} {...staggerIn(index)} className="hover:bg-gray-50">
                  <Td>
                    <Link to={`/rollouts/${rollout.id}`} className="font-medium text-blue-600 hover:underline">
                      {rollout.university.code}
                    </Link>
                  </Td>
                  <Td>{rollout.term.code}</Td>
                  <Td>
                    <StatusPill status={rollout.status} />
                  </Td>
                  <Td>
                    <span className="flex flex-wrap items-center gap-1.5">
                      <VersionBadge version={rollout.current_version} />
                      {rollout.newer_base_version_number && <Badge tone="amber">Behind Base v{rollout.newer_base_version_number}</Badge>}
                    </span>
                  </Td>
                </motion.tr>
              ))}
            </Table>
          ) : (
            <EmptyState>Not raised for any university yet.</EmptyState>
          )}
        </Card>
      </div>

      {can("view_internal") && (
        <ActivityPanel
          scope={{ course: courseId }}
          title="Course discussion (CSI only)"
          composerHint="Only CSI sees this discussion. Use a rollout's activity to talk with a university."
        />
      )}

      <DocumentViewer versions={baseVersions.data ?? []} openId={viewingId} onClose={() => setViewingId(null)} />
      <VersionUploadModal
        open={uploading}
        title={`Upload base version for ${course.data.code}`}
        hint="Base versions are the NIAT curriculum. New rollouts start from the latest base, and so do rollouts still in their first CSI Head review without their own version. Others are flagged 'Behind' until CSI uploads a merged version."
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
  const can = useCan();
  const headApproves = !can("approve_outgoing");
  const universities = useApi(() => api.get<University[]>("/universities/"), []);
  const terms = useApi(() => api.get<Term[]>("/terms/"), []);
  const [termId, setTermId] = useState("");
  const [selected, setSelected] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const today = new Date().toISOString().slice(0, 10);
  const currentTerm = terms.data?.find((term) => term.start_date <= today && today <= term.end_date) ?? terms.data?.[0];
  const activeTerm = termId || currentTerm?.id || "";
  const alreadyShared = useMemo(
    () => new Set(existing.filter((rollout) => rollout.term.id === activeTerm).map((rollout) => rollout.university.id)),
    [existing, activeTerm],
  );

  const share = async () => {
    setBusy(true);
    setError(null);
    try {
      await api.post("/rollouts/", {
        course_id: course.id,
        term_id: activeTerm,
        university_ids: selected,
      });
      onShared();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal open title={`${headApproves ? "Raise" : "Send"} ${course.code} Base ${course.latest_base_version?.label ?? ""}`} onClose={onClose} wide>
      <div className="space-y-3">
        <ErrorBanner message={error} />
        <p className="text-xs text-gray-500">
          Each university gets its own rollout, starting from the latest base version ({formatDateTime(course.latest_base_version?.created_at)}), owned by that university's CSI coordinator.{" "}
          {headApproves ? "The CSI Head approves before any university sees it." : "As CSI Head, yours go straight to the universities for review."}
        </p>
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
        <div className="block text-sm">
          <span className="mb-1 block font-medium text-gray-900">Universities</span>
          {universities.loading && !universities.data ? (
            <Spinner />
          ) : (
            <UniversityPicker universities={universities.data ?? []} alreadyShared={alreadyShared} selected={selected} onChange={setSelected} />
          )}
        </div>
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button busy={busy} disabled={!activeTerm || !selected.length} onClick={share}>
            {headApproves ? "Raise for approval" : "Send to universities"}
            {selected.length > 1 ? ` (${selected.length})` : ""}
          </Button>
        </div>
      </div>
    </Modal>
  );
}
