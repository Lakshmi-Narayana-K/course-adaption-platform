import { Info, Plus, Upload } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useState, type ReactNode } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { api } from "../api/client";
import type { ChangeRequest, RolloutDetail } from "../api/types";
import { useAuth, useCan } from "../auth/AuthContext";
import { ActivityPanel } from "../components/ActivityPanel";
import { ChangeRequestFormModal } from "../components/ChangeRequestFormModal";
import { DocumentViewer } from "../components/DocumentViewer";
import { StatusStepper } from "../components/StatusStepper";
import { TransitionActions, type TransitionPayload } from "../components/TransitionActions";
import { VersionTimeline } from "../components/VersionTimeline";
import { VersionUploadModal } from "../components/VersionUploadModal";
import { Button, Card, EmptyState, ErrorBanner, PageHeader, SlaPill, Spinner, StatusPill, Table, Td } from "../components/ui";
import { formatDate, formatDateTime, labelFor } from "../lib/format";
import { EASE_OUT, staggerIn } from "../lib/motion";
import { useApi } from "../lib/useApi";

const ROLLOUT_STEPS = ["shared", "in_review", "approved", "live"];
const CSI_ROLLOUT_STEPS = ["pending_approval", ...ROLLOUT_STEPS];

export function RolloutDetailPage() {
  const { rolloutId = "" } = useParams();
  const { meta } = useAuth();
  const can = useCan();
  const navigate = useNavigate();
  const rollout = useApi(() => api.get<RolloutDetail>(`/rollouts/${rolloutId}/`), [rolloutId]);
  const requests = useApi(() => api.get<ChangeRequest[]>("/change-requests/", { rollout: rolloutId }), [rolloutId]);
  const [uploading, setUploading] = useState(false);
  const [raising, setRaising] = useState(false);
  const [activityKey, setActivityKey] = useState(0);
  const [viewingId, setViewingId] = useState<string | null>(null);

  if (rollout.loading && !rollout.data) return <Spinner />;
  if (rollout.error || !rollout.data) return <ErrorBanner message={rollout.error ?? "Rollout not found."} />;
  const data = rollout.data;
  const live = data.status === "live";
  const sentBack = data.status === "sent_back";
  const released = !sentBack && data.status !== "pending_approval";
  const steps = can("view_internal") ? CSI_ROLLOUT_STEPS : ROLLOUT_STEPS;

  const refresh = async () => {
    await Promise.all([rollout.reload(), requests.reload()]);
    setActivityKey((key) => key + 1);
  };

  const transition = async (payload: TransitionPayload) => {
    await api.post(`/rollouts/${rolloutId}/transition/`, payload);
    await refresh();
  };

  const rolloutVersionCount = data.versions.filter((version) => !version.is_base).length;
  const actions = data.available_actions.filter((action) => action.action !== "approve" || data.open_request_count === 0);

  return (
    <div className="space-y-6">
      <PageHeader
        title={
          <span className="flex items-center gap-3">
            {data.university.code} · {data.course.code} {data.course.title}
            <StatusPill status={data.status} label={data.status_display} />
          </span>
        }
        subtitle={`${data.term.name} · Coordinator: ${data.coordinator?.full_name ?? "—"}`}
        actions={
          <>
            {can("raise_request") && released && !live && (
              <Button variant="secondary" onClick={() => setRaising(true)}>
                <Plus className="h-4 w-4" /> Raise request
              </Button>
            )}
            <TransitionActions actions={actions} onSubmit={transition} />
          </>
        }
      />

      <Card>
        <StatusStepper
          steps={steps.map((value) => ({ value, label: labelFor(meta, "RolloutStatus", value) }))}
          current={sentBack ? "pending_approval" : data.status}
          complete={live}
          failed={sentBack}
        />
        <AnimatePresence mode="wait">
          <motion.div
            key={`${data.status}-${data.open_request_count}`}
            initial={{ opacity: 0, y: 4 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -4 }}
            transition={{ duration: 0.2, ease: EASE_OUT }}
            className="mt-5 flex items-start gap-2 rounded-md bg-gray-50 px-3 py-2 text-sm text-gray-700"
          >
            <Info className="mt-0.5 size-4 shrink-0 text-blue-500" />
            <span>{nextStepText(data)}</span>
          </motion.div>
        </AnimatePresence>
      </Card>

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-6 lg:col-span-2">
          <Card
            title="Course document versions"
            actions={
              can("manage_courses") &&
              !live && (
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
            <VersionTimeline versions={data.versions} onView={(version) => setViewingId(version.id)} />
          </Card>

          <Card title={`Change requests (${requests.data?.length ?? 0})`} collapsible>
            {requests.data?.length ? (
              <Table headers={["Ref", "Type", "Status", "SLA", "Version", "Raised"]}>
                {requests.data.map((request, index) => (
                  <motion.tr key={request.id} {...staggerIn(index)} className="cursor-pointer hover:bg-gray-50" onClick={() => navigate(`/requests/${request.id}`)}>
                    <Td>
                      <Link to={`/requests/${request.id}`} className="font-medium text-blue-600 hover:underline" onClick={(event) => event.stopPropagation()}>
                        {request.reference_code}
                      </Link>
                    </Td>
                    <Td>
                      {request.request_type_display}
                      {request.target_module_or_topic && <div className="text-xs text-gray-500">{request.target_module_or_topic}</div>}
                    </Td>
                    <Td>
                      <StatusPill status={request.status} label={request.status_display} />
                    </Td>
                    <Td>
                      <SlaPill status={request.sla.status} />
                    </Td>
                    <Td>{request.resolved_in_version?.label ?? "—"}</Td>
                    <Td className="text-xs text-gray-500">{formatDate(request.created_at)}</Td>
                  </motion.tr>
                ))}
              </Table>
            ) : (
              <EmptyState>No change requests for this rollout.</EmptyState>
            )}
          </Card>
        </div>

        <Card title="Details">
          <dl className="space-y-3 text-sm">
            <Detail label="University">{data.university.name}</Detail>
            <Detail label="Course">
              <Link to={`/courses/${data.course.id}`} className="text-blue-600 hover:underline">
                {data.course.code} · {data.course.title}
              </Link>
            </Detail>
            <Detail label="Term">{data.term.name}</Detail>
            <Detail label="Shared">
              {formatDateTime(data.shared_at)} by {data.shared_by.full_name}
            </Detail>
            {data.approved_at && (
              <Detail label="Approved">
                {formatDateTime(data.approved_at)}
                {data.approved_by && ` by ${data.approved_by.full_name}`}
                {data.approval_on_behalf_of && ` on behalf of ${data.approval_on_behalf_of}`}
                {data.approval_note && <div className="mt-1 text-xs text-gray-500">“{data.approval_note}”</div>}
              </Detail>
            )}
            {data.live_at && <Detail label="Live since">{formatDateTime(data.live_at)}</Detail>}
          </dl>
        </Card>
      </div>

      <ActivityPanel key={activityKey} scope={{ rollout: rolloutId, rollout_only: "true" }} universityId={data.university.id} rolloutId={rolloutId} />

      <DocumentViewer versions={data.versions} openId={viewingId} onClose={() => setViewingId(null)} />
      <VersionUploadModal
        open={uploading}
        title={`Upload v${rolloutVersionCount + 1} for ${data.university.code}`}
        hint={
          data.status === "approved"
            ? "This rollout is approved. Uploading a new version moves it back to In Review so the university can approve again."
            : "The university will see this as the current version of the course document."
        }
        endpoint={`/rollouts/${rolloutId}/versions/`}
        onClose={() => setUploading(false)}
        onSaved={() => void refresh()}
      />
      {raising && (
        <ChangeRequestFormModal open rollouts={[data]} defaultRolloutId={data.id} onClose={() => setRaising(false)} onCreated={(request) => navigate(`/requests/${request.id}`)} />
      )}
    </div>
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

function nextStepText(rollout: RolloutDetail): string {
  const open = rollout.open_request_count;
  switch (rollout.status) {
    case "pending_approval":
      return "Waiting for the CSI Head to approve sharing. The university can't see this course yet.";
    case "sent_back":
      return "The CSI Head sent this back (reason in Activity below). Fix it, then resubmit for approval.";
    case "shared":
      return "Shared with the university. They can approve it as-is or raise change requests.";
    case "in_review":
      return open
        ? `${open} open change request${open > 1 ? "s" : ""}. Resolve or reject ${open > 1 ? "them" : "it"} before the university can approve.`
        : "No open requests. The university can approve the current version.";
    case "approved":
      return "Approved by the university. The CSI Head marks it Live. A new request or version sends it back to In Review.";
    case "live":
      return "Live. The course document and requests are frozen for this term.";
  }
}
