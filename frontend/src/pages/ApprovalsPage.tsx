import { motion } from "motion/react";
import { useState } from "react";
import { Link } from "react-router-dom";

import { api } from "../api/client";
import type { AvailableAction, Course, CourseVersion, Meta, Rollout } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { useToast } from "../components/Toast";
import { transitionSuccessMessage } from "../lib/transitionMessages";
import { DocumentViewer } from "../components/DocumentViewer";
import { PendingBaseVersion, PendingCourseEdit } from "../components/HeadReview";
import { TransitionActions, type TransitionPayload } from "../components/TransitionActions";
import { Card, EmptyState, ErrorBanner, PageHeader, Spinner, StatusPill, Table, Td } from "../components/ui";
import { formatDateTime } from "../lib/format";
import { staggerIn } from "../lib/motion";
import { useApi } from "../lib/useApi";

const BULK_ACTIONS: AvailableAction[] = [
  { action: "approve_and_send", label: "Approve & send all", to_state: "awaiting_university_review", requires_reason: false },
  { action: "request_changes", label: "Request changes on all", to_state: "csi_head_changes_requested", requires_reason: true },
];

/**
 * The CSI Head's queue: only what coordinators asked the Head to approve (base versions,
 * course edits, and rollouts grouped by course so a whole course can be approved at once).
 */
export function ApprovalsPage() {
  const { meta } = useAuth();
  const toast = useToast();
  const courseChanges = useApi(() => api.get<Course[]>("/courses/", { pending_review: 1 }), []);
  const [viewing, setViewing] = useState<CourseVersion | null>(null);
  const [viewingVersions, setViewingVersions] = useState<CourseVersion[]>([]);
  const waiting = useApi(() => api.get<Rollout[]>("/rollouts/", { status: "awaiting_csi_head" }), []);

  const openVersionViewer = async (version: CourseVersion) => {
    setViewing(version);
    setViewingVersions([version]);
    try {
      const allVersions = await api.get<CourseVersion[]>(`/courses/${version.course}/versions/`);
      setViewingVersions(allVersions.length ? allVersions : [version]);
    } catch {
      setViewingVersions([version]);
    }
  };

  const reloadAll = () => {
    void courseChanges.reload();
    void waiting.reload();
  };

  const byCourse = new Map<string, Rollout[]>();
  for (const rollout of waiting.data ?? []) byCourse.set(rollout.course.id, [...(byCourse.get(rollout.course.id) ?? []), rollout]);
  // #16: Stable order — oldest waiting first
  const sortedGroups = [...byCourse.values()].sort((a, b) => {
    const oldestA = Math.min(...a.map((r) => new Date(r.status_changed_at).getTime()));
    const oldestB = Math.min(...b.map((r) => new Date(r.status_changed_at).getTime()));
    if (oldestA !== oldestB) return oldestA - oldestB;
    return a[0].course.code.localeCompare(b[0].course.code);
  });

  const bulk = (rollouts: Rollout[]) => async (payload: TransitionPayload) => {
    await api.post("/rollouts/bulk-transition/", { rollout_ids: rollouts.map((rollout) => rollout.id), action: payload.action, reason: payload.reason });
    await waiting.reload();
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Waiting for my approval"
        subtitle="Coordinators act on their own; these are the items they asked you to approve. Each one waits for your decision."
      />
      <ErrorBanner message={courseChanges.error ?? waiting.error} />

      {courseChanges.data && courseChanges.data.length > 0 && (
        <Card title={`Course changes by coordinators (${courseChanges.data.length})`}>
          <div className="space-y-3">
            {courseChanges.data.map((course) => (
              <div key={course.id} className="space-y-2">
                <Link to={`/courses/${course.id}`} className="text-sm font-medium text-blue-600 hover:underline">
                  {course.code} · {course.title}
                </Link>
                {course.pending_base_version?.review_status === "awaiting_csi_head" && (
                  <PendingBaseVersion course={course} version={course.pending_base_version} onView={(v) => void openVersionViewer(v)} onDone={reloadAll} />
                )}
                {course.pending_edit?.status === "awaiting_csi_head" && <PendingCourseEdit proposal={course.pending_edit} onDone={reloadAll} />}
              </div>
            ))}
          </div>
        </Card>
      )}

      {waiting.loading && !waiting.data ? (
        <Spinner />
      ) : sortedGroups.length ? (
        sortedGroups.map((rollouts) => {
          const { course } = rollouts[0];
          const countLabel = `${rollouts.length} rollout${rollouts.length === 1 ? "" : "s"}`;
          const versionsSummary = [...new Set(rollouts.map((r) => (r.current_version.is_base ? `Base ${r.current_version.label}` : `${r.university.code} ${r.current_version.label}`)))].join(", ");
          return (
            <Card
              key={course.id}
              title={
                <Link to={`/courses/${course.id}`} className="hover:underline">
                  {course.code} · {course.title} ({rollouts.length})
                </Link>
              }
              actions={
                <TransitionActions
                  actions={BULK_ACTIONS}
                  dialogContext={`${course.code} (${countLabel}) · ${versionsSummary}`}
                  onSubmit={bulk(rollouts)}
                  onSuccess={(action) => toast(transitionSuccessMessage(action))}
                />
              }
            >
              <RolloutRows meta={meta} rollouts={rollouts} />
            </Card>
          );
        })
      ) : (
        <Card title="Courses raised for approval">
          <EmptyState>Nothing waiting for your approval.</EmptyState>
        </Card>
      )}

      <DocumentViewer
        versions={viewingVersions}
        openId={viewing?.id ?? null}
        onClose={() => {
          setViewing(null);
          setViewingVersions([]);
        }}
      />
    </div>
  );
}

function RolloutRows({ meta, rollouts }: { meta: Meta | null; rollouts: Rollout[] }) {
  return (
    <Table headers={["University", "Version", "Semester", "Coordinator", "Status", "Waiting since"]}>
      {rollouts.map((rollout, index) => (
        <motion.tr key={rollout.id} {...staggerIn(index)} className="hover:bg-gray-50">
          <Td>
            <Link to={`/rollouts/${rollout.id}`} className="font-medium text-blue-600 hover:underline">
              {rollout.university.code} · {rollout.course.code}
            </Link>
            <div className="text-xs text-gray-500">{rollout.university.name}</div>
          </Td>
          <Td>{rollout.current_version.is_base ? `Base ${rollout.current_version.label}` : `${rollout.university.code} ${rollout.current_version.label}`}</Td>
          <Td>{rollout.semester_label || rollout.term?.name || "—"}</Td>
          <Td>{rollout.coordinator?.full_name ?? "—"}</Td>
          <Td>
            <StatusPill
              meta={meta}
              status={rollout.status}
              stage={rollout.content_stage}
              label={rollout.sent_to_university_at && rollout.status === "awaiting_csi_head" ? "Revision for approval" : undefined}
            />
          </Td>
          <Td className="text-xs text-gray-500">{formatDateTime(rollout.status_changed_at)}</Td>
        </motion.tr>
      ))}
    </Table>
  );
}
