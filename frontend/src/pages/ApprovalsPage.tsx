import { motion } from "motion/react";
import { Link } from "react-router-dom";

import { api } from "../api/client";
import type { ChangeRequest, Rollout } from "../api/types";
import { EmptyState, ErrorBanner, Card, PageHeader, Spinner, StatusPill, Table, Td } from "../components/ui";
import { formatDateTime } from "../lib/format";
import { staggerIn } from "../lib/motion";
import { useApi } from "../lib/useApi";

/** The CSI Head's queue: everything a coordinator wants to send to a university, plus rollouts ready to go live. */
export function ApprovalsPage() {
  const shares = useApi(() => api.get<Rollout[]>("/rollouts/", { status: "pending_approval" }), []);
  const requests = useApi(() => api.get<ChangeRequest[]>("/change-requests/", { status: ["pending_approval", "rejection_pending"] }), []);
  const ready = useApi(() => api.get<Rollout[]>("/rollouts/", { status: "approved" }), []);

  return (
    <div className="space-y-6">
      <PageHeader title="Waiting for my approval" subtitle="Nothing reaches a university until you approve it. Open an item to approve it or send it back with a reason." />
      <ErrorBanner message={shares.error ?? requests.error ?? ready.error} />

      <Card title={`Courses to share (${shares.data?.length ?? 0})`}>
        <RolloutRows rollouts={shares.data} loading={shares.loading} empty="No shares waiting." />
      </Card>

      <Card title={`Versions and rejections to send (${requests.data?.length ?? 0})`}>
        {requests.loading && !requests.data ? (
          <Spinner />
        ) : requests.data?.length ? (
          <Table headers={["Ref", "University · Course", "Asking to", "Coordinator", "Version", "Waiting since"]}>
            {requests.data.map((request, index) => (
              <motion.tr key={request.id} {...staggerIn(index)} className="hover:bg-gray-50">
                <Td>
                  <Link to={`/requests/${request.id}`} className="font-medium text-blue-600 hover:underline">
                    {request.reference_code}
                  </Link>
                </Td>
                <Td>
                  {request.university_code} · {request.course_code}
                  <div className="text-xs text-gray-500">{request.request_type_display}</div>
                </Td>
                <Td>
                  <StatusPill status={request.status} label={request.status === "rejection_pending" ? "Reject" : "Send for review"} />
                </Td>
                <Td>{request.owner?.full_name ?? "—"}</Td>
                <Td>{request.resolved_in_version?.label ?? "—"}</Td>
                <Td className="text-xs text-gray-500">{formatDateTime(request.status_changed_at)}</Td>
              </motion.tr>
            ))}
          </Table>
        ) : (
          <EmptyState>No versions or rejections waiting.</EmptyState>
        )}
      </Card>

      <Card title={`Approved by the university, ready to go live (${ready.data?.length ?? 0})`}>
        <RolloutRows rollouts={ready.data} loading={ready.loading} empty="No rollouts waiting to go live." />
      </Card>
    </div>
  );
}

function RolloutRows({ rollouts, loading, empty }: { rollouts: Rollout[] | null; loading: boolean; empty: string }) {
  if (loading && !rollouts) return <Spinner />;
  if (!rollouts?.length) return <EmptyState>{empty}</EmptyState>;
  return (
    <Table headers={["University", "Course", "Term", "Coordinator", "Waiting since"]}>
      {rollouts.map((rollout, index) => (
        <motion.tr key={rollout.id} {...staggerIn(index)} className="hover:bg-gray-50">
          <Td className="font-medium">{rollout.university.code}</Td>
          <Td>
            <Link to={`/rollouts/${rollout.id}`} className="text-blue-600 hover:underline">
              {rollout.course.code} · {rollout.course.title}
            </Link>
          </Td>
          <Td>{rollout.term.code}</Td>
          <Td>{rollout.coordinator?.full_name ?? "—"}</Td>
          <Td className="text-xs text-gray-500">{formatDateTime(rollout.status_changed_at)}</Td>
        </motion.tr>
      ))}
    </Table>
  );
}
