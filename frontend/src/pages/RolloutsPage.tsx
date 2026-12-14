import { Download, ExternalLink } from "lucide-react";
import { motion } from "motion/react";
import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { api } from "../api/client";
import type { ContentTeam, Rollout, RolloutStatus, SlotFeasibilityStatus, Term, University } from "../api/types";
import { useAuth, useCan } from "../auth/AuthContext";
import { VersionBadge } from "../components/VersionTimeline";
import {
  Badge,
  Button,
  Card,
  EmptyState,
  ErrorBanner,
  PageHeader,
  Select,
  SlaPill,
  Spinner,
  STATUS_LABELS,
  StatusPill,
  Table,
  Td,
} from "../components/ui";
import { formatDateTime, labelFor } from "../lib/format";
import { EASE_OUT, staggerIn } from "../lib/motion";
import { useApi } from "../lib/useApi";

const UNIVERSITY_STATUS_TABS: (RolloutStatus | "")[] = [
  "",
  "adaptation_requested",
  "awaiting_university_review",
  "university_edits_requested",
  "approved_by_university",
  "live",
];
const INTERNAL_STATUS_TABS: (RolloutStatus | "")[] = [
  "",
  "adaptation_requested",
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

const SLOT_BADGE: Record<SlotFeasibilityStatus, { tone: "emerald" | "amber" | "rose" | "slate"; label: string }> = {
  fits: { tone: "emerald", label: "Fits" },
  fits_with_buffer: { tone: "amber", label: "Buffer" },
  overflow: { tone: "rose", label: "Overflow" },
  unconfigured: { tone: "slate", label: "Not set" },
};

const SLOT_OPTIONS: { value: SlotFeasibilityStatus; label: string }[] = [
  { value: "overflow", label: "Overflow" },
  { value: "fits_with_buffer", label: "Fits with buffer" },
  { value: "fits", label: "Fits base slots" },
  { value: "unconfigured", label: "Calendar / LTP not set" },
];

function csvCell(value: string | number | null | undefined): string {
  const text = value === null || value === undefined ? "" : String(value);
  return `"${text.replace(/"/g, '""')}"`;
}

function downloadRolloutsCsv(rows: Rollout[]) {
  const headers = [
    "University",
    "Course",
    "Course Title",
    "Semester",
    "Status",
    "Waiting On",
    "Version",
    "LTP",
    "LTP Source",
    "Slot Status",
    "Slots Required",
    "Slots Available",
    "Content Team",
    "Coordinator",
    "Approval Link",
    "learning.ccbp Link",
    "Prod Sequence Link",
    "TeachOS Reference",
    "Updated",
  ];
  const lines = [
    headers.map(csvCell).join(","),
    ...rows.map((r) =>
      [
        r.university.code,
        r.course.code,
        r.course.title,
        r.term.name,
        r.status_display,
        r.waiting_on,
        r.current_version.label,
        r.slot_summary?.ltp_label ?? "",
        r.slot_summary?.ltp_source ?? "",
        r.slot_summary?.status_display ?? "",
        r.slot_summary?.required_slots ?? "",
        r.slot_summary?.total_available_slots ?? "",
        r.content_team?.name ?? "",
        r.coordinator?.full_name ?? "",
        r.approval_reference_url ?? "",
        r.learning_portal_url ?? "",
        r.prod_sequence_url ?? "",
        r.teachos_reference ?? "",
        r.updated_at,
      ]
        .map(csvCell)
        .join(","),
    ),
  ];
  const blob = new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = `course-rollouts-${new Date().toISOString().slice(0, 10)}.csv`;
  anchor.click();
  URL.revokeObjectURL(url);
}

export function RolloutsPage() {
  const { meta } = useAuth();
  const can = useCan();
  const internal = can("view_internal");
  const [params, setParams] = useSearchParams();
  const status = params.get("status") ?? "";
  const slotStatus = params.get("slot_status") ?? "";
  const [university, setUniversity] = useState("");
  const [term, setTerm] = useState("");
  const [contentTeam, setContentTeam] = useState("");
  const [mine, setMine] = useState(false);

  const universities = useApi(() => api.get<University[]>("/universities/"), []);
  const terms = useApi(() => api.get<Term[]>("/terms/"), []);
  const teams = useApi(
    () => (internal ? api.get<ContentTeam[]>("/content-teams/") : Promise.resolve([])),
    [internal],
  );
  const rollouts = useApi(
    () =>
      api.get<Rollout[]>("/rollouts/", {
        university,
        term,
        status,
        content_team: internal ? contentTeam : undefined,
        slot_status: internal ? slotStatus : undefined,
        coordinator: mine ? "me" : undefined,
      }),
    [university, term, status, contentTeam, slotStatus, mine, internal],
  );

  const updateParam = (key: string, value: string) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    setParams(next, { replace: true });
  };

  return (
    <div>
      <PageHeader
        title="Rollouts"
        subtitle={
          internal
            ? "Single-place view of every university × course rollout, LTP & slot fit, team ownership, and external resource links."
            : "Courses CSI has sent you for review this semester."
        }
        actions={
          internal && rollouts.data && rollouts.data.length > 0 ? (
            <Button variant="secondary" onClick={() => downloadRolloutsCsv(rollouts.data!)}>
              <Download className="h-4 w-4" /> Export CSV
            </Button>
          ) : undefined
        }
      />
      <Card>
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap rounded-md border border-gray-200 bg-white p-0.5" role="tablist" aria-label="Rollout status">
            {(internal ? INTERNAL_STATUS_TABS : UNIVERSITY_STATUS_TABS).map((value) => (
              <button
                key={value || "all"}
                type="button"
                role="tab"
                aria-selected={status === value}
                onClick={() => updateParam("status", value)}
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
                className="w-40"
                value={university}
                onChange={(event) => setUniversity(event.target.value)}
                placeholder="All universities"
                options={(universities.data ?? []).map((item) => ({ value: item.id, label: item.code }))}
              />
            )}
            <Select
              aria-label="Semester"
              className="w-40"
              value={term}
              onChange={(event) => setTerm(event.target.value)}
              placeholder="All semesters"
              options={(terms.data ?? []).map((item) => ({ value: item.id, label: item.name }))}
            />
            {internal && (
              <>
                <Select
                  aria-label="Slot fit"
                  className="w-44"
                  value={slotStatus}
                  onChange={(event) => updateParam("slot_status", event.target.value)}
                  placeholder="All slot states"
                  options={SLOT_OPTIONS}
                />
                {(teams.data?.length ?? 0) > 0 && (
                  <Select
                    aria-label="Content team"
                    className="w-44"
                    value={contentTeam}
                    onChange={(event) => setContentTeam(event.target.value)}
                    placeholder="All content teams"
                    options={(teams.data ?? []).map((item) => ({ value: item.id, label: item.name }))}
                  />
                )}
              </>
            )}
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
          internal ? (
            <Table headers={["University · Course", "Status", "Waiting on", "LTP & Slots", "Resources", "Owner", "Updated"]}>
              {rollouts.data.map((rollout, index) => {
                const slot = rollout.slot_summary;
                const slotStyle = slot ? SLOT_BADGE[slot.status] : null;
                return (
                  <motion.tr key={rollout.id} {...staggerIn(index)} className="hover:bg-gray-50">
                    <Td>
                      <div className="flex flex-wrap items-center gap-1.5">
                        <Link to={`/rollouts/${rollout.id}`} className="font-medium text-blue-600 hover:underline">
                          {rollout.university.code} · {rollout.course.code}
                        </Link>
                        {rollout.is_tentative && <Badge tone="amber">Tentative</Badge>}
                      </div>
                      <div className="text-xs text-gray-500">
                        {rollout.course.title} · {rollout.term.code}
                      </div>
                    </Td>
                    <Td>
                      <StatusPill status={rollout.status} stage={rollout.content_stage} />
                    </Td>
                    <Td>
                      <span className="flex flex-col items-start gap-1">
                        {labelFor(meta, "WaitingOn", rollout.waiting_on)}
                        {rollout.edit_sla && <SlaPill status={rollout.edit_sla.status} />}
                      </span>
                    </Td>
                    <Td className="whitespace-nowrap text-xs">
                      {slot ? (
                        <div className="flex flex-col items-start gap-1">
                          <div className="flex items-center gap-1.5">
                            {slotStyle && <Badge tone={slotStyle.tone}>{slotStyle.label}</Badge>}
                            {slot.required_slots !== null && slot.total_available_slots !== null && (
                              <span className="font-medium text-gray-700">
                                {slot.required_slots}/{slot.total_available_slots}
                              </span>
                            )}
                          </div>
                          {slot.ltp_label && (
                            <span className="text-gray-500">
                              LTP {slot.ltp_label}
                              {slot.ltp_source === "university_override" && (
                                <span className="ml-1 rounded bg-blue-50 px-1 py-0.5 text-[10px] font-medium text-blue-700">
                                  override
                                </span>
                              )}
                            </span>
                          )}
                        </div>
                      ) : (
                        <span className="text-gray-400">—</span>
                      )}
                    </Td>
                    <Td className="text-xs">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <VersionBadge version={rollout.current_version} />
                        {rollout.approval_reference_url && (
                          <ResourceLink href={rollout.approval_reference_url} label="Approval" />
                        )}
                        {rollout.learning_portal_url && (
                          <ResourceLink href={rollout.learning_portal_url} label="learning.ccbp" />
                        )}
                        {rollout.prod_sequence_url && (
                          <ResourceLink href={rollout.prod_sequence_url} label="Prod Seq" />
                        )}
                        {rollout.teachos_reference && (
                          <span className="rounded bg-emerald-50 px-1.5 py-0.5 font-mono text-[11px] text-emerald-700">
                            {rollout.teachos_reference}
                          </span>
                        )}
                      </div>
                    </Td>
                    <Td className="text-xs">
                      <div className="text-gray-800">{rollout.coordinator?.full_name ?? "—"}</div>
                      {rollout.content_team && <div className="text-gray-500">{rollout.content_team.name}</div>}
                    </Td>
                    <Td className="whitespace-nowrap text-xs text-gray-500">{formatDateTime(rollout.updated_at)}</Td>
                  </motion.tr>
                );
              })}
            </Table>
          ) : (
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
                  <Td>{labelFor(meta, "WaitingOn", rollout.waiting_on)}</Td>
                  <Td>
                    {rollout.current_version ? (
                      <VersionBadge version={rollout.current_version} />
                    ) : (
                      <span className="text-gray-400">—</span>
                    )}
                  </Td>
                  <Td>{rollout.coordinator?.full_name ?? "—"}</Td>
                  <Td className="text-xs text-gray-500">{formatDateTime(rollout.updated_at)}</Td>
                </motion.tr>
              ))}
            </Table>
          )
        ) : (
          <EmptyState>No rollouts match the current filter.</EmptyState>
        )}
      </Card>
    </div>
  );
}

function ResourceLink({ href, label }: { href: string; label: string }) {
  return (
    <a
      href={href}
      target="_blank"
      rel="noreferrer noopener"
      className="inline-flex items-center gap-0.5 rounded bg-gray-100 px-1.5 py-0.5 font-medium text-blue-700 hover:bg-blue-50"
    >
      {label} <ExternalLink className="size-3" />
    </a>
  );
}
