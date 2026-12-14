import { ExternalLink, Info, Upload } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useState, type ReactNode } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { api } from "../api/client";
import type { Meta, RequestRound, RolloutDeviation, RolloutDetail, RolloutStatus } from "../api/types";
import { useCan } from "../auth/AuthContext";
import { ActivityPanel } from "../components/ActivityPanel";
import { ContentPanel, ProgramOpsPanel } from "../components/ContentPanel";
import { DocumentViewer } from "../components/DocumentViewer";
import { RequestBanner } from "../components/RequestBanner";
import { SidePanelLayout, SidePanelToggle, useSidePanel } from "../components/SidePanelLayout";
import { SlotFeasibilityCard } from "../components/SlotFeasibilityCard";
import { StatusStepper } from "../components/StatusStepper";
import { TransitionActions, type TransitionPayload } from "../components/TransitionActions";
import { VersionTimeline } from "../components/VersionTimeline";
import { VersionUploadModal } from "../components/VersionUploadModal";
import {
  Badge,
  Button,
  Card,
  CONTENT_STAGE_LABELS,
  ErrorBanner,
  Field,
  Input,
  PageHeader,
  Select,
  Spinner,
  STATUS_LABELS,
  StatusPill,
  TextArea,
} from "../components/ui";
import { formatDateTime, timeSince } from "../lib/format";
import { EASE_OUT } from "../lib/motion";
import { errorMessage, useApi } from "../lib/useApi";

const STEP_LABELS: Record<string, string> = {
  preparing_for_university: "Prep (CSI)",
  awaiting_university_review: "University review",
  approved_by_university: "Approved by university",
  with_content_team: "Content team",
  csi_sequence_review: "Sequence & slots",
  with_program_ops: "Program Ops",
  live: "Live",
};

const INTERNAL_ONLY_STEPS = new Set([
  "preparing_for_university",
  "with_content_team",
  "csi_sequence_review",
  "with_program_ops",
]);

/** Where each status sits on the main path. */
const STEP_OF: Record<RolloutStatus, string> = {
  adaptation_requested: "awaiting_university_review",
  adaptation_declined: "awaiting_university_review",
  preparing_for_university: "preparing_for_university",
  awaiting_csi_head: "awaiting_university_review",
  csi_head_changes_requested: "awaiting_university_review",
  awaiting_university_review: "awaiting_university_review",
  university_edits_requested: "awaiting_university_review",
  approved_by_university: "approved_by_university",
  with_content_team: "with_content_team",
  csi_sequence_review: "csi_sequence_review",
  with_program_ops: "with_program_ops",
  live: "live",
};
const RETURNED: RolloutStatus[] = ["csi_head_changes_requested", "university_edits_requested"];
const CSI_EDITABLE: RolloutStatus[] = [
  "preparing_for_university",
  "awaiting_csi_head",
  "csi_head_changes_requested",
  "university_edits_requested",
];
const HEAD_REVIEW: RolloutStatus[] = ["awaiting_csi_head", "csi_head_changes_requested"];
const POST_APPROVAL_INTERNAL: RolloutStatus[] = ["with_content_team", "csi_sequence_review", "with_program_ops"];

export function RolloutDetailPage() {
  const { rolloutId = "" } = useParams();
  const navigate = useNavigate();
  const can = useCan();
  const rollout = useApi(() => api.get<RolloutDetail>(`/rollouts/${rolloutId}/`), [rolloutId]);
  const [uploading, setUploading] = useState(false);
  const [togglingTentative, setTogglingTentative] = useState(false);
  const [activityKey, setActivityKey] = useState(0);
  const [viewingId, setViewingId] = useState<string | null>(null);
  const [activityOpen, setActivityOpen] = useSidePanel();

  if (rollout.loading && !rollout.data) return <Spinner />;
  if (rollout.error || !rollout.data) return <ErrorBanner message={rollout.error ?? "Rollout not found."} />;
  const data = rollout.data;
  const internal = can("view_internal");
  const showPrepStep = internal && data.status === "preparing_for_university";
  const steps = Object.keys(STEP_LABELS)
    .filter((value) => {
      if (!internal && INTERNAL_ONLY_STEPS.has(value)) return false;
      if (value === "preparing_for_university" && !showPrepStep) return false;
      return true;
    })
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

  const declineAdaptation = async () => {
    await api.post(`/rollouts/${rolloutId}/decline-adaptation/`, { reason: "Not offered this term." });
    navigate("/rollouts");
  };

  const toggleTentative = async () => {
    setTogglingTentative(true);
    try {
      await api.patch(`/rollouts/${rolloutId}/`, { is_tentative: !data.is_tentative });
      await refresh();
    } finally {
      setTogglingTentative(false);
    }
  };

  const rolloutVersionCount = data.versions.filter((version) => !version.is_base).length;
  const composerHint = !internal
    ? "CSI and your university see comments."
    : HEAD_REVIEW.includes(data.status)
      ? "CSI only: the university doesn't see comments while the CSI Head is reviewing."
      : data.status === "preparing_for_university"
        ? "CSI only while preparing this course for the university."
        : POST_APPROVAL_INTERNAL.includes(data.status) || can("prepare_content") || can("load_teachos")
          ? "Internal only (CSI, Content Team, Program Ops): the university doesn't see post-approval internal comments."
          : data.sent_to_university_at
            ? "The university sees comments."
            : "CSI only until this is sent to the university.";

  return (
    <SidePanelLayout
      open={activityOpen}
      onClose={() => setActivityOpen(false)}
      panel={
        <ActivityPanel
          key={activityKey}
          scope={{ rollout: rolloutId }}
          universityId={data.university.id}
          composerHint={composerHint}
          onClose={() => setActivityOpen(false)}
        />
      }
    >
      <div className="space-y-6">
        <PageHeader
          title={
            <span className="flex flex-wrap items-center gap-2.5">
              {data.university.code} · {data.course.code} {data.course.title}
              <StatusPill status={data.status} stage={data.content_stage} />
              {data.is_tentative && <Badge tone="amber">Tentative</Badge>}
            </span>
          }
          subtitle={`${data.term.name} · Coordinator: ${data.coordinator?.full_name ?? "—"}`}
          actions={
            <>
              <TransitionActions
                actions={data.available_actions}
                onSubmit={transition}
                warnings={openEditWarnings(data.requests)}
                initialLearningPortalUrl={data.learning_portal_url ?? ""}
                initialProdSequenceUrl={data.prod_sequence_url ?? ""}
                initialEstimatedSlots={data.estimated_slots_required}
                initialAvailableSlotsNote={data.available_slots_note ?? ""}
              />
              {internal && data.status === "adaptation_requested" && can("manage_courses") && (
                <Button variant="secondary" onClick={() => void declineAdaptation()}>
                  Decline request
                </Button>
              )}
              <SidePanelToggle open={activityOpen} onToggle={() => setActivityOpen(!activityOpen)} />
            </>
          }
        />

        {data.adaptation_request_note && (
          <Card>
            <p className="text-sm text-gray-700">
              <span className="font-medium text-gray-900">Adaptation request note: </span>
              {data.adaptation_request_note}
            </p>
          </Card>
        )}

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
          <StatusStepper
            steps={steps}
            current={STEP_OF[data.status]}
            complete={data.status === "live"}
            failed={RETURNED.includes(data.status)}
          />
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
                <motion.p
                  initial={{ opacity: 0, y: -4 }}
                  animate={{ opacity: 1, y: 0 }}
                  className="mb-4 rounded-md bg-amber-50 px-3 py-2 text-sm text-amber-800"
                >
                  NIAT published <span className="font-semibold">Base v{data.newer_base_version_number}</span> after this
                  rollout's current version. If its changes apply to {data.university.code}, merge them and upload a new
                  version here.{" "}
                  <Link to={`/courses/${data.course.id}`} className="font-medium underline">
                    View base versions
                  </Link>
                </motion.p>
              )}
              {internal && data.released_version && data.released_version.id !== data.current_version.id && (
                <p className="mb-4 rounded-md bg-violet-50 px-3 py-2 text-sm text-violet-800">
                  The university still sees{" "}
                  <span className="font-semibold">
                    {data.released_version.is_base ? "Base " : ""}
                    {data.released_version.label}
                  </span>
                  . Newer versions reach them when CSI sends the revision.
                </p>
              )}
              <VersionTimeline versions={data.versions} onView={(version) => setViewingId(version.id)} />
            </Card>
          </div>

          <div className="space-y-6">
            {internal && (
              <>
                <SlotFeasibilityCard rollout={data} onChanged={refresh} />
                <DeviationRegister rolloutId={rolloutId} deviations={data.deviations ?? []} canRecord={can("record_deviations")} onChanged={refresh} />
                <ContentPanel key={`${data.status}-${data.content_stage}`} rollout={data} onChanged={refresh} />
                <ProgramOpsPanel rollout={data} />
              </>
            )}
            <Card title="Details">
              <dl className="space-y-3 text-sm">
                <Detail label="University">{data.university.name}</Detail>
                <Detail label="Course">
                  <Link to={`/courses/${data.course.id}`} className="text-blue-600 hover:underline">
                    {data.course.code} · {data.course.title}
                  </Link>
                </Detail>
                <Detail label="Semester">{data.term.name}</Detail>
                {internal && <Detail label="Initiated by">{data.initiated_by_side_display}</Detail>}
                {(data.is_tentative || (internal && can("manage_rollouts") && data.status !== "live")) && (
                  <Detail label="Curriculum status">
                    <div className="flex items-center justify-between gap-2">
                      <span>{data.is_tentative ? "Tentative (subject to revision)" : "Finalized"}</span>
                      {internal && can("manage_rollouts") && data.status !== "live" && (
                        <Button variant="ghost" busy={togglingTentative} onClick={() => void toggleTentative()}>
                          {data.is_tentative ? "Mark finalized" : "Mark tentative"}
                        </Button>
                      )}
                    </div>
                  </Detail>
                )}
                {internal && (
                  <Detail label="Created">
                    {formatDateTime(data.raised_at)} by {data.raised_by.full_name}
                  </Detail>
                )}
                {data.sent_to_university_at && (
                  <Detail label="Sent to the university">{formatDateTime(data.sent_to_university_at)}</Detail>
                )}
                {data.approved_at && (
                  <Detail label="Approved by the university">
                    {formatDateTime(data.approved_at)}
                    {data.approved_by && ` by ${data.approved_by.full_name}`}
                    {data.approval_note && <div className="mt-1 text-xs text-gray-500">“{data.approval_note}”</div>}
                    {data.approval_reference_url && (
                      <a
                        href={data.approval_reference_url}
                        target="_blank"
                        rel="noreferrer noopener"
                        className="mt-1 inline-flex items-center gap-1 break-all text-xs text-blue-600 hover:underline"
                      >
                        Approval reference <ExternalLink className="size-3 shrink-0" />
                      </a>
                    )}
                    {(data.bos_meeting_date || data.bos_resolution_reference || data.bos_minutes_url) && (
                      <motion.div layout className="mt-2 space-y-1 text-xs text-gray-600">
                        {data.bos_meeting_date && <div>BoS meeting: {data.bos_meeting_date}</div>}
                        {data.bos_resolution_reference && <div>Resolution: {data.bos_resolution_reference}</div>}
                        {data.bos_minutes_url && (
                          <a href={data.bos_minutes_url} target="_blank" rel="noreferrer noopener" className="text-blue-600 hover:underline">
                            BoS minutes
                          </a>
                        )}
                      </motion.div>
                    )}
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

/** Sending a revision with edits not ticked off is allowed, but worth a second look. */
function openEditWarnings(rounds: RequestRound[]): Record<string, string> {
  const open = openUniversityRound(rounds);
  const pending = open?.edits.filter((edit) => !edit.done).length ?? 0;
  if (!open || !pending) return {};
  const text = `${pending} of ${open.edits.length} requested edits ${pending === 1 ? "isn't" : "aren't"} marked done. You can still send; the university will see which ones were made.`;
  return { send_to_university: text, submit_to_csi_head: text, approve_and_send: text };
}

function DeviationRegister({
  rolloutId,
  deviations,
  canRecord,
  onChanged,
}: {
  rolloutId: string;
  deviations: RolloutDeviation[];
  canRecord: boolean;
  onChanged: () => Promise<void>;
}) {
  const meta = useApi(() => api.get<Meta>("/meta/"), []);
  const [category, setCategory] = useState("content");
  const [summary, setSummary] = useState("");
  const [differs, setDiffers] = useState("");
  const [bosReason, setBosReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const categories =
    meta.data?.enums.DeviationCategory?.map((c) => ({ value: c.value, label: c.label })) ?? [
      { value: "content", label: "Content" },
    ];

  const save = async () => {
    setBusy(true);
    setError(null);
    try {
      await api.post(`/rollouts/${rolloutId}/deviations/`, {
        category,
        summary,
        differs_from_base: differs,
        bos_reason: bosReason,
      });
      setSummary("");
      setDiffers("");
      setBosReason("");
      await onChanged();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card title="Deviation register">
      <p className="mb-3 text-xs text-gray-500">Structured record of what differs from the NIAT base and why BoS approved it.</p>
      {deviations.length > 0 ? (
        <ul className="mb-3 space-y-2 text-sm">
          {deviations.map((item) => (
            <li key={item.id} className="rounded-md border border-gray-100 px-3 py-2">
              <motion.div layout className="font-medium text-gray-900">
                {item.summary}{" "}
                <span className="text-xs font-normal text-gray-500">({item.category_display})</span>
              </motion.div>
              <div className="mt-1 text-gray-700">{item.differs_from_base}</div>
              {item.bos_reason && <div className="mt-1 text-xs text-gray-500">BoS: {item.bos_reason}</div>}
            </li>
          ))}
        </ul>
      ) : (
        <p className="mb-3 text-sm text-gray-500">No deviations recorded yet.</p>
      )}
      {canRecord && (
        <>
          <ErrorBanner message={error} />
          <div className="space-y-2">
            <Field label="Category">
              <Select aria-label="Deviation category" value={category} onChange={(e) => setCategory(e.target.value)} options={categories} />
            </Field>
            <Field label="Summary">
              <Input value={summary} onChange={(e) => setSummary(e.target.value)} />
            </Field>
            <Field label="Differs from NIAT base">
              <TextArea value={differs} onChange={(e) => setDiffers(e.target.value)} rows={2} />
            </Field>
            <Field label="BoS reason (optional)">
              <TextArea value={bosReason} onChange={(e) => setBosReason(e.target.value)} rows={2} />
            </Field>
            <Button disabled={busy || !summary.trim() || !differs.trim()} onClick={() => void save()}>
              Record deviation
            </Button>
          </div>
        </>
      )}
    </Card>
  );
}

function nextStepText(rollout: RolloutDetail, internal: boolean): string {
  const since = timeSince(rollout.status_changed_at);
  switch (rollout.status) {
    case "adaptation_requested":
      return internal
        ? `The university requested this adaptation (${since}). Accept to start prep, or decline if you cannot offer it this term.`
        : `Your adaptation request was sent to CSI (${since}). They will accept and prepare the course document.`;
    case "adaptation_declined":
      return internal
        ? `CSI declined this adaptation request (${since}). The university can discuss and re-request when ready.`
        : `CSI could not offer this adaptation (${since}). Contact your coordinator if you still need the course.`;
    case "preparing_for_university":
      return `Preparing the university-specific document with SMEs (${since}). Upload a tailored version if needed, then send it to the university or ask the CSI Head to review first.`;
    case "awaiting_csi_head":
      return rollout.sent_to_university_at
        ? `The coordinator asked the CSI Head to approve this revision (${since}). The university keeps seeing the last version until then.`
        : `The coordinator asked the CSI Head to approve before it goes out (${since}). The university can't see this course yet.`;
    case "csi_head_changes_requested":
      return "The CSI Head requested changes (see above). Update the document or discuss, then ask the Head again.";
    case "awaiting_university_review":
      return internal
        ? `With the university's professionals for review (${since}). They approve the document or request edits.`
        : "Review the course document below. Approve it, or request edits with what should change.";
    case "university_edits_requested":
      return internal
        ? "The university requested edits (see above). Update the document or discuss, then send the revision to the university, or ask the CSI Head to approve it first."
        : `You requested edits ${since} ago. CSI is revising the document; you'll be notified when the revision is ready.`;
    case "approved_by_university":
      return internal
        ? "Approved by the university. Hand it over to a content team to build and load it on learning.ccbp and prepare the Prod Sequence."
        : "You approved this course document. NxtWave is preparing it for delivery and will notify you once it is live.";
    case "with_content_team":
      return `With ${rollout.content_team?.name ?? "the content team"} (${since}). They build and load the course on learning.ccbp, prepare the Prod Sequence sheet, and submit it to CSI for slot review.`;
    case "csi_sequence_review":
      return `Prod Sequence submitted for CSI review (${since}). Check slot fit against the semester calendar, then hand over to Program Ops or send back to the content team for adjustments.`;
    case "with_program_ops":
      return `With Program Ops (${since}). Load the Prod Sequence into TeachOS via the Campus Admin Portal, align instructors, and mark it Live (or return to CSI if slots need adjustment).`;
    case "live":
      return "Live. The course document is frozen for this semester.";
    default:
      return STATUS_LABELS[rollout.status] ?? rollout.status_display;
  }
}
