import { motion } from "motion/react";
import { useState } from "react";
import { Link } from "react-router-dom";

import { api } from "../api/client";
import type { AuditLog, Batch, Course, University, UserBrief } from "../api/types";
import { Badge, Button, Card, EmptyState, ErrorBanner, PageHeader, Select, Spinner, STATUS_LABELS, StickyTable, StickyTd, StickyTdFirst } from "../components/ui";
import { EVENT_CATEGORIES, EVENT_TEXT, type EventCategory } from "../lib/events";
import { formatActor, formatDateTime } from "../lib/format";
import { staggerIn } from "../lib/motion";
import { useApi } from "../lib/useApi";

const statusLabel = (value: string) =>
  (STATUS_LABELS as Record<string, string>)[value] ?? value.replace(/_/g, " ");

function csvCell(value: string | number | null | undefined): string {
  const text = value === null || value === undefined ? "" : String(value);
  return `"${text.replace(/"/g, '""')}"`;
}

function downloadTransactionsCsv(rows: AuditLog[]) {
  const headers = ["When", "Actor", "On behalf of", "Target", "Batch", "Semester", "Event", "From status", "To status", "Note", "Slots", "TeachOS ref"];
  const lines = [
    headers.map(csvCell).join(","),
    ...rows.map((log) =>
      [
        log.created_at,
        formatActor(log.actor),
        log.on_behalf_of,
        log.rollout ? `${log.university_code} · ${log.course_code}` : log.course_code ?? log.entity_type,
        log.batch_name ?? "",
        log.semester_number ? `Sem ${log.semester_number}` : (log.term_code ?? ""),
        EVENT_TEXT[log.event_type] ?? log.event_type,
        log.from_status ? statusLabel(log.from_status) : "",
        log.to_status ? statusLabel(log.to_status) : "",
        typeof log.after_data.note === "string" ? log.after_data.note : "",
        typeof log.after_data.estimated_slots_required === "number" ? log.after_data.estimated_slots_required : "",
        typeof log.after_data.teachos_reference === "string" ? log.after_data.teachos_reference : "",
      ]
        .map(csvCell)
        .join(","),
    ),
  ];
  const blob = new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = `transactions-${new Date().toISOString().slice(0, 10)}.csv`;
  anchor.click();
  URL.revokeObjectURL(url);
}

/** Portal-wide transactions log across all universities, courses, and rollouts. */
export function TransactionsPage() {
  const [university, setUniversity] = useState("");
  const [course, setCourse] = useState("");
  const [batchId, setBatchId] = useState("");
  const [semesterNumber, setSemesterNumber] = useState("");
  const [actorId, setActorId] = useState("");
  const [category, setCategory] = useState<EventCategory>("");

  const universities = useApi(() => api.get<University[]>("/universities/"), []);
  const courses = useApi(() => api.get<Course[]>("/courses/"), []);
  const batches = useApi(() => api.get<Batch[]>("/batches/"), []);
  const users = useApi(() => api.get<UserBrief[]>("/users/"), []);
  const selectedBatch = (batches.data ?? []).find((b) => b.id === batchId);

  const eventTypes = EVENT_CATEGORIES.find((c) => c.value === category)?.types ?? [];
  const logs = useApi(
    () =>
      api.get<AuditLog[]>("/audit-logs/", {
        university: university || undefined,
        course: course || undefined,
        batch: batchId || undefined,
        semester_number: semesterNumber || undefined,
        include_rollouts: course ? "true" : undefined,
        actor: actorId || undefined,
        event_type: eventTypes.length ? eventTypes.join(",") : undefined,
        order: "desc",
        limit: "150",
      }),
    [university, course, batchId, semesterNumber, actorId, category],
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
            aria-label="Batch"
            className="w-52"
            value={batchId}
            onChange={(event) => {
              setBatchId(event.target.value);
              setSemesterNumber("");
            }}
            placeholder="All batches"
            options={(batches.data ?? []).map((b) => ({ value: b.id, label: b.display_name }))}
          />
          {selectedBatch && (
            <Select
              aria-label="Semester"
              className="w-40"
              value={semesterNumber}
              onChange={(event) => setSemesterNumber(event.target.value)}
              placeholder="All semesters"
              options={selectedBatch.semesters.map((s) => ({
                value: String(s.semester_number),
                label: `Sem ${s.semester_number}`,
              }))}
            />
          )}
          <Select
            aria-label="Actor"
            className="w-48"
            value={actorId}
            onChange={(event) => setActorId(event.target.value)}
            placeholder="All people"
            options={(users.data ?? []).map((u) => ({ value: String(u.id), label: formatActor(u) }))}
          />
          {logs.data?.length ? (
            <Button variant="secondary" className="ml-auto" onClick={() => downloadTransactionsCsv(logs.data ?? [])}>
              Export CSV
            </Button>
          ) : null}
        </div>

        <ErrorBanner message={logs.error} />
        {logs.loading && !logs.data ? (
          <Spinner />
        ) : logs.data?.length ? (
          <>
            <motion.div className="space-y-3 md:hidden" initial={false}>
              {logs.data.map((log, index) => (
                <motion.div key={log.id} {...staggerIn(index)} className="rounded-lg border border-gray-200 bg-white p-3 text-xs">
                  <div className="text-gray-500">{formatDateTime(log.created_at)}</div>
                  <div className="mt-1 font-medium text-gray-900">{formatActor(log.actor)}</div>
                  <div className="mt-2 text-gray-800">{EVENT_TEXT[log.event_type] ?? log.event_type.replace(/_/g, " ")}</div>
                  {log.rollout && (
                    <Link to={`/rollouts/${log.rollout}`} className="mt-1 inline-block text-blue-600">
                      {log.university_code} · {log.course_code}
                      {log.semester_label && <span className="ml-1 text-gray-500">({log.semester_label})</span>}
                    </Link>
                  )}
                </motion.div>
              ))}
            </motion.div>
            <div className="hidden md:block">
              <StickyTable headers={["When", "Who", "Target", "Batch & Semester", "Transaction", "Details"]}>
                {logs.data.map((log, index) => {
                  const note = typeof log.after_data.note === "string" ? log.after_data.note : "";
                  const teachosRef = typeof log.after_data.teachos_reference === "string" ? log.after_data.teachos_reference : "";
                  const slotsReq = typeof log.after_data.estimated_slots_required === "number" ? log.after_data.estimated_slots_required : null;
                  return (
                    <motion.tr key={log.id} {...staggerIn(index)} className="hover:bg-gray-50">
                      <StickyTdFirst className="whitespace-nowrap text-xs text-gray-500">{formatDateTime(log.created_at)}</StickyTdFirst>
                      <StickyTd className="whitespace-nowrap text-xs">
                        <div className="font-medium text-gray-900">{formatActor(log.actor)}</div>
                        {log.on_behalf_of && <div className="text-gray-500">for {log.on_behalf_of}</div>}
                      </StickyTd>
                      <StickyTd className="whitespace-nowrap text-xs">
                        {log.rollout ? (
                          <Link to={`/rollouts/${log.rollout}`} className="font-medium text-blue-600 hover:underline">
                            {log.university_code} · {log.course_code}
                          </Link>
                        ) : log.course ? (
                          <Link to={`/courses/${log.course}`} className="font-medium text-blue-600 hover:underline">
                            {log.course_code ?? "Course"}
                          </Link>
                        ) : (
                          <span className="text-gray-400">{log.entity_type}</span>
                        )}
                      </StickyTd>
                      <StickyTd className="whitespace-nowrap text-xs text-gray-600">
                        {log.semester_label || log.term_code || "—"}
                      </StickyTd>
                      <StickyTd className="text-xs text-gray-800">
                        <div>{EVENT_TEXT[log.event_type] ?? log.event_type.replace(/_/g, " ")}</div>
                        {log.from_status && log.to_status && log.from_status !== log.to_status && (
                          <div className="mt-0.5 text-[11px] text-gray-400">
                            {statusLabel(log.from_status)} → {statusLabel(log.to_status)}
                          </div>
                        )}
                      </StickyTd>
                      <StickyTd className="max-w-xs text-xs text-gray-600">
                        <div className="flex flex-wrap items-center gap-1.5">
                          {slotsReq !== null && <Badge tone="indigo">{slotsReq} slots</Badge>}
                          {teachosRef && <Badge tone="emerald">{teachosRef}</Badge>}
                          {note && <span className="line-clamp-2 text-gray-600">{note}</span>}
                          {!note && slotsReq === null && !teachosRef && <span className="text-gray-400">—</span>}
                        </div>
                      </StickyTd>
                    </motion.tr>
                  );
                })}
              </StickyTable>
            </div>
          </>
        ) : (
          <EmptyState>No transactions match the current filter.</EmptyState>
        )}
      </Card>
    </div>
  );
}
