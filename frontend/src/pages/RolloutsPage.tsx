import { useState } from "react";
import { Link } from "react-router-dom";

import { api } from "../api/client";
import type { Rollout, Term, University } from "../api/types";
import { useAuth, useCurrentUser } from "../auth/AuthContext";
import { Badge, Card, EmptyState, ErrorBanner, PageHeader, Select, Spinner, StatusPill, Table, Td } from "../components/ui";
import { formatDateTime, isCsi, labelFor } from "../lib/format";
import { useApi } from "../lib/useApi";

export function RolloutsPage() {
  const user = useCurrentUser();
  const { meta } = useAuth();
  const [university, setUniversity] = useState("");
  const [term, setTerm] = useState("");
  const [status, setStatus] = useState("");
  const [mine, setMine] = useState(false);
  const universities = useApi(() => api.get<University[]>("/universities/"), []);
  const terms = useApi(() => api.get<Term[]>("/terms/"), []);
  const rollouts = useApi(
    () => api.get<Rollout[]>("/rollouts/", { university, term, status, coordinator: mine ? "me" : undefined }),
    [university, term, status, mine],
  );

  return (
    <div>
      <PageHeader title="Rollouts" subtitle="Each course shared with a university for a term, and where it stands." />
      <Card>
        <div className="mb-4 flex flex-wrap items-center gap-3">
          {(universities.data?.length ?? 0) > 1 && (
            <Select
              aria-label="University"
              className="w-48"
              value={university}
              onChange={(event) => setUniversity(event.target.value)}
              placeholder="All universities"
              options={(universities.data ?? []).map((item) => ({ value: item.id, label: item.code }))}
            />
          )}
          <Select aria-label="Term" className="w-40" value={term} onChange={(event) => setTerm(event.target.value)} placeholder="All terms" options={(terms.data ?? []).map((item) => ({ value: item.id, label: item.code }))} />
          <Select aria-label="Status" className="w-52" value={status} onChange={(event) => setStatus(event.target.value)} placeholder="All statuses" options={meta?.enums.RolloutStatus ?? []} />
          {isCsi(user.role) && (
            <label className="flex items-center gap-1.5 text-sm text-slate-600">
              <input type="checkbox" checked={mine} onChange={(event) => setMine(event.target.checked)} /> Coordinated by me
            </label>
          )}
        </div>
        <ErrorBanner message={rollouts.error} />
        {rollouts.loading && !rollouts.data ? (
          <Spinner />
        ) : rollouts.data?.length ? (
          <Table headers={["University", "Course", "Term", "Status", "Active version", "Open requests", "Coordinator", "Updated"]}>
            {rollouts.data.map((rollout) => (
              <tr key={rollout.id} className="hover:bg-slate-50">
                <Td className="font-medium">{rollout.university.code}</Td>
                <Td>
                  <Link to={`/rollouts/${rollout.id}`} className="text-indigo-600 hover:underline">
                    {rollout.course.code} · {rollout.course.title}
                  </Link>
                </Td>
                <Td>{rollout.term.code}</Td>
                <Td>
                  <StatusPill status={rollout.status} label={labelFor(meta, "RolloutStatus", rollout.status)} />
                </Td>
                <Td>
                  {rollout.active_version.version_label}
                  {rollout.active_version.is_deviation_from_base && (
                    <span className="ml-1">
                      <Badge tone="rose">Deviation</Badge>
                    </span>
                  )}
                </Td>
                <Td>{rollout.open_request_count}</Td>
                <Td>{rollout.coordinator?.full_name ?? "—"}</Td>
                <Td className="text-xs text-slate-500">{formatDateTime(rollout.updated_at)}</Td>
              </tr>
            ))}
          </Table>
        ) : (
          <EmptyState>No rollouts match these filters.</EmptyState>
        )}
      </Card>
    </div>
  );
}
