import { Info, Upload } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useState, type ReactNode } from "react";
import { Link, useParams } from "react-router-dom";

import { api } from "../api/client";
import type { RolloutDetail, RolloutStatus } from "../api/types";
import { useCan } from "../auth/AuthContext";
import { ActivityPanel } from "../components/ActivityPanel";
import { ContentPanel } from "../components/ContentPanel";
import { DocumentViewer } from "../components/DocumentViewer";
import { RequestBanner } from "../components/RequestBanner";
import { SidePanelLayout, SidePanelToggle, useSidePanel } from "../components/SidePanelLayout";
import { StatusStepper } from "../components/StatusStepper";
import { TransitionActions, type TransitionPayload } from "../components/TransitionActions";
import { VersionTimeline } from "../components/VersionTimeline";
import { VersionUploadModal } from "../components/VersionUploadModal";
import { Button, Card, ErrorBanner, PageHeader, Spinner, STATUS_LABELS, StatusPill } from "../components/ui";
import { formatDateTime, timeSince } from "../lib/format";
import { EASE_OUT } from "../lib/motion";
import { useApi } from "../lib/useApi";

const STEP_LABELS: Record<string, string> = {
  awaiting_university_review: "University review",
  approved_by_university: "Approved by university",
  with_content_team: "Content team",
  ready_for_csi_testing: "CSI testing",
  live: "Live",
};
/** The content team's work and CSI's testing happen after the university's approval, out of their sight. */
const INTERNAL_STEPS = ["with_content_team", "ready_for_csi_testing"];
/** Where each status sits on the main path. The CSI Head's review (only when a coordinator asks) sits on the
 *  way to the university; the two "requested" statuses are a step sent back. */
const STEP_OF: Record<RolloutStatus, string> = {
  awaiting_csi_head: "awaiting_university_review",
  csi_head_changes_requested: "awaiting_university_review",
  awaiting_university_review: "awaiting_university_review",
  university_edits_requested: "awaiting_university_review",
  approved_by_university: "approved_by_university",
  with_content_team: "with_content_team",
  ready_for_csi_testing: "ready_for_csi_testing",
  university_beta_review: "ready_for_csi_testing",
  live: "live",
};
const RETURNED: RolloutStatus[] = ["csi_head_changes_requested", "university_edits_requested"];
const CSI_EDITABLE: RolloutStatus[] = ["awaiting_csi_head", "csi_head_changes_requested", "university_edits_requested"];
const HEAD_REVIEW: RolloutStatus[] = ["awaiting_csi_head", "csi_head_changes_requested"];
const CONTENT_PHASE: RolloutStatus[] = ["with_content_team", "ready_for_csi_testing", "university_beta_review"];

export function RolloutDetailPage() {
  const { rolloutId = "" } = useParams();
  const can = useCan();
  const rollout = useApi(() => api.get<RolloutDetail>(`/rollouts/${rolloutId}/`), [rolloutId]);
  const [uploading, setUploading] = useState(false);
  const [activityKey, setActivityKey] = useState(0);
  const [viewingId, setViewingId] = useState<string | null>(null);
  const [activityOpen, setActivityOpen] = useSidePanel();

  if (rollout.loading && !rollout.data) return <Spinner />;
  if (rollout.error || !rollout.data) return <ErrorBanner message={rollout.error ?? "Rollout not found."} />;
  const data = rollout.data;
  const internal = can("view_internal");
  const steps = Object.keys(STEP_LABELS)
    .filter((value) => internal || !INTERNAL_STEPS.includes(value))
    .map((value) => ({
      value,
      label: value === STEP_OF[data.status] ? STATUS_LABELS[data.status] : STEP_LABELS[value],
    }));

  const refresh = async () => {
    await rollout.reload();
    setActivityKey((key) => key + 1);
  };

  const transition = async (payload: TransitionPayload) => {
    await api.post(`/rollouts/${rolloutId}/transition/`, payload);
    await refresh();
  };

  const rolloutVersionCount = data.versions.filter((version) => !version.is_base).length;
  const composerHint = !internal
    ? "CSI and your university see comments."
    : HEAD_REVIEW.includes(data.status)
      ? "CSI only: the university doesn't see comments while the CSI Head is reviewing."
      : CONTENT_PHASE.includes(data.status) || can("prepare_content")
        ? "CSI and the content team only: the university doesn't see comments while the course is prepared."
        : data.sent_to_university_at
          ? "The university sees comments."
          : "CSI only until this is sent to the university.";

  return (
    <SidePanelLayout
      open={activityOpen}
      onClose={() => setActivityOpen(false)}
      panel={<ActivityPanel key={activityKey} scope={{ rollout: rolloutId }} universityId={data.university.id} composerHint={composerHint} onClose={() => setActivityOpen(false)} />}
    >
      <div className="space-y-6">
        <PageHeader
          title={
            <span className="flex items-center gap-3">
              {data.university.code} · {data.course.code} {data.course.title}
              <StatusPill status={data.status} />
            </span>
          }
          subtitle={`${data.term.name} · Coordinator: ${data.coordinator?.full_name ?? "—"}`}
          actions={
            <>
              <TransitionActions actions={data.available_actions} onSubmit={transition} />
              <SidePanelToggle open={activityOpen} onToggle={() => setActivityOpen(!activityOpen)} />
            </>
          }
        />

        <RequestBanner rounds={data.requests} universityCode={data.university.code} internal={internal} editSla={internal ? data.edit_sla : null} />

        <Card>
          <StatusStepper steps={steps} current={STEP_OF[data.status]} complete={data.status === "live"} failed={RETURNED.includes(data.status)} />
          <AnimatePresence mode="wait">
            <motion.div
              key={data.status}
              initial={{ opacity: 0, y: 4 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -4 }}
              transition={{ duration: 0.2, ease: EASE_OUT }}
              className="mt-5 flex flex-wrap items-start gap-2 rounded-md bg-gray-50 px-3 py-2 text-sm text-gray-700"
            >
              <Info className="mt-0.5 size-4 shrink-0 text-blue-500" />
              <span className="flex-1">{nextStepText(data, internal)}</span>
            </motion.div>
          </AnimatePresence>
        </Card>

        <div className={activityOpen ? "grid gap-6 xl:grid-cols-3" : "grid gap-6 lg:grid-cols-3"}>
          <div className={activityOpen ? "space-y-6 xl:col-span-2" : "space-y-6 lg:col-span-2"}>
            <Card
              title="Course document versions"
              actions={
                can("manage_courses") &&
                CSI_EDITABLE.includes(data.status) && (
                  <Button onClick={() => setUploading(true)}>
                    <Upload className="h-4 w-4" /> Upload new version
                  </Button>
                )
              }
            >
              {data.newer_base_version_number && (
                <motion.p initial={{ opacity: 0, y: -4 }} animate={{ opacity: 1, y: 0 }} className="mb-4 rounded-md bg-amber-50 px-3 py-2 text-sm text-amber-800">
                  NIAT published <span className="font-semibold">Base v{data.newer_base_version_number}</span> after this rollout's current version. If its changes apply to{" "}
                  {data.university.code}, merge them and upload a new version here.{" "}
                  <Link to={`/courses/${data.course.id}`} className="font-medium underline">
                    View base versions
                  </Link>
                </motion.p>
              )}
              {internal && data.released_version && data.released_version.id !== data.current_version.id && (
                <p className="mb-4 rounded-md bg-violet-50 px-3 py-2 text-sm text-violet-800">
                  The university still sees <span className="font-semibold">{data.released_version.is_base ? "Base " : ""}{data.released_version.label}</span>. Newer versions reach them when CSI sends the revision.
                </p>
              )}
              <VersionTimeline versions={data.versions} onView={(version) => setViewingId(version.id)} />
            </Card>
          </div>

          <div className="space-y-6">
            {internal && <ContentPanel key={`${data.status}-${data.content_stage}`} rollout={data} onChanged={refresh} />}
            <Card title="Details">
              <dl className="space-y-3 text-sm">
                <Detail label="University">{data.university.name}</Detail>
                <Detail label="Course">
                  <Link to={`/courses/${data.course.id}`} className="text-blue-600 hover:underline">
                    {data.course.code} · {data.course.title}
                  </Link>
                </Detail>
                <Detail label="Semester">{data.term.name}</Detail>
                {internal && (
                  <Detail label="Raised">
                    {formatDateTime(data.raised_at)} by {data.raised_by.full_name}
                  </Detail>
                )}
                {data.sent_to_university_at && <Detail label="Sent to the university">{formatDateTime(data.sent_to_university_at)}</Detail>}
                {data.approved_at && (
                  <Detail label="Approved by the university">
                    {formatDateTime(data.approved_at)}
                    {data.approved_by && ` by ${data.approved_by.full_name}`}
                    {data.approval_note && <div className="mt-1 text-xs text-gray-500">“{data.approval_note}”</div>}
                  </Detail>
                )}
                {data.live_at && <Detail label="Live since">{formatDateTime(data.live_at)}</Detail>}
              </dl>
            </Card>
          </div>
        </div>

        <DocumentViewer versions={data.versions} openId={viewingId} onClose={() => setViewingId(null)} />
        <VersionUploadModal
          open={uploading}
          title={`Upload v${rolloutVersionCount + 1} for ${data.university.code}`}
          hint="Then send it to the university, or ask the CSI Head to approve it first."
          endpoint={`/rollouts/${rolloutId}/versions/`}
          onClose={() => setUploading(false)}
          onSaved={() => void refresh()}
        />
      </div>
    </SidePanelLayout>
  );
}

function Detail({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <dt className="text-xs uppercase tracking-wide text-gray-400">{label}</dt>
      <dd className="mt-0.5 text-gray-800">{children}</dd>
    </div>
  );
}

function nextStepText(rollout: RolloutDetail, internal: boolean): string {
  const since = timeSince(rollout.status_changed_at);
  switch (rollout.status) {
    case "awaiting_csi_head":
      return rollout.sent_to_university_at
        ? `The coordinator asked the CSI Head to approve this revision (${since}). The university keeps seeing the last version until then.`
        : `The coordinator asked the CSI Head to approve before it goes out (${since}). The university can't see this course yet.`;
    case "csi_head_changes_requested":
      return "The CSI Head requested changes (see above). Update the document or discuss, then ask the Head again.";
    case "awaiting_university_review":
      return internal
        ? `With the university's Academic Head for review (${since}). They approve it or request edits.`
        : "Review the course document below. Approve it, or request edits with what should change.";
    case "university_edits_requested":
      return internal
        ? "The university requested edits (see above). Update the document or discuss, then send the revision to the university, or ask the CSI Head to approve it first."
        : `You requested edits ${since} ago. CSI is revising the document; you'll be notified when the revision is ready.`;
    case "approved_by_university":
      return internal
        ? "Approved by the university. Hand it over to a content team to build the course content and load it."
        : "You approved this course. CSI will prepare it and let you know when it is live.";
    case "with_content_team":
      return `With ${rollout.content_team?.name ?? "the content team"} (${since})${rollout.content_stage_display ? `, ${rollout.content_stage_display.toLowerCase()}` : ""}. They build the course content and slides from the approved document, load it, then hand it back to CSI with a beta link for testing.`;
    case "ready_for_csi_testing":
      return `Back with CSI for testing (${since}). Test the beta, then send it back to the content team with what to fix, record that the university is reviewing it, or mark it Live.`;
    case "university_beta_review":
      return `The university is reviewing the beta (${since}). Mark it Live once they confirm, or send it back to the content team with their changes.`;
    case "live":
      return "Live. The course document is frozen for this semester.";
  }
}
