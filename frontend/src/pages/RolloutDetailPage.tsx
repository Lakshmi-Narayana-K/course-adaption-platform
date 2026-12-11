import { Info, Upload } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useState, type ReactNode } from "react";
import { Link, useParams } from "react-router-dom";

import { api } from "../api/client";
import type { RequestRound, RolloutDetail, RolloutStatus } from "../api/types";
import { useCan } from "../auth/AuthContext";
import { ActivityPanel } from "../components/ActivityPanel";
import { ContentPanel, CourseProgressPanel } from "../components/ContentPanel";
import { DocumentViewer } from "../components/DocumentViewer";
import { RequestBanner } from "../components/RequestBanner";
import { SidePanelLayout, SidePanelToggle, useSidePanel } from "../components/SidePanelLayout";
import { StatusStepper } from "../components/StatusStepper";
import { TransitionActions, type TransitionPayload } from "../components/TransitionActions";
import { VersionTimeline } from "../components/VersionTimeline";
import { VersionUploadModal } from "../components/VersionUploadModal";
import { Button, Card, ErrorBanner, PageHeader, CONTENT_STAGE_LABELS, Spinner, STATUS_LABELS, StatusPill } from "../components/ui";
import { formatDateTime, timeSince } from "../lib/format";
import { EASE_OUT } from "../lib/motion";
import { useApi } from "../lib/useApi";

const STEP_LABELS: Record<string, string> = {
  awaiting_university_review: "University review",
  approved_by_university: "Approved by university",
  with_content_team: "Content team",
  ready_for_csi_testing: "Beta testing",
  production_check: "Production",
  live: "Live",
};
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
  beta_changes_requested: "ready_for_csi_testing",
  beta_approved_by_university: "ready_for_csi_testing",
  production_check: "production_check",
  live: "live",
};
const RETURNED: RolloutStatus[] = ["csi_head_changes_requested", "university_edits_requested"];
const CSI_EDITABLE: RolloutStatus[] = ["awaiting_csi_head", "csi_head_changes_requested", "university_edits_requested"];
const HEAD_REVIEW: RolloutStatus[] = ["awaiting_csi_head", "csi_head_changes_requested"];
const CONTENT_PHASE: RolloutStatus[] = [
  "with_content_team",
  "ready_for_csi_testing",
  "university_beta_review",
  "beta_changes_requested",
  "beta_approved_by_university",
  "production_check",
];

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
    .map((value) => ({
      value,
      label:
        value !== STEP_OF[data.status]
          ? STEP_LABELS[value]
          : data.status === "with_content_team" && data.content_stage
            ? CONTENT_STAGE_LABELS[data.content_stage]
            : STATUS_LABELS[data.status],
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
      : can("prepare_content")
        ? "CSI and your team only: the university doesn't see the content team's comments."
        : CONTENT_PHASE.includes(data.status)
          ? "The university sees your comments. The content team's comments stay within CSI."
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
              <StatusPill status={data.status} stage={data.content_stage} />
            </span>
          }
          subtitle={`${data.term.name} · Coordinator: ${data.coordinator?.full_name ?? "—"}`}
          actions={
            <>
              <TransitionActions actions={data.available_actions} onSubmit={transition} warnings={openEditWarnings(data.requests)} defaultReasons={forwardedBetaChanges(data.requests)} />
              <SidePanelToggle open={activityOpen} onToggle={() => setActivityOpen(!activityOpen)} />
            </>
          }
        />

        <RequestBanner
          rounds={data.requests}
          universityCode={data.university.code}
          internal={internal}
          editSla={internal ? data.edit_sla : null}
          rolloutId={rolloutId}
          canMarkEdits={internal && can("manage_courses")}
          canAddEdits={!internal && can("review_rollout")}
          onChanged={refresh}
        />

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
            {internal ? <ContentPanel key={`${data.status}-${data.content_stage}`} rollout={data} onChanged={refresh} /> : <CourseProgressPanel rollout={data} />}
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

function openUniversityRound(rounds: RequestRound[]): RequestRound | undefined {
  return rounds.find((round) => round.requested_by === "university" && round.state !== "addressed");
}

/** Sending a revision or a new beta with edits not ticked off is allowed, but worth a second look. */
function openEditWarnings(rounds: RequestRound[]): Record<string, string> {
  const open = openUniversityRound(rounds);
  const pending = open?.edits.filter((edit) => !edit.done).length ?? 0;
  if (!open || !pending) return {};
  const text = `${pending} of ${open.edits.length} requested ${open.about === "beta" ? "changes" : "edits"} ${pending === 1 ? "isn't" : "aren't"} marked done. You can still send; the university will see which ones were made.`;
  return open.about === "beta" ? { share_beta_with_university: text } : { send_to_university: text, submit_to_csi_head: text, approve_and_send: text };
}

/** CSI passes the university's beta changes on to the content team, editing them as needed. */
function forwardedBetaChanges(rounds: RequestRound[]): Record<string, string> {
  const open = openUniversityRound(rounds);
  if (open?.about !== "beta") return {};
  const points = open.edits.length ? open.edits.map((edit, index) => `${index + 1}. ${edit.description}`).join("\n") : open.reason;
  return { request_content_fixes: `The university asked for:\n${points}` };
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
      if (!internal) return `CSI is preparing your course (${since}): building the content and loading it. Next, CSI tests it on beta.`;
      return `With ${rollout.content_team?.name ?? "the content team"} (${since}). They build the course content and slides from the approved document, load it, then push it to beta for CSI testing.`;
    case "ready_for_csi_testing":
      if (!internal) return `CSI is testing the course on beta (${since}). They may share the beta with you to review.`;
      return `On beta for CSI testing (${since}). Test it, share it with the university if needed, or send it back to the content team with what to fix. The content team pushes to production when ready.`;
    case "university_beta_review":
      if (!internal) return `The beta is ready for you (${since}). Open it from Course preparation, then approve it or request changes.`;
      return `The university is reviewing the beta (${since}). They approve it or request changes; production waits for their approval. If they approved outside the platform, record it.`;
    case "beta_changes_requested":
      if (!internal) return `You requested changes to the beta ${since} ago. CSI is on it; you'll be notified when the updated beta is shared.`;
      return `The university requested changes to the beta (see above, ${since}). Reply in the comments, then send them back to the content team, or share the beta again if nothing needs to change.`;
    case "beta_approved_by_university":
      if (!internal) return `You approved the beta (${since}). The content team pushes it to production next, then CSI checks it before it goes live.`;
      return `The university approved the beta (${since}). The content team pushes it to production next.`;
    case "production_check":
      if (!internal) return `The course is on production (${since}). CSI is doing a final check before it goes live.`;
      return `Pushed to production (${since}). Check the course on production, then mark it Live, or send it back to the content team with what to fix.`;
    case "live":
      return "Live. The course document is frozen for this semester.";
  }
}
