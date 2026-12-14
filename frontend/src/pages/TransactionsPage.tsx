import { motion } from "motion/react";
import { useState } from "react";
import { Link } from "react-router-dom";

import { api } from "../api/client";
import type { AuditLog, Course, University, UserBrief } from "../api/types";
import { Badge, Card, EmptyState, ErrorBanner, PageHeader, Select, Spinner, STATUS_LABELS, Table, Td } from "../components/ui";
import { EVENT_CATEGORIES, EVENT_TEXT, type EventCategory } from "../lib/events";
import { formatDateTime } from "../lib/format";
import { staggerIn } from "../lib/motion";
import { useApi } from "../lib/useApi";

const statusLabel = (value: string) =>
  (STATUS_LABELS as Record<string, string>)[value] ?? value.replace(/_/g, " ");

/** Portal-wide transactions log across all universities, courses, and rollouts. */
export function TransactionsPage() {
  const [university, setUniversity] = useState("");
  const [course, setCourse] = useState("");
  const [actorId, setActorId] = useState("");
  const [category, setCategory] = useState<EventCategory>("");

  const universities = useApi(() => api.get<University[]>("/universities/"), []);
  const courses = useApi(() => api.get<Course[]>("/courses/"), []);
  const users = useApi(() => api.get<UserBrief[]>("/users/"), []);

  const eventTypes = EVENT_CATEGORIES.find((c) => c.value === category)?.types ?? [];
  const logs = useApi(
    () =>
      api.get<AuditLog[]>("/audit-logs/", {
        university: university || undefined,
        course: course || undefined,
        include_rollouts: course ? "true" : undefined,
        actor: actorId || undefined,
        event_type: eventTypes.length ? eventTypes.join(",") : undefined,
        order: "desc",
        limit: "150",
      }),
    [university, course, actorId, category],
  );

  return (
    <div className="space-y-6">
      <PageHeader
        title="Transactions"
        subtitle="Portal-wide timeline of approvals, document uploads, content handovers, slot & LTP updates, and TeachOS releases."
      />
      <Card>
        <div className="mb-4 flex flex-wrap items-center gap-3">
          <Select
            aria-label="Category"
            className="w-52"
            value={category}
            onChange={(event) => setCategory(event.target.value as EventCategory)}
            options={EVENT_CATEGORIES.map((c) => ({ value: c.value, label: c.label }))}
          />
          <Select
            aria-label="University"
            className="w-44"
            value={university}
            onChange={(event) => setUniversity(event.target.value)}
            placeholder="All universities"
            options={(universities.data ?? []).map((u) => ({ value: u.id, label: `${u.code} · ${u.name}` }))}
          />
          <Select
            aria-label="Course"
            className="w-48"
            value={course}
            onChange={(event) => setCourse(event.target.value)}
            placeholder="All courses"
            options={(courses.data ?? []).map((c) => ({ value: c.id, label: `${c.code} · ${c.title}` }))}
          />
          <Select
            aria-label="Actor"
            className="w-48"
            value={actorId}
            onChange={(event) => setActorId(event.target.value)}
            placeholder="All people"
            options={(users.data ?? []).map((u) => ({ value: String(u.id), label: u.full_name }))}
          />
        </div>

        <ErrorBanner message={logs.error} />
        {logs.loading && !logs.data ? (
          <Spinner />
        ) : logs.data?.length ? (
          <Table headers={["When", "Who", "Target", "Transaction", "Details"]}>
            {logs.data.map((log, index) => {
              const note = typeof log.after_data.note === "string" ? log.after_data.note : "";
              const teachosRef = typeof log.after_data.teachos_reference === "string" ? log.after_data.teachos_reference : "";
              const slotsReq = typeof log.after_data.estimated_slots_required === "number" ? log.after_data.estimated_slots_required : null;
              return (
                <motion.tr key={log.id} {...staggerIn(index)} className="hover:bg-gray-50">
                  <Td className="whitespace-nowrap text-xs text-gray-500">{formatDateTime(log.created_at)}</Td>
                  <Td className="whitespace-nowrap text-xs">
                    <div className="font-medium text-gray-900">{log.actor.full_name}</div>
                    {log.on_behalf_of && <div className="text-gray-500">for {log.on_behalf_of}</div>}
                  </Td>
                  <Td className="whitespace-nowrap text-xs">
                    {log.rollout ? (
                      <Link to={`/rollouts/${log.rollout}`} className="font-medium text-blue-600 hover:underline">
                        {log.university_code} · {log.course_code}
                        {log.term_code && <span className="ml-1 font-normal text-gray-400">({log.term_code})</span>}
                      </Link>
                    ) : log.course ? (
                      <Link to={`/courses/${log.course}`} className="font-medium text-blue-600 hover:underline">
                        {log.course_code ?? "Course"}
                      </Link>
                    ) : (
                      <span className="text-gray-400">{log.entity_type}</span>
                    )}
                  </Td>
                  <Td className="text-xs text-gray-800">
                    <div>{EVENT_TEXT[log.event_type] ?? log.event_type.replace(/_/g, " ")}</div>
                    {log.from_status && log.to_status && log.from_status !== log.to_status && (
                      <div className="mt-0.5 text-[11px] text-gray-400">
                        {statusLabel(log.from_status)} → {statusLabel(log.to_status)}
                      </div>
                    )}
                  </Td>
                  <Td className="max-w-xs text-xs text-gray-600">
                    <div className="flex flex-wrap items-center gap-1.5">
                      {slotsReq !== null && <Badge tone="indigo">{slotsReq} slots</Badge>}
                      {teachosRef && <Badge tone="emerald">{teachosRef}</Badge>}
                      {note && <span className="line-clamp-2 text-gray-600">{note}</span>}
                      {!note && slotsReq === null && !teachosRef && <span className="text-gray-400">—</span>}
                    </div>
                  </Td>
                </motion.tr>
              );
            })}
          </Table>
        ) : (
          <EmptyState>No transactions match the current filter.</EmptyState>
        )}
      </Card>
    </div>
  );
}
