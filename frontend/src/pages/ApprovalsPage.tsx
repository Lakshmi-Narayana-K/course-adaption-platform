import { motion } from "motion/react";
import { useState } from "react";
import { Link } from "react-router-dom";

import { api } from "../api/client";
import type { AvailableAction, Course, CourseVersion, Rollout } from "../api/types";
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
 * The CSI Head's queue: coordinators' base versions and course edits, courses raised for
 * universities (grouped so a whole course can be approved at once), and rollouts ready to hand over to the content team.
 */
export function ApprovalsPage() {
  const courseChanges = useApi(() => api.get<Course[]>("/courses/", { pending_review: 1 }), []);
  const [viewing, setViewing] = useState<CourseVersion | null>(null);
  const waiting = useApi(() => api.get<Rollout[]>("/rollouts/", { status: "awaiting_csi_head" }), []);
  const ready = useApi(() => api.get<Rollout[]>("/rollouts/", { status: "approved_by_university" }), []);

  const byCourse = new Map<string, Rollout[]>();
  for (const rollout of waiting.data ?? []) byCourse.set(rollout.course.id, [...(byCourse.get(rollout.course.id) ?? []), rollout]);

  const bulk = (rollouts: Rollout[]) => async (payload: TransitionPayload) => {
    await api.post("/rollouts/bulk-transition/", { rollout_ids: rollouts.map((rollout) => rollout.id), action: payload.action, reason: payload.reason });
    await waiting.reload();
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Waiting for my approval"
        subtitle="Nothing reaches a university, and no coordinator's base version or course edit takes effect, until you approve it."
      />
      <ErrorBanner message={courseChanges.error ?? waiting.error ?? ready.error} />

      {courseChanges.data && courseChanges.data.length > 0 && (
        <Card title={`Course changes by coordinators (${courseChanges.data.length})`}>
          <div className="space-y-3">
            {courseChanges.data.map((course) => (
              <div key={course.id} className="space-y-2">
                <Link to={`/courses/${course.id}`} className="text-sm font-medium text-blue-600 hover:underline">
                  {course.code} · {course.title}
                </Link>
                {course.pending_base_version?.review_status === "awaiting_csi_head" && (
                  <PendingBaseVersion course={course} version={course.pending_base_version} onView={setViewing} onDone={() => void courseChanges.reload()} />
                )}
                {course.pending_edit?.status === "awaiting_csi_head" && <PendingCourseEdit proposal={course.pending_edit} onDone={() => void courseChanges.reload()} />}
              </div>
            ))}
          </div>
        </Card>
      )}

      {waiting.loading && !waiting.data ? (
        <Spinner />
      ) : byCourse.size ? (
        [...byCourse.values()].map((rollouts) => {
          const { course } = rollouts[0];
          return (
            <Card
              key={course.id}
              title={
                <Link to={`/courses/${course.id}`} className="hover:underline">
                  {course.code} · {course.title} ({rollouts.length})
                </Link>
              }
              actions={<TransitionActions actions={BULK_ACTIONS} onSubmit={bulk(rollouts)} />}
            >
              <RolloutRows rollouts={rollouts} />
            </Card>
          );
        })
      ) : (
        <Card title="Courses raised for approval">
          <EmptyState>Nothing waiting for your approval.</EmptyState>
        </Card>
      )}

      <Card title={`Approved by the university, ready to hand over to the content team (${ready.data?.length ?? 0})`}>
        {ready.loading && !ready.data ? <Spinner /> : ready.data?.length ? <RolloutRows rollouts={ready.data} /> : <EmptyState>No approved rollouts waiting to be handed over.</EmptyState>}
      </Card>
      <DocumentViewer versions={viewing ? [viewing] : []} openId={viewing?.id ?? null} onClose={() => setViewing(null)} />
    </div>
  );
}

function RolloutRows({ rollouts }: { rollouts: Rollout[] }) {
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
          <Td>{rollout.term.name}</Td>
          <Td>{rollout.coordinator?.full_name ?? "—"}</Td>
          <Td>
            <StatusPill status={rollout.status} label={rollout.sent_to_university_at && rollout.status === "awaiting_csi_head" ? "Revision for approval" : undefined} />
          </Td>
          <Td className="text-xs text-gray-500">{formatDateTime(rollout.status_changed_at)}</Td>
        </motion.tr>
      ))}
    </Table>
  );
}
