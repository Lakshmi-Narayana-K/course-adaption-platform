import { Pencil, Send, Upload } from "lucide-react";
import { motion } from "motion/react";
import { useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";

import { api } from "../api/client";
import type { Course, CourseVersion, Rollout, Term, University } from "../api/types";
import { useAuth, useCan } from "../auth/AuthContext";
import { useToast } from "../components/Toast";
import { ActivityPanel } from "../components/ActivityPanel";
import { AskHeadToggle } from "../components/AskHeadToggle";
import { DocumentViewer } from "../components/DocumentViewer";
import { PendingBaseVersion, PendingCourseEdit } from "../components/HeadReview";
import { isRunning, SemesterPicker } from "../components/SemesterPicker";
import { SidePanelLayout, SidePanelToggle, useSidePanel } from "../components/SidePanelLayout";
import { UniversityPicker } from "../components/UniversityPicker";
import { VersionBadge, VersionTimeline } from "../components/VersionTimeline";
import { VersionUploadModal } from "../components/VersionUploadModal";
import { Badge, Button, Card, EmptyState, ErrorBanner, Modal, PageHeader, Spinner, StatusPill, Table, Td } from "../components/ui";
import { formatDateTime } from "../lib/format";
import { cx } from "../lib/tremor/cx";
import { staggerIn } from "../lib/motion";
import { errorMessage, useApi } from "../lib/useApi";
import { CourseFormModal } from "./CoursesPage";

export function CourseDetailPage() {
  const { courseId = "" } = useParams();
  const { meta } = useAuth();
  const can = useCan();
  const toast = useToast();
  const course = useApi(() => api.get<Course>(`/courses/${courseId}/`), [courseId]);
  const baseVersions = useApi(() => api.get<CourseVersion[]>(`/courses/${courseId}/versions/`, { scope: "base" }), [courseId]);
  const rollouts = useApi(() => api.get<Rollout[]>("/rollouts/", { course: courseId }), [courseId]);
  const [uploading, setUploading] = useState(false);
  const [editing, setEditing] = useState(false);
  const [sharing, setSharing] = useState(false);
  const [viewingId, setViewingId] = useState<string | null>(null);
  const [discussionOpen, setDiscussionOpen] = useSidePanel();

  if (course.loading && !course.data) return <Spinner />;
  if (course.error || !course.data) return <ErrorBanner message={course.error ?? "Course not found."} />;
  const latestBase = course.data.latest_base_version;
  const { pending_base_version: pendingBase, pending_edit: pendingEdit } = course.data;
  const internal = can("view_internal");
  const reloadReviews = () => void Promise.all([course.reload(), baseVersions.reload(), rollouts.reload()]);

  const content = (
    <div className="space-y-6">
      <PageHeader
        title={`${course.data.code} · ${course.data.title}`}
        subtitle={
          <span className="flex flex-wrap items-center gap-2">
            {course.data.description && <span>{course.data.description}</span>}
            {course.data.weekly_ltp_classes > 0 && (
              <Badge tone="indigo">
                Default LTP {course.data.lecture_classes_per_week}-{course.data.tutorial_classes_per_week}-
                {course.data.practice_classes_per_week} ({course.data.weekly_ltp_classes}/wk)
                {course.data.credits !== null ? ` · ${course.data.credits} credits` : ""}
              </Badge>
            )}
          </span>
        }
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
              <Button disabled={!latestBase} onClick={() => setSharing(true)} title={latestBase ? undefined : "Needs an approved base version"}>
                <Send className="h-4 w-4" /> Send to universities
              </Button>
            )}
            {internal && <SidePanelToggle open={discussionOpen} onToggle={() => setDiscussionOpen(!discussionOpen)} label="Discussion" />}
          </>
        }
      />

      {(pendingBase || pendingEdit) && (
        <div className="space-y-3">
          {pendingBase && <PendingBaseVersion course={course.data} version={pendingBase} onView={(version) => setViewingId(version.id)} onDone={reloadReviews} />}
          {pendingEdit && <PendingCourseEdit proposal={pendingEdit} onDone={reloadReviews} />}
        </div>
      )}

      <div className={cx("grid gap-6", internal && discussionOpen ? "2xl:grid-cols-5" : "lg:grid-cols-5")}>
        <Card title="Base document versions" className={internal && discussionOpen ? "2xl:col-span-2" : "lg:col-span-2"}>
          {baseVersions.loading && !baseVersions.data ? <Spinner /> : <VersionTimeline versions={baseVersions.data ?? []} emptyText="No base version uploaded yet." onView={(version) => setViewingId(version.id)} />}
        </Card>

        <Card title={`Rollouts (${rollouts.data?.length ?? 0})`} className={internal && discussionOpen ? "2xl:col-span-3" : "lg:col-span-3"}>
          {rollouts.data?.length ? (
            <Table headers={["University", "Semester", "Status", "Current version"]}>
              {rollouts.data.map((rollout, index) => (
                <motion.tr key={rollout.id} {...staggerIn(index)} className="hover:bg-gray-50">
                  <Td>
                    <Link to={`/rollouts/${rollout.id}`} className="font-medium text-blue-600 hover:underline">
                      {rollout.university.code}
                    </Link>
                  </Td>
                  <Td className="whitespace-nowrap">{rollout.term.name}</Td>
                  <Td>
                    <StatusPill meta={meta} status={rollout.status} stage={rollout.content_stage} />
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

      <DocumentViewer versions={baseVersions.data ?? []} openId={viewingId} onClose={() => setViewingId(null)} />
      <VersionUploadModal
        open={uploading}
        title={`Upload base version for ${course.data.code}`}
        hint="Base versions are the NIAT curriculum. It becomes the current base at once: new rollouts start from it. Rollouts that already started are flagged 'Behind' until CSI uploads a merged version."
        endpoint={`/courses/${courseId}/versions/`}
        askHeadHint="It stays pending until the Head approves; rollouts keep using the current base until then."
        onClose={() => setUploading(false)}
        onSaved={async () => {
          await Promise.all([baseVersions.reload(), course.reload()]);
          toast("Base version uploaded.");
        }}
      />
      {editing && <CourseFormModal open course={course.data} onClose={() => setEditing(false)} onSaved={reloadReviews} />}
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

  if (!internal) return content;
  return (
    <SidePanelLayout
      open={discussionOpen}
      onClose={() => setDiscussionOpen(false)}
      panel={
        <ActivityPanel
          scope={{ course: courseId }}
          title="Course discussion (CSI only)"
          composerHint="Only CSI sees this. Use a rollout's activity to talk with a university."
          onClose={() => setDiscussionOpen(false)}
        />
      }
    >
      {content}
    </SidePanelLayout>
  );
}

function ShareModal({ course, existing, onClose, onShared }: { course: Course; existing: Rollout[]; onClose: () => void; onShared: () => void }) {
  const toast = useToast();
  const [step, setStep] = useState<"form" | "confirm">("form");
  const [askHead, setAskHead] = useState(false);
  const [startInPrep, setStartInPrep] = useState(false);
  const [isTentative, setIsTentative] = useState(false);
  const [initiatedBySide, setInitiatedBySide] = useState<"csi" | "university" | "program_ops">("csi");
  const universities = useApi(() => api.get<University[]>("/universities/"), []);
  const terms = useApi(() => api.get<Term[]>("/terms/"), []);
  const [created, setCreated] = useState<Term[]>([]);
  const semesters = [...created, ...(terms.data ?? []).filter((term) => !created.some((item) => item.id === term.id))];
  const termsReady = !terms.loading && terms.data !== undefined;
  const [termId, setTermId] = useState("");
  const [selected, setSelected] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!termsReady || termId || !semesters.length) return;
    const preferred = semesters.find((term) => isRunning(term)) ?? semesters[0];
    setTermId(preferred.id);
  }, [termsReady, termId, semesters]);

  const activeTerm = termId;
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
        ask_csi_head: startInPrep ? false : askHead,
        start_in_prep: startInPrep,
        is_tentative: isTentative,
        initiated_by_side: initiatedBySide,
      });
      toast(
        startInPrep
          ? `Created ${selected.length} rollout${selected.length === 1 ? "" : "s"} in prep.`
          : askHead
            ? "Submitted to the CSI Head for approval."
            : `Sent to ${selected.length} universit${selected.length === 1 ? "y" : "ies"}.`,
      );
      onShared();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal open title={`Send ${course.code} Base ${course.latest_base_version?.label ?? ""}`} onClose={onClose} wide>
      <div className="space-y-3">
        <ErrorBanner message={error} />
        {step === "confirm" ? (
          <>
            <p className="text-sm text-gray-800">
              {startInPrep
                ? `Create ${selected.length} internal rollout${selected.length === 1 ? "" : "s"} in “Preparing for university”?`
                : askHead
                  ? `Ask the CSI Head to approve sending to ${selected.length} universit${selected.length === 1 ? "y" : "ies"}?`
                  : `Send the current base document to ${selected.length} universit${selected.length === 1 ? "y" : "ies"} now? Universities will be able to review once the Head approves (if applicable).`}
            </p>
            <div className="flex justify-end gap-2">
              <Button variant="secondary" onClick={() => setStep("form")}>
                Back
              </Button>
              <Button busy={busy} onClick={() => void share()}>
                Confirm
              </Button>
            </div>
          </>
        ) : (
          <>
        <p className="text-xs text-gray-500">
          Each university gets its own rollout, starting from the latest base version ({formatDateTime(course.latest_base_version?.created_at)}), owned by that university's CSI coordinator.
        </p>
        <div className="block text-sm">
          <span className="mb-1 block font-medium text-gray-900">Semester</span>
          {terms.loading && !terms.data ? (
            <Spinner />
          ) : (
            <SemesterPicker
              semesters={semesters}
              value={activeTerm}
              onChange={(id) => {
                setTermId(id);
                setSelected([]);
              }}
              onCreated={(semester) => {
                setCreated((current) => [semester, ...current]);
                setTermId(semester.id);
                setSelected([]);
              }}
            />
          )}
        </div>
        <div className="block text-sm">
          <span className="mb-1 block font-medium text-gray-900">Universities</span>
          {universities.loading && !universities.data ? (
            <Spinner />
          ) : (
            <UniversityPicker
              ready={!!activeTerm}
              universities={universities.data ?? []}
              alreadyShared={alreadyShared}
              selected={selected}
              onChange={setSelected}
            />
          )}
        </div>
        <div className="block text-sm">
          <label className="mb-1 block font-medium text-gray-900" htmlFor="initiated-by-side">
            Initiated by
          </label>
          <select
            id="initiated-by-side"
            value={initiatedBySide}
            onChange={(event) => setInitiatedBySide(event.target.value as "csi" | "university" | "program_ops")}
            className="w-full rounded-md border border-gray-300 bg-white px-2.5 py-1.5 text-sm text-gray-900"
          >
            <option value="csi">CSI Team</option>
            <option value="university">University</option>
            <option value="program_ops">Program Ops</option>
          </select>
        </div>
        <div className="space-y-2 rounded-md border border-gray-200 bg-gray-50 p-3 text-sm">
          <label className="flex items-start gap-2">
            <input type="checkbox" checked={isTentative} onChange={(event) => setIsTentative(event.target.checked)} className="mt-1" />
            <span>
              <span className="font-medium text-gray-900">Mark as tentative curriculum</span>
              <span className="block text-xs text-gray-500">Use when sharing a yearly or early-draft plan that may be revised before delivery.</span>
            </span>
          </label>
          <label className="flex items-start gap-2">
            <input type="checkbox" checked={startInPrep} onChange={(event) => setStartInPrep(event.target.checked)} className="mt-1" />
            <span>
              <span className="font-medium text-gray-900">Start in prep (tailor with SMEs before sending)</span>
              <span className="block text-xs text-gray-500">Keeps the rollout internal in “Preparing for university” so you can upload a university-specific v1 first.</span>
            </span>
          </label>
        </div>
        {!startInPrep && <AskHeadToggle checked={askHead} onChange={setAskHead} hint="The universities see it only after the Head approves." />}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button busy={busy} disabled={!activeTerm || !selected.length} onClick={() => setStep("confirm")}>
            {startInPrep ? "Create in prep" : askHead ? "Ask the CSI Head" : "Send to universities"}
            {selected.length > 1 ? ` (${selected.length})` : ""}
          </Button>
        </div>
          </>
        )}
      </div>
    </Modal>
  );
}
