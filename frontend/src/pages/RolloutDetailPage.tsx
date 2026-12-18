import { ExternalLink, Info, Pencil, Trash2, Upload } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useState, type ReactNode } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { api } from "../api/client";
import type { Meta, RequestRound, RolloutDeviation, RolloutDetail, RolloutStatus } from "../api/types";
import { useAuth, useCan } from "../auth/AuthContext";
import { useToast } from "../components/Toast";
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
  ErrorBanner,
  Field,
  Input,
  PageHeader,
  Select,
  Modal,
  Spinner,
  StatusPill,
  TextArea,
} from "../components/ui";
import { formatDate, formatDateTime, timeSince } from "../lib/format";
import { rolloutStatusLabel } from "../lib/statusLabels";
import { transitionSuccessMessage } from "../lib/transitionMessages";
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
  completed: "live",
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
  const { meta } = useAuth();
  const toast = useToast();
  const rollout = useApi(() => api.get<RolloutDetail>(`/rollouts/${rolloutId}/`), [rolloutId]);
  const [uploading, setUploading] = useState(false);
  const [togglingTentative, setTogglingTentative] = useState(false);
  const [activityKey, setActivityKey] = useState(0);
  const [viewingId, setViewingId] = useState<string | null>(null);
  const [compareId, setCompareId] = useState("");
  const [activityOpen, setActivityOpen] = useSidePanel();
  const [declineOpen, setDeclineOpen] = useState(false);
  const [declineReason, setDeclineReason] = useState("");
  const [declineBusy, setDeclineBusy] = useState(false);
  const [declineError, setDeclineError] = useState<string | null>(null);
  const [switchingBase, setSwitchingBase] = useState(false);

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
            ? rolloutStatusLabel(meta, data.status, data.content_stage)
            : rolloutStatusLabel(meta, data.status),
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
    setDeclineBusy(true);
    setDeclineError(null);
    try {
      await api.post(`/rollouts/${rolloutId}/decline-adaptation/`, { reason: declineReason.trim() });
      toast(transitionSuccessMessage("decline_adaptation_request"));
      setDeclineOpen(false);
      navigate("/rollouts");
    } catch (err) {
      setDeclineError(errorMessage(err));
    } finally {
      setDeclineBusy(false);
    }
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

  const switchToLatestBase = async () => {
    setSwitchingBase(true);
    try {
      await api.post(`/rollouts/${rolloutId}/switch-base/`);
      toast(`Switched to Base v${data.newer_base_version_number}.`);
      await refresh();
    } catch (err) {
      toast(errorMessage(err));
    } finally {
      setSwitchingBase(false);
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
              <StatusPill meta={meta} status={data.status} stage={data.content_stage} />
              {data.is_tentative && <Badge tone="amber">Tentative</Badge>}
            </span>
          }
          subtitle={`${data.semester_label || data.term?.name || "—"} · Coordinator: ${data.coordinator?.full_name ?? "—"}`}
          actions={
            <>
              <TransitionActions
                actions={data.available_actions}
                onSubmit={transition}
                onSuccess={(action, label) => toast(transitionSuccessMessage(action, label))}
                warnings={{ ...openEditWarnings(data.requests), ...deviationLiveWarnings(data.deviations ?? []) }}
                disabledActions={deviationLiveWarnings(data.deviations ?? [])}
                dialogContext={`${data.course.code} · ${data.current_version.is_base ? "Base " : ""}${data.current_version.label}`}
                initialLearningPortalUrl={data.learning_portal_url ?? ""}
                initialProdSequenceUrl={data.prod_sequence_url ?? ""}
                initialEstimatedSlots={data.estimated_slots_required}
                initialAvailableSlotsNote={data.available_slots_note ?? ""}
                rolloutStatus={data.status}
                slotStatus={data.slot_summary?.status ?? data.slot_feasibility?.status ?? ""}
              />
              {internal && data.status === "adaptation_requested" && can("manage_courses") && (
                <Button variant="secondary" onClick={() => setDeclineOpen(true)}>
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
        {data.adaptation_decline_reason && (
          <Card>
            <p className="text-sm text-gray-700">
              <span className="font-medium text-gray-900">Decline reason: </span>
              {data.adaptation_decline_reason}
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
          documentVersions={data.versions.filter((version) => !version.is_base)}
          onChanged={refresh}
        />

        <Card>
          <StatusStepper
            steps={steps}
            current={STEP_OF[data.status]}
            complete={data.status === "live" || data.status === "completed"}
            failed={RETURNED.includes(data.status) || data.status === "adaptation_declined"}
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
              <span className="flex-1">{nextStepText(data, internal, can("review_rollout"))}</span>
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
                <motion.div
                  initial={{ opacity: 0, y: -4 }}
                  animate={{ opacity: 1, y: 0 }}
                  className="mb-4 flex flex-wrap items-center justify-between gap-2 rounded-md bg-amber-50 px-3 py-2 text-sm text-amber-800"
                >
                  <span>
                    <span className="font-semibold">Base v{data.newer_base_version_number}</span> is available. This rollout stays on{" "}
                    <span className="font-semibold">{data.current_version.is_base ? "Base " : ""}{data.current_version.label}</span> unless you switch.{" "}
                    <Link to={`/courses/${data.course.id}`} className="font-medium underline">
                      View base versions
                    </Link>
                  </span>
                  {can("manage_courses") && CSI_EDITABLE.includes(data.status) && (
                    <Button variant="secondary" busy={switchingBase} onClick={() => void switchToLatestBase()}>
                      Switch to Base v{data.newer_base_version_number}
                    </Button>
                  )}
                </motion.div>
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
              <VersionTimeline
                versions={data.versions}
                onView={(version) => {
                  setViewingId(version.id);
                  setCompareId("");
                }}
                onCompare={(primary, older) => {
                  setViewingId(primary.id);
                  setCompareId(older.id);
                }}
              />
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
                <Detail label="Semester">{data.semester_label || data.term?.name || "—"}</Detail>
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
                        {data.bos_meeting_date && <div>BoS meeting: {formatDate(data.bos_meeting_date)}</div>}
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

        <DocumentViewer
          versions={data.versions}
          openId={viewingId}
          initialCompareId={compareId}
          onClose={() => {
            setViewingId(null);
            setCompareId("");
          }}
        />
        <VersionUploadModal
          open={uploading}
          title={`Upload v${rolloutVersionCount + 1} for ${data.university.code}`}
          hint="Then send it to the university, or ask the CSI Head to approve it first."
          endpoint={`/rollouts/${rolloutId}/versions/`}
          onClose={() => setUploading(false)}
          onSaved={() => void refresh()}
        />
        <Modal open={declineOpen} title="Decline adaptation request" onClose={() => setDeclineOpen(false)}>
          <div className="space-y-3">
            <ErrorBanner message={declineError} />
            <p className="text-sm text-gray-600">
              The university will see this reason. This cannot be undone from the portal.
            </p>
            <Field label="Reason (required)">
              <TextArea value={declineReason} onChange={(e) => setDeclineReason(e.target.value)} rows={3} />
            </Field>
            <div className="flex justify-end gap-2">
              <Button variant="secondary" onClick={() => setDeclineOpen(false)}>
                Cancel
              </Button>
              <Button busy={declineBusy} disabled={!declineReason.trim()} onClick={() => void declineAdaptation()}>
                Decline request
              </Button>
            </div>
          </div>
        </Modal>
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

function deviationLiveWarnings(deviations: RolloutDeviation[]): Record<string, string> {
  const missing = deviations.filter((item) => !item.bos_reason?.trim()).length;
  if (!missing) return {};
  const text =
    missing === 1
      ? "One deviation still needs a BoS reason in the register before this can go Live."
      : `${missing} deviations still need BoS reasons in the register before this can go Live.`;
  return { mark_loaded_in_teachos: text };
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
  const [editing, setEditing] = useState<RolloutDeviation | null>(null);
  const [editCategory, setEditCategory] = useState("content");
  const [editSummary, setEditSummary] = useState("");
  const [editDiffers, setEditDiffers] = useState("");
  const [editBosReason, setEditBosReason] = useState("");
  const [editBusy, setEditBusy] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState<RolloutDeviation | null>(null);
  const [deleteBusy, setDeleteBusy] = useState(false);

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

  const openEdit = (item: RolloutDeviation) => {
    setEditing(item);
    setEditCategory(item.category);
    setEditSummary(item.summary);
    setEditDiffers(item.differs_from_base);
    setEditBosReason(item.bos_reason ?? "");
    setError(null);
  };

  const saveEdit = async () => {
    if (!editing) return;
    setEditBusy(true);
    setError(null);
    try {
      await api.patch(`/rollouts/${rolloutId}/deviations/${editing.id}/`, {
        category: editCategory,
        summary: editSummary,
        differs_from_base: editDiffers,
        bos_reason: editBosReason,
      });
      setEditing(null);
      await onChanged();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setEditBusy(false);
    }
  };

  const confirmDelete = async () => {
    if (!deleteTarget) return;
    setDeleteBusy(true);
    setError(null);
    try {
      await api.delete(`/rollouts/${rolloutId}/deviations/${deleteTarget.id}/`);
      setDeleteTarget(null);
      await onChanged();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setDeleteBusy(false);
    }
  };

  return (
    <Card title="Deviation register">
      <p className="mb-3 text-xs text-gray-500">Structured record of what differs from the NIAT base and why BoS approved it.</p>
      {deviations.length > 0 ? (
        <ul className="mb-3 space-y-2 text-sm">
          {deviations.map((item) => (
            <li key={item.id} className="rounded-md border border-gray-100 px-3 py-2">
              <motion.div layout className="flex items-start justify-between gap-2">
                <motion.div layout className="min-w-0 font-medium text-gray-900">
                  {item.summary}{" "}
                  <span className="text-xs font-normal text-gray-500">({item.category_display})</span>
                </motion.div>
                {canRecord && (
                  <div className="flex shrink-0 gap-1">
                    <Button variant="ghost" aria-label="Edit deviation" onClick={() => openEdit(item)}>
                      <Pencil className="size-3.5" />
                    </Button>
                    <Button variant="ghost" aria-label="Delete deviation" onClick={() => setDeleteTarget(item)}>
                      <Trash2 className="size-3.5 text-rose-600" />
                    </Button>
                  </div>
                )}
              </motion.div>
              <div className="mt-1 text-gray-700">{item.differs_from_base}</div>
              {item.bos_reason ? (
                <div className="mt-1 text-xs text-gray-500">BoS: {item.bos_reason}</div>
              ) : (
                <div className="mt-1 text-xs font-medium text-amber-700">BoS reason required before Live</div>
              )}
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
            <Field
              label="BoS reason"
              hint="No deviations: no gate. Each recorded deviation needs a BoS reason before Program Ops can mark this rollout Live."
            >
              <TextArea value={bosReason} onChange={(e) => setBosReason(e.target.value)} rows={2} />
            </Field>
            <Button disabled={busy || !summary.trim() || !differs.trim()} onClick={() => void save()}>
              Record deviation
            </Button>
          </div>
        </>
      )}
      <Modal open={Boolean(editing)} title="Edit deviation" onClose={() => setEditing(null)}>
        <div className="space-y-2">
          <Field label="Category">
            <Select aria-label="Deviation category" value={editCategory} onChange={(e) => setEditCategory(e.target.value)} options={categories} />
          </Field>
          <Field label="Summary">
            <Input value={editSummary} onChange={(e) => setEditSummary(e.target.value)} />
          </Field>
          <Field label="Differs from NIAT base">
            <TextArea value={editDiffers} onChange={(e) => setEditDiffers(e.target.value)} rows={2} />
          </Field>
          <Field label="BoS reason">
            <TextArea value={editBosReason} onChange={(e) => setEditBosReason(e.target.value)} rows={2} />
          </Field>
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="secondary" onClick={() => setEditing(null)}>
              Cancel
            </Button>
            <Button busy={editBusy} disabled={!editSummary.trim() || !editDiffers.trim()} onClick={() => void saveEdit()}>
              Save
            </Button>
          </div>
        </div>
      </Modal>
      <Modal open={Boolean(deleteTarget)} title="Delete deviation?" onClose={() => setDeleteTarget(null)}>
        <p className="text-sm text-gray-700">
          Remove “{deleteTarget?.summary}” from the register? This cannot be undone.
        </p>
        <div className="mt-4 flex justify-end gap-2">
          <Button variant="secondary" onClick={() => setDeleteTarget(null)}>
            Cancel
          </Button>
          <Button busy={deleteBusy} onClick={() => void confirmDelete()}>
            Delete
          </Button>
        </div>
      </Modal>
    </Card>
  );
}

function nextStepText(rollout: RolloutDetail, internal: boolean, canReview: boolean): string {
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
        : canReview
          ? "Review the course document below. Approve it, or request edits with what should change."
          : "Review and comment; your university admin approves.";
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
    case "completed":
      return "Completed. This semester has closed and the rollout is read-only.";
    default:
      return rollout.status_display;
  }
}
