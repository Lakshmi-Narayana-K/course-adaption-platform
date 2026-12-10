import { motion } from "motion/react";
import { Link } from "react-router-dom";

import { api } from "../api/client";
import type { AvailableAction, Rollout } from "../api/types";
import { TransitionActions, type TransitionPayload } from "../components/TransitionActions";
import { Card, EmptyState, ErrorBanner, PageHeader, Spinner, StatusPill, Table, Td } from "../components/ui";
import { formatDateTime } from "../lib/format";
import { staggerIn } from "../lib/motion";
import { useApi } from "../lib/useApi";

const BULK_ACTIONS: AvailableAction[] = [
  { action: "approve_and_send", label: "Approve & send all", to_state: "awaiting_university_review", requires_reason: false, needs_on_behalf_of: false },
  { action: "request_changes", label: "Request changes on all", to_state: "csi_head_changes_requested", requires_reason: true, needs_on_behalf_of: false },
];

/** The CSI Head's queue: courses raised by coordinators (grouped so a whole course can be approved at once), plus rollouts ready to go live. */
export function ApprovalsPage() {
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
        subtitle="Nothing reaches a university until you approve it. Approve a whole course at once, or open a university to approve or request changes for it alone."
      />
      <ErrorBanner message={waiting.error ?? ready.error} />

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

      <Card title={`Approved by the university, ready to go live (${ready.data?.length ?? 0})`}>
        {ready.loading && !ready.data ? <Spinner /> : ready.data?.length ? <RolloutRows rollouts={ready.data} /> : <EmptyState>No rollouts waiting to go live.</EmptyState>}
      </Card>
    </div>
  );
}

function RolloutRows({ rollouts }: { rollouts: Rollout[] }) {
  return (
    <Table headers={["University", "Version", "Term", "Coordinator", "Status", "Waiting since"]}>
      {rollouts.map((rollout, index) => (
        <motion.tr key={rollout.id} {...staggerIn(index)} className="hover:bg-gray-50">
          <Td>
            <Link to={`/rollouts/${rollout.id}`} className="font-medium text-blue-600 hover:underline">
              {rollout.university.code} · {rollout.course.code}
            </Link>
            <div className="text-xs text-gray-500">{rollout.university.name}</div>
          </Td>
          <Td>{rollout.current_version.is_base ? `Base ${rollout.current_version.label}` : `${rollout.university.code} ${rollout.current_version.label}`}</Td>
          <Td>{rollout.term.code}</Td>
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
