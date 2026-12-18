import { motion } from "motion/react";
import { Link } from "react-router-dom";

import { api } from "../api/client";
import type { Rollout } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { VersionBadge } from "../components/VersionTimeline";
import { Card, EmptyState, ErrorBanner, PageHeader, Spinner, StatusPill, Table, Td } from "../components/ui";
import { formatDateTime, timeSince } from "../lib/format";
import { staggerIn } from "../lib/motion";
import { useApi } from "../lib/useApi";

/** The content team's queue (only their team's rollouts): work handed to them, what is in sequence review or Program Ops, and what went live. */
export function ContentQueuePage() {
  const { meta } = useAuth();
  const queue = useApi(() => api.get<Rollout[]>("/rollouts/", { status: "with_content_team" }), []);
  const downstream = useApi(() => api.get<Rollout[]>("/rollouts/", { status: "csi_sequence_review,with_program_ops" }), []);
  const live = useApi(() => api.get<Rollout[]>("/rollouts/", { status: "live" }), []);
  const waiting = [...(queue.data ?? [])].sort((a, b) => (a.handed_to_content_at ?? "").localeCompare(b.handed_to_content_at ?? ""));
  const recent = [...(live.data ?? [])].sort((a, b) => (b.live_at ?? "").localeCompare(a.live_at ?? "")).slice(0, 10);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Content queue"
        subtitle="Courses the university approved and CSI handed to your team. Build the content on learning.ccbp, prepare the Prod Sequence sheet with slot estimates, and submit it to CSI."
      />
      <ErrorBanner message={queue.error ?? downstream.error ?? live.error} />
      <Card title={`With your team (${waiting.length})`}>
        {queue.loading && !queue.data ? (
          <Spinner />
        ) : waiting.length ? (
          <Table headers={["Rollout", "Approved document", "Team", "Stage", "Coordinator", "Handed over", "With you for"]}>
            {waiting.map((rollout, index) => (
              <motion.tr key={rollout.id} {...staggerIn(index)} className="hover:bg-gray-50">
                <Td>
                  <Link to={`/rollouts/${rollout.id}`} className="font-medium text-blue-600 hover:underline">
                    {rollout.university.code} · {rollout.course.code}
                  </Link>
                  <div className="text-xs text-gray-500">{rollout.course.title}</div>
                </Td>
                <Td>
                  <VersionBadge version={rollout.current_version} />
                </Td>
                <Td className="text-xs">{rollout.content_team?.name ?? "—"}</Td>
                <Td className="whitespace-nowrap text-xs font-medium text-teal-800">{rollout.content_stage_display || "—"}</Td>
                <Td>{rollout.coordinator?.full_name ?? "—"}</Td>
                <Td className="text-xs text-gray-500">{formatDateTime(rollout.handed_to_content_at)}</Td>
                <Td className="text-xs text-gray-700">{rollout.handed_to_content_at ? timeSince(rollout.handed_to_content_at) : "—"}</Td>
              </motion.tr>
            ))}
          </Table>
        ) : (
          <EmptyState>Nothing handed over right now.</EmptyState>
        )}
      </Card>
      <Card title={`In sequence review or Program Ops (${downstream.data?.length ?? 0})`}>
        {downstream.loading && !downstream.data ? (
          <Spinner />
        ) : downstream.data?.length ? (
          <Table headers={["Rollout", "Status", "Coordinator", "Prod Sequence submitted"]}>
            {downstream.data.map((rollout, index) => (
              <motion.tr key={rollout.id} {...staggerIn(index)} className="hover:bg-gray-50">
                <Td>
                  <Link to={`/rollouts/${rollout.id}`} className="font-medium text-blue-600 hover:underline">
                    {rollout.university.code} · {rollout.course.code}
                  </Link>
                </Td>
                <Td>
                  <StatusPill meta={meta} status={rollout.status} stage={rollout.content_stage} />
                </Td>
                <Td>{rollout.coordinator?.full_name ?? "—"}</Td>
                <Td className="text-xs text-gray-500">{formatDateTime(rollout.prod_sequence_submitted_at)}</Td>
              </motion.tr>
            ))}
          </Table>
        ) : (
          <EmptyState>Nothing in sequence review or Program Ops right now.</EmptyState>
        )}
      </Card>
      <Card title="Recently live">
        {live.loading && !live.data ? (
          <Spinner />
        ) : recent.length ? (
          <Table headers={["Rollout", "Document", "Semester", "Live since"]}>
            {recent.map((rollout, index) => (
              <motion.tr key={rollout.id} {...staggerIn(index)} className="hover:bg-gray-50">
                <Td>
                  <Link to={`/rollouts/${rollout.id}`} className="font-medium text-blue-600 hover:underline">
                    {rollout.university.code} · {rollout.course.code}
                  </Link>
                </Td>
                <Td>
                  <VersionBadge version={rollout.current_version} />
                </Td>
                <Td className="whitespace-nowrap">{rollout.semester_label || rollout.term?.name || "—"}</Td>
                <Td className="text-xs text-gray-500">{formatDateTime(rollout.live_at)}</Td>
              </motion.tr>
            ))}
          </Table>
        ) : (
          <EmptyState>No rollouts are live yet.</EmptyState>
        )}
      </Card>
    </div>
  );
}
