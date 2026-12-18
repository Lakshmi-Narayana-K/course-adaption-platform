import { ExternalLink } from "lucide-react";
import { motion } from "motion/react";
import { Link } from "react-router-dom";

import { api } from "../api/client";
import type { Rollout } from "../api/types";
import { VersionBadge } from "../components/VersionTimeline";
import { Card, EmptyState, ErrorBanner, PageHeader, Spinner, Table, Td } from "../components/ui";
import { formatDateTime, timeSince } from "../lib/format";
import { staggerIn } from "../lib/motion";
import { useApi } from "../lib/useApi";

/** Program Ops queue: rollouts CSI verified and handed over to load into TeachOS via Campus Admin Portal. */
export function ProgramOpsQueuePage() {
  const queue = useApi(() => api.get<Rollout[]>("/rollouts/", { status: "with_program_ops" }), []);
  const live = useApi(() => api.get<Rollout[]>("/rollouts/", { status: "live" }), []);
  const waiting = [...(queue.data ?? [])].sort((a, b) =>
    (a.handed_to_program_ops_at ?? "").localeCompare(b.handed_to_program_ops_at ?? ""),
  );
  const recent = [...(live.data ?? [])].sort((a, b) => (b.live_at ?? "").localeCompare(a.live_at ?? "")).slice(0, 10);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Program Ops queue"
        subtitle="Rollouts where CSI verified the Prod Sequence and slot fit. Load each Prod Sequence into TeachOS via the Campus Admin Portal, align instructors, and mark it Live."
      />
      <ErrorBanner message={queue.error ?? live.error} />
      <Card title={`Ready to load in TeachOS (${waiting.length})`}>
        {queue.loading && !queue.data ? (
          <Spinner />
        ) : waiting.length ? (
          <Table headers={["Rollout", "Document", "Prod Sequence", "Slots", "Coordinator", "Handed over", "Waiting for"]}>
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
                <Td className="text-xs">
                  {rollout.prod_sequence_url ? (
                    <a
                      href={rollout.prod_sequence_url}
                      target="_blank"
                      rel="noreferrer noopener"
                      className="inline-flex items-center gap-1 text-blue-600 hover:underline"
                    >
                      Open sheet <ExternalLink className="size-3" />
                    </a>
                  ) : (
                    "—"
                  )}
                </Td>
                <Td className="text-xs">
                  <div>
                    <span className="font-medium text-gray-700">Slot fit: </span>
                    {rollout.slot_summary ? (
                      <span className="text-gray-900">
                        {rollout.slot_summary.status_display}
                        {rollout.slot_summary.required_slots !== null &&
                          rollout.slot_summary.total_available_slots !== null &&
                          ` (${rollout.slot_summary.required_slots}/${rollout.slot_summary.total_available_slots})`}
                      </span>
                    ) : (
                      "—"
                    )}
                  </div>
                  {rollout.slot_overflow_override_reason && (
                    <div className="mt-1 text-amber-800">
                      <span className="font-medium">Overflow reason: </span>
                      {rollout.slot_overflow_override_reason}
                    </div>
                  )}
                  {rollout.available_slots_note && (
                    <div className="mt-1 text-gray-600">
                      <span className="font-medium">Handover note: </span>
                      {rollout.available_slots_note}
                    </div>
                  )}
                </Td>
                <Td>{rollout.coordinator?.full_name ?? "—"}</Td>
                <Td className="text-xs text-gray-500">{formatDateTime(rollout.handed_to_program_ops_at)}</Td>
                <Td className="text-xs text-gray-700">
                  {rollout.handed_to_program_ops_at ? timeSince(rollout.handed_to_program_ops_at) : "—"}
                </Td>
              </motion.tr>
            ))}
          </Table>
        ) : (
          <EmptyState>Nothing waiting to be loaded in TeachOS right now.</EmptyState>
        )}
      </Card>
      <Card title="Recently live">
        {live.loading && !live.data ? (
          <Spinner />
        ) : recent.length ? (
          <Table headers={["Rollout", "Document", "TeachOS reference", "Semester", "Live since"]}>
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
                <Td className="text-xs text-gray-700">{rollout.teachos_reference || "—"}</Td>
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
