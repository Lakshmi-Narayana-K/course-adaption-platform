import { motion } from "motion/react";
import { Link } from "react-router-dom";

import { api } from "../api/client";
import type { Rollout } from "../api/types";
import { VersionBadge } from "../components/VersionTimeline";
import { Card, EmptyState, ErrorBanner, PageHeader, Spinner, StatusPill, Table, Td } from "../components/ui";
import { formatDateTime, timeSince } from "../lib/format";
import { staggerIn } from "../lib/motion";
import { useApi } from "../lib/useApi";

/** The content team's queue (only their team's rollouts): work handed to them, what is back with CSI for testing, and what went live. */
export function ContentQueuePage() {
  const queue = useApi(() => api.get<Rollout[]>("/rollouts/", { status: "with_content_team" }), []);
  const testing = useApi(() => api.get<Rollout[]>("/rollouts/", { status: "ready_for_csi_testing,university_beta_review,beta_changes_requested,beta_approved_by_university,production_check" }), []);
  const live = useApi(() => api.get<Rollout[]>("/rollouts/", { status: "live" }), []);
  const waiting = [...(queue.data ?? [])].sort((a, b) => (a.handed_to_content_at ?? "").localeCompare(b.handed_to_content_at ?? ""));
  const recent = [...(live.data ?? [])].sort((a, b) => (b.live_at ?? "").localeCompare(a.live_at ?? "")).slice(0, 10);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Content queue"
        subtitle="Courses the university approved and CSI handed to your team. Build the content from the approved document, load it, update the stage as you go, push it to beta for CSI testing, then to production."
      />
      <ErrorBanner message={queue.error ?? testing.error ?? live.error} />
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
      <Card title={`With CSI on beta or production (${testing.data?.length ?? 0})`}>
        {testing.loading && !testing.data ? (
          <Spinner />
        ) : testing.data?.length ? (
          <Table headers={["Rollout", "Status", "Coordinator", "Pushed to beta"]}>
            {testing.data.map((rollout, index) => (
              <motion.tr key={rollout.id} {...staggerIn(index)} className="hover:bg-gray-50">
                <Td>
                  <Link to={`/rollouts/${rollout.id}`} className="font-medium text-blue-600 hover:underline">
                    {rollout.university.code} · {rollout.course.code}
                  </Link>
                </Td>
                <Td>
                  <StatusPill status={rollout.status} />
                </Td>
                <Td>{rollout.coordinator?.full_name ?? "—"}</Td>
                <Td className="text-xs text-gray-500">{formatDateTime(rollout.ready_for_testing_at)}</Td>
              </motion.tr>
            ))}
          </Table>
        ) : (
          <EmptyState>Nothing with CSI right now.</EmptyState>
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
                <Td className="whitespace-nowrap">{rollout.term.name}</Td>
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
