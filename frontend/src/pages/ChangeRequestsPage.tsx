import { Plus } from "lucide-react";
import { motion } from "motion/react";
import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";

import { api } from "../api/client";
import type { ChangeRequest, Rollout, University } from "../api/types";
import { useAuth, useCan } from "../auth/AuthContext";
import { ChangeRequestFormModal } from "../components/ChangeRequestFormModal";
import { Badge, Button, Card, EmptyState, ErrorBanner, Input, PageHeader, Select, SlaPill, Spinner, StatusPill, Table, Td } from "../components/ui";
import { formatDateTime } from "../lib/format";
import { staggerIn } from "../lib/motion";
import { useApi } from "../lib/useApi";

const FILTER_KEYS = ["status", "university", "request_type", "sla_status", "priority", "owner", "open", "search"] as const;

export function ChangeRequestsPage() {
  const { meta } = useAuth();
  const can = useCan();
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const filters = Object.fromEntries(FILTER_KEYS.map((key) => [key, params.get(key) ?? ""])) as Record<(typeof FILTER_KEYS)[number], string>;
  const [creating, setCreating] = useState(false);

  const requests = useApi(() => api.get<ChangeRequest[]>("/change-requests/", filters), [params.toString()]);
  const universities = useApi(() => api.get<University[]>("/universities/"), []);
  const rollouts = useApi(() => (can("raise_request") ? api.get<Rollout[]>("/rollouts/") : Promise.resolve([])), [can]);

  const setFilter = (key: string, value: string) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    setParams(next, { replace: true });
  };

  return (
    <div>
      <PageHeader
        title="Change Requests"
        subtitle="Open → Sent for review → Resolved. Each request has an owner and an SLA."
        actions={
          can("raise_request") && (
            <Button onClick={() => setCreating(true)}>
              <Plus className="h-4 w-4" /> Raise request
            </Button>
          )
        }
      />
      <Card>
        <div className="mb-4 grid gap-2 md:grid-cols-3 lg:grid-cols-7">
          <Input aria-label="Search" className="md:col-span-2" placeholder="Search ref, topic, text" value={filters.search} onChange={(event) => setFilter("search", event.target.value)} />
          <Select aria-label="Status" value={filters.status} onChange={(event) => setFilter("status", event.target.value)} placeholder="Any status" options={meta?.enums.ChangeRequestStatus ?? []} />
          <Select aria-label="SLA" value={filters.sla_status} onChange={(event) => setFilter("sla_status", event.target.value)} placeholder="Any SLA" options={meta?.enums.SlaStatus ?? []} />
          <Select aria-label="Type" value={filters.request_type} onChange={(event) => setFilter("request_type", event.target.value)} placeholder="Any type" options={meta?.enums.RequestType ?? []} />
          {(universities.data?.length ?? 0) > 1 && (
            <Select aria-label="University" value={filters.university} onChange={(event) => setFilter("university", event.target.value)} placeholder="Any university" options={(universities.data ?? []).map((item) => ({ value: item.id, label: item.code }))} />
          )}
          <Select aria-label="Priority" value={filters.priority} onChange={(event) => setFilter("priority", event.target.value)} placeholder="Any priority" options={meta?.enums.Priority ?? []} />
        </div>
        <div className="mb-3 flex gap-4 text-sm text-gray-600">
          <label className="flex items-center gap-1.5">
            <input type="checkbox" checked={filters.open === "true"} onChange={(event) => setFilter("open", event.target.checked ? "true" : "")} /> Open only
          </label>
          {can("work_request") && (
            <label className="flex items-center gap-1.5">
              <input type="checkbox" checked={filters.owner === "me"} onChange={(event) => setFilter("owner", event.target.checked ? "me" : "")} /> Owned by me
            </label>
          )}
        </div>
        <ErrorBanner message={requests.error} />
        {requests.loading && !requests.data ? (
          <Spinner />
        ) : requests.data?.length ? (
          <Table headers={["Ref", "University · Course · Term", "Type", "Status", "SLA", "Version", "Owner", "Updated"]}>
            {requests.data.map((request, index) => (
              <motion.tr key={request.id} {...staggerIn(index)} className="cursor-pointer hover:bg-gray-50" onClick={() => navigate(`/requests/${request.id}`)}>
                <Td>
                  <Link to={`/requests/${request.id}`} className="font-medium text-blue-600 hover:underline" onClick={(event) => event.stopPropagation()}>
                    {request.reference_code}
                  </Link>
                  {request.priority === "urgent" || request.priority === "high" ? (
                    <span className="ml-1">
                      <Badge tone="rose">{request.priority}</Badge>
                    </span>
                  ) : null}
                </Td>
                <Td>
                  {request.university_code} · {request.course_code} · {request.term_code}
                  {request.target_module_or_topic && <div className="text-xs text-gray-500">{request.target_module_or_topic}</div>}
                </Td>
                <Td>{request.request_type_display}</Td>
                <Td>
                  <StatusPill status={request.status} label={request.status_display} />
                </Td>
                <Td>
                  <SlaPill status={request.sla.status} />
                </Td>
                <Td>{request.resolved_in_version?.label ?? "—"}</Td>
                <Td>{request.owner?.full_name ?? "—"}</Td>
                <Td className="text-xs text-gray-500">{formatDateTime(request.updated_at)}</Td>
              </motion.tr>
            ))}
          </Table>
        ) : (
          <EmptyState>No change requests match these filters.</EmptyState>
        )}
      </Card>
      {creating && <ChangeRequestFormModal open rollouts={rollouts.data ?? []} onClose={() => setCreating(false)} onCreated={(request) => navigate(`/requests/${request.id}`)} />}
    </div>
  );
}
