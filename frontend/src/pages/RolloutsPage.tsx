import { motion } from "motion/react";
import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { api } from "../api/client";
import type { Rollout, RolloutStatus, Term, University } from "../api/types";
import { useAuth, useCan } from "../auth/AuthContext";
import { VersionBadge } from "../components/VersionTimeline";
import { Badge, Card, EmptyState, ErrorBanner, PageHeader, Select, SlaPill, Spinner, STATUS_LABELS, StatusPill, Table, Td } from "../components/ui";
import { formatDateTime, labelFor } from "../lib/format";
import { EASE_OUT, staggerIn } from "../lib/motion";
import { useApi } from "../lib/useApi";

const UNIVERSITY_STATUS_TABS: (RolloutStatus | "")[] = [
  "",
  "awaiting_university_review",
  "university_edits_requested",
  "approved_by_university",
  "live",
];
const INTERNAL_STATUS_TABS: (RolloutStatus | "")[] = [
  "",
  "preparing_for_university",
  "awaiting_csi_head",
  "csi_head_changes_requested",
  "awaiting_university_review",
  "university_edits_requested",
  "approved_by_university",
  "with_content_team",
  "csi_sequence_review",
  "with_program_ops",
  "live",
];

export function RolloutsPage() {
  const { meta } = useAuth();
  const can = useCan();
  const [params, setParams] = useSearchParams();
  const status = params.get("status") ?? "";
  const [university, setUniversity] = useState("");
  const [term, setTerm] = useState("");
  const [mine, setMine] = useState(false);
  const universities = useApi(() => api.get<University[]>("/universities/"), []);
  const terms = useApi(() => api.get<Term[]>("/terms/"), []);
  const rollouts = useApi(
    () => api.get<Rollout[]>("/rollouts/", { university, term, status, coordinator: mine ? "me" : undefined }),
    [university, term, status, mine],
  );

  const setStatus = (value: string) => setParams(value ? { status: value } : {}, { replace: true });

  return (
    <div>
      <PageHeader
        title="Rollouts"
        subtitle={
          can("view_internal")
            ? "Each course adapted for a university semester: CSI prep, university approval, content & Prod Sequence, slot review, Program Ops TeachOS loading, and Live."
            : "Courses CSI has sent you for review this semester."
        }
      />
      <Card>
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap rounded-md border border-gray-200 bg-white p-0.5" role="tablist" aria-label="Rollout status">
            {(can("view_internal") ? INTERNAL_STATUS_TABS : UNIVERSITY_STATUS_TABS).map((value) => (
              <button
                key={value || "all"}
                type="button"
                role="tab"
                aria-selected={status === value}
                onClick={() => setStatus(value)}
                className={`relative rounded-sm px-3 py-1 text-sm ${status === value ? "text-white" : "text-gray-600 hover:bg-gray-50"}`}
              >
                {status === value && <motion.span layoutId="rollout-status-tab" className="absolute inset-0 rounded-sm bg-blue-500" transition={{ duration: 0.25, ease: EASE_OUT }} />}
                <span className="relative">{value ? STATUS_LABELS[value] : "All"}</span>
              </button>
            ))}
          </div>
          <div className="flex flex-wrap items-center gap-3">
            {(universities.data?.length ?? 0) > 1 && (
              <Select
                aria-label="University"
                className="w-44"
                value={university}
                onChange={(event) => setUniversity(event.target.value)}
                placeholder="All universities"
                options={(universities.data ?? []).map((item) => ({ value: item.id, label: item.code }))}
              />
            )}
            <Select aria-label="Semester" className="w-40" value={term} onChange={(event) => setTerm(event.target.value)} placeholder="All semesters" options={(terms.data ?? []).map((item) => ({ value: item.id, label: item.name }))} />
            {can("manage_rollouts") && (
              <label className="flex items-center gap-1.5 text-sm text-gray-600">
                <input type="checkbox" checked={mine} onChange={(event) => setMine(event.target.checked)} /> Coordinated by me
              </label>
            )}
          </div>
        </div>
        <ErrorBanner message={rollouts.error} />
        {rollouts.loading && !rollouts.data ? (
          <Spinner />
        ) : rollouts.data?.length ? (
          <Table headers={["University", "Course", "Semester", "Status", "Waiting on", "Current version", "Coordinator", "Updated"]}>
            {rollouts.data.map((rollout, index) => (
              <motion.tr key={rollout.id} {...staggerIn(index)} className="hover:bg-gray-50">
                <Td className="font-medium">{rollout.university.code}</Td>
                <Td>
                  <div className="flex flex-wrap items-center gap-1.5">
                    <Link to={`/rollouts/${rollout.id}`} className="text-blue-600 hover:underline">
                      {rollout.course.code} · {rollout.course.title}
                    </Link>
                    {rollout.is_tentative && <Badge tone="amber">Tentative</Badge>}
                  </div>
                </Td>
                <Td>{rollout.term.name}</Td>
                <Td>
                  <StatusPill status={rollout.status} stage={rollout.content_stage} />
                </Td>
                <Td>
                  <span className="flex flex-col items-start gap-1">
                    {labelFor(meta, "WaitingOn", rollout.waiting_on)}
                    {rollout.edit_sla && can("view_internal") && <SlaPill status={rollout.edit_sla.status} />}
                  </span>
                </Td>
                <Td>
                  <VersionBadge version={rollout.current_version} />
                </Td>
                <Td>{rollout.coordinator?.full_name ?? "—"}</Td>
                <Td className="text-xs text-gray-500">{formatDateTime(rollout.updated_at)}</Td>
              </motion.tr>
            ))}
          </Table>
        ) : (
          <EmptyState>No rollouts match these filters.</EmptyState>
        )}
      </Card>
    </div>
  );
}
