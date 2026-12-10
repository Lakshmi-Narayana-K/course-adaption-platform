import { Columns2, Eye, Info } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useState, type ReactNode } from "react";
import { Link, useParams } from "react-router-dom";

import { api } from "../api/client";
import type { AvailableAction, ChangeRequest, RolloutDetail, Sla } from "../api/types";
import { useAuth, useCan } from "../auth/AuthContext";
import { ActivityPanel } from "../components/ActivityPanel";
import { DocumentViewer } from "../components/DocumentViewer";
import { StatusStepper } from "../components/StatusStepper";
import { TransitionActions, type TransitionPayload } from "../components/TransitionActions";
import { VersionBadge, versionName } from "../components/VersionTimeline";
import { Button, Card, ErrorBanner, Field, PageHeader, Select, SlaPill, Spinner, StatusPill } from "../components/ui";
import { formatDateTime, formatDuration, labelFor } from "../lib/format";
import { EASE_OUT } from "../lib/motion";
import { cx } from "../lib/tremor/cx";
import { useApi } from "../lib/useApi";

const SLA_BAR: Record<Sla["status"], string> = {
  on_track: "bg-emerald-500",
  at_risk: "bg-amber-500",
  breached: "bg-red-500",
  paused: "bg-gray-400",
  met: "bg-blue-500",
};

export function ChangeRequestDetailPage() {
  const { requestId = "" } = useParams();
  const { meta } = useAuth();
  const can = useCan();
  const request = useApi(() => api.get<ChangeRequest>(`/change-requests/${requestId}/`), [requestId]);
  const rolloutId = request.data?.rollout;
  const rollout = useApi(() => (rolloutId ? api.get<RolloutDetail>(`/rollouts/${rolloutId}/`) : Promise.resolve(null)), [rolloutId]);
  const [versionId, setVersionId] = useState("");
  const [activityKey, setActivityKey] = useState(0);
  const [viewing, setViewing] = useState<{ id: string; compareId: string } | null>(null);

  if (request.loading && !request.data) return <Spinner />;
  if (request.error || !request.data) return <ErrorBanner message={request.error ?? "Change request not found."} />;
  const data = request.data;

  const rolloutVersions = rollout.data?.versions.filter((version) => !version.is_base) ?? [];
  const defaultVersionId = rolloutVersions[0]?.id ?? "";
  const selectedVersionId = versionId || defaultVersionId;
  const allVersions = rollout.data?.versions ?? [];
  const attachedIndex = allVersions.findIndex((version) => version.id === data.resolved_in_version?.id);
  const attached = attachedIndex >= 0 ? allVersions[attachedIndex] : undefined;
  const previousVersion = attachedIndex >= 0 ? allVersions[attachedIndex + 1] : undefined;

  const transition = async (payload: TransitionPayload) => {
    const body = payload.action === "send_for_review" ? { ...payload, resolved_in_version_id: selectedVersionId } : payload;
    await api.post(`/change-requests/${requestId}/transition/`, body);
    await Promise.all([request.reload(), rollout.reload()]);
    setActivityKey((key) => key + 1);
  };

  const versionPicker = (action: AvailableAction) =>
    action.action === "send_for_review" ? (
      rolloutVersions.length ? (
        <Field label="Version that addresses this request" hint="The university reviews this version and accepts or asks for more changes.">
          <Select value={selectedVersionId} onChange={(event) => setVersionId(event.target.value)} options={rolloutVersions.map((version) => ({ value: version.id, label: `${versionName(version)} · ${version.notes || "no notes"}` }))} />
        </Field>
      ) : (
        <p className="rounded-md bg-amber-50 px-3 py-2 text-sm text-amber-800">
          Upload a version on the{" "}
          <Link to={`/rollouts/${data.rollout}`} className="font-medium underline">
            rollout
          </Link>{" "}
          first, then send it for review.
        </p>
      )
    ) : null;

  const rejected = data.status === "rejected";
  const rejecting = rejected || data.status === "rejection_pending";
  const headStep = can("view_internal") ? [rejecting ? "rejection_pending" : "pending_approval"] : [];
  const steps = rejecting ? ["open", ...headStep, "rejected"] : ["open", ...headStep, "sent_for_review", "resolved"];

  return (
    <div className="space-y-6">
      <PageHeader
        title={
          <span className="flex flex-wrap items-center gap-3">
            {data.reference_code} · {data.request_type_display}
            <StatusPill status={data.status} label={data.status_display} />
            <SlaPill status={data.sla.status} />
          </span>
        }
        subtitle={
          <Link to={`/rollouts/${data.rollout}`} className="text-blue-600 hover:underline">
            {data.university_code} · {data.course_code} {data.course_title} · {data.term_code}
          </Link>
        }
        actions={<TransitionActions actions={data.available_actions} onSubmit={transition} extraFields={versionPicker} canConfirm={(action) => action.action !== "send_for_review" || Boolean(selectedVersionId)} />}
      />

      <Card>
        <StatusStepper
          steps={steps.map((value) => ({ value, label: labelFor(meta, "ChangeRequestStatus", value) }))}
          current={data.status}
          complete={data.status === "resolved"}
          failed={rejected}
        />
        <AnimatePresence mode="wait">
          <motion.div
            key={data.status}
            initial={{ opacity: 0, y: 4 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -4 }}
            transition={{ duration: 0.2, ease: EASE_OUT }}
            className="mt-5 flex items-start gap-2 rounded-md bg-gray-50 px-3 py-2 text-sm text-gray-700"
          >
            <Info className="mt-0.5 size-4 shrink-0 text-blue-500" />
            <span>
              {nextStepText(data)}
              {data.resolution_reason && <span className="mt-1 block text-gray-600">Reason: {data.resolution_reason}</span>}
            </span>
          </motion.div>
        </AnimatePresence>
      </Card>

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-6 lg:col-span-2">
          <Card title="Request">
            {data.target_module_or_topic && <div className="mb-2 text-xs font-medium uppercase tracking-wide text-gray-500">{data.target_module_or_topic}</div>}
            <p className="whitespace-pre-wrap text-sm text-gray-800">{data.description}</p>
          </Card>
          <Card title="Version under review">
            <AnimatePresence mode="wait">
              {data.resolved_in_version ? (
                <motion.div key={data.resolved_in_version.id} initial={{ opacity: 0, x: -8 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: 8 }} transition={{ duration: 0.25, ease: EASE_OUT }} className="space-y-2 text-sm">
                  <div className="flex items-center gap-2">
                    <VersionBadge version={data.resolved_in_version} />
                    {attached?.notes && <span className="text-gray-600">{attached.notes}</span>}
                  </div>
                  {attached && (
                    <div className="flex flex-wrap gap-2">
                      <Button onClick={() => setViewing({ id: attached.id, compareId: "" })}>
                        <Eye className="size-4" /> View document
                      </Button>
                      {previousVersion && (
                        <Button variant="secondary" onClick={() => setViewing({ id: attached.id, compareId: previousVersion.id })}>
                          <Columns2 className="size-4" /> Compare with {versionName(previousVersion)}
                        </Button>
                      )}
                    </div>
                  )}
                </motion.div>
              ) : (
                <motion.p key="none" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} className="text-sm text-gray-500">
                  No version attached yet. CSI attaches one when sending the request for review.
                </motion.p>
              )}
            </AnimatePresence>
          </Card>
        </div>
        <div className="space-y-6">
          <SlaCard sla={data.sla} createdAt={data.created_at} />
          <Card title="Details">
            <dl className="space-y-3 text-sm">
              <Detail label="Priority">{labelFor(meta, "Priority", data.priority)}</Detail>
              <Detail label="Owner">{data.owner?.full_name ?? "—"}</Detail>
              <Detail label="Raised by">
                {data.created_by.full_name}
                {data.on_behalf_of && <span className="text-gray-500"> on behalf of {data.on_behalf_of}</span>}
              </Detail>
              <Detail label="Raised">{formatDateTime(data.created_at)}</Detail>
              <Detail label="Rollout status">{labelFor(meta, "RolloutStatus", data.rollout_status)}</Detail>
            </dl>
          </Card>
        </div>
      </div>

      <ActivityPanel key={activityKey} scope={{ change_request: requestId }} universityId={data.university} rolloutId={data.rollout} />
      <DocumentViewer versions={allVersions} openId={viewing?.id ?? null} initialCompareId={viewing?.compareId} onClose={() => setViewing(null)} />
    </div>
  );
}

function SlaCard({ sla, createdAt }: { sla: Sla; createdAt: string }) {
  const start = new Date(createdAt).getTime();
  const due = new Date(sla.due_at).getTime();
  const elapsed = sla.status === "met" ? 1 : Math.min(Math.max((Date.now() - start) / Math.max(due - start, 1), 0), 1);
  const overdue = sla.remaining_seconds < 0;
  return (
    <Card title={`SLA · ${sla.working_days} working days`}>
      <div className="h-2 overflow-hidden rounded-full bg-gray-100">
        <motion.div className={cx("h-full rounded-full", SLA_BAR[sla.status])} initial={{ width: 0 }} animate={{ width: `${Math.round(elapsed * 100)}%` }} transition={{ duration: 0.7, ease: EASE_OUT }} />
      </div>
      <div className="mt-2 flex justify-between text-xs text-gray-500">
        <span>Due {formatDateTime(sla.due_at)}</span>
        <span className={overdue ? "font-medium text-red-600" : undefined}>
          {sla.status === "met" ? "Closed in time" : sla.status === "paused" ? "Paused" : overdue ? `${formatDuration(-sla.remaining_seconds)} overdue` : `${formatDuration(sla.remaining_seconds)} left`}
        </span>
      </div>
      {sla.paused_seconds > 0 && <p className="mt-1 text-xs text-gray-400">{formatDuration(sla.paused_seconds)} spent with the university (not counted)</p>}
    </Card>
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

function nextStepText(request: ChangeRequest): string {
  switch (request.status) {
    case "pending_approval":
      return "The CSI Head is checking the attached version before it goes to the university. The SLA keeps running.";
    case "rejection_pending":
      return "The CSI Head is reviewing this rejection before the university is told. The SLA keeps running.";
    case "open":
      return "CSI is working on this. They upload a new version on the rollout and send it to the university for review.";
    case "sent_for_review":
      return "Waiting on the university to accept the attached version or ask for more changes. The SLA is paused meanwhile.";
    case "resolved":
      return "The university accepted the change.";
    case "rejected":
      return "CSI rejected this request with the CSI Head's approval.";
  }
}
