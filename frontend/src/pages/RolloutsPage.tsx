import { Download } from "lucide-react";
import { motion } from "motion/react";
import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { api } from "../api/client";
import type { Batch, ContentTeam, Rollout, RolloutStatus, SlotFeasibilityStatus, Term, University } from "../api/types";
import { useAuth, useCan } from "../auth/AuthContext";
import { VersionBadge } from "../components/VersionTimeline";
import {
  Badge,
  Button,
  Card,
  EmptyState,
  ErrorBanner,
  Input,
  PageHeader,
  Select,
  SlaPill,
  Spinner,
  STATUS_LABELS,
  StatusPill,
  StickyTable,
  StickyTd,
  StickyTdFirst,
} from "../components/ui";
import { formatDateTime, labelFor } from "../lib/format";
import { EASE_OUT, staggerIn } from "../lib/motion";
import {
  loadRolloutFilterPresets,
  saveRolloutFilterPresets,
  type RolloutFilterPreset,
} from "../lib/rolloutFilterPresets";
import { useApi } from "../lib/useApi";

const UNIVERSITY_STATUS_TABS: (RolloutStatus | "")[] = [
  "",
  "adaptation_requested",
  "awaiting_university_review",
  "university_edits_requested",
  "approved_by_university",
  "live",
  "completed",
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
  "completed",
];

const SLOT_BADGE: Record<SlotFeasibilityStatus, { tone: "emerald" | "amber" | "rose" | "slate"; label: string }> = {
  fits: { tone: "emerald", label: "Fits" },
  fits_with_buffer: { tone: "amber", label: "Buffer" },
  overflow: { tone: "rose", label: "Overflow" },
  estimate_missing: { tone: "slate", label: "Estimate missing" },
  unconfigured: { tone: "slate", label: "Not set" },
};

const SLOT_OPTIONS: { value: SlotFeasibilityStatus; label: string }[] = [
  { value: "overflow", label: "Overflow" },
  { value: "fits_with_buffer", label: "Fits with buffer" },
  { value: "fits", label: "Fits base slots" },
  { value: "estimate_missing", label: "Slot estimate missing" },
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
    "Batch",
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
        r.batch?.display_name ?? "",
        r.semester_number ? `Sem ${r.semester_number}` : (r.term?.name ?? ""),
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
  const [batchId, setBatchId] = useState("");
  const [semesterNumber, setSemesterNumber] = useState("");
  const [term, setTerm] = useState("");
  const [contentTeam, setContentTeam] = useState("");
  const [mine, setMine] = useState(false);
  const [search, setSearch] = useState("");
  const [searchDebounced, setSearchDebounced] = useState("");
  const [presets, setPresets] = useState<RolloutFilterPreset[]>(() => loadRolloutFilterPresets());
  const [presetName, setPresetName] = useState("");

  useEffect(() => {
    const handle = window.setTimeout(() => setSearchDebounced(search.trim()), 300);
    return () => window.clearTimeout(handle);
  }, [search]);

  const universities = useApi(() => api.get<University[]>("/universities/"), []);
  const batches = useApi(() => api.get<Batch[]>("/batches/"), []);
  const terms = useApi(() => api.get<Term[]>("/terms/"), []);
  const selectedBatch = (batches.data ?? []).find((b) => b.id === batchId);
  const teams = useApi(
    () => (internal ? api.get<ContentTeam[]>("/content-teams/") : Promise.resolve([])),
    [internal],
  );
  const rollouts = useApi(
    () =>
      api.get<Rollout[]>("/rollouts/", {
        university,
        batch: batchId || undefined,
        semester_number: semesterNumber || undefined,
        term,
        status,
        content_team: internal ? contentTeam : undefined,
        slot_status: internal ? slotStatus : undefined,
        coordinator: mine ? "me" : undefined,
        search: searchDebounced || undefined,
      }),
    [university, batchId, semesterNumber, term, status, contentTeam, slotStatus, mine, internal, searchDebounced],
  );

  const savePreset = () => {
    const name = presetName.trim();
    if (!name) return;
    const params: Record<string, string> = {};
    if (status) params.status = status;
    if (slotStatus) params.slot_status = slotStatus;
    if (university) params.university = university;
    if (term) params.term = term;
    if (contentTeam) params.content_team = contentTeam;
    if (mine) params.coordinator = "me";
    if (searchDebounced) params.search = searchDebounced;
    const next = [...presets.filter((item) => item.name !== name), { id: name, name, params }];
    setPresets(next);
    saveRolloutFilterPresets(next);
    setPresetName("");
  };

  const applyPreset = (preset: RolloutFilterPreset) => {
    const next = new URLSearchParams();
    if (preset.params.status) next.set("status", preset.params.status);
    if (preset.params.slot_status) next.set("slot_status", preset.params.slot_status);
    setParams(next, { replace: true });
    setUniversity(preset.params.university ?? "");
    setTerm(preset.params.term ?? "");
    setContentTeam(preset.params.content_team ?? "");
    setMine(preset.params.coordinator === "me");
    setSearch(preset.params.search ?? "");
  };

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
            <Input
              aria-label="Search rollouts"
              className="w-48"
              placeholder="Search course, uni, term…"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
            />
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
              aria-label="Batch"
              className="w-52"
              value={batchId}
              onChange={(event) => {
                setBatchId(event.target.value);
                setSemesterNumber("");
              }}
              placeholder="All batches"
              options={(batches.data ?? []).map((item) => ({ value: item.id, label: item.display_name }))}
            />
            {selectedBatch && (
              <Select
                aria-label="Batch semester"
                className="w-40"
                value={semesterNumber}
                onChange={(event) => setSemesterNumber(event.target.value)}
                placeholder="All semesters"
                options={selectedBatch.semesters.map((s) => ({
                  value: String(s.semester_number),
                  label: `Sem ${s.semester_number}${s.is_current ? " (Current)" : s.is_next ? " (Next)" : ""}`,
                }))}
              />
            )}
            <Select
              aria-label="Semester"
              className="w-40"
              value={term}
              onChange={(event) => setTerm(event.target.value)}
              placeholder="All legacy terms"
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
            {internal && (
              <div className="flex flex-wrap items-center gap-2 border-l border-gray-200 pl-3">
                {presets.map((preset) => (
                  <Button key={preset.id} variant="ghost" onClick={() => applyPreset(preset)}>
                    {preset.name}
                  </Button>
                ))}
                <Input
                  aria-label="Preset name"
                  className="w-28"
                  placeholder="Save as…"
                  value={presetName}
                  onChange={(event) => setPresetName(event.target.value)}
                />
                <Button variant="secondary" disabled={!presetName.trim()} onClick={savePreset}>
                  Save filters
                </Button>
              </div>
            )}
          </div>
        </div>
        <ErrorBanner message={rollouts.error} />
        {rollouts.loading && !rollouts.data ? (
          <Spinner />
        ) : rollouts.data?.length ? (
          internal ? (
            <>
              <motion.div className="space-y-3 md:hidden" initial={false}>
                {rollouts.data.map((rollout, index) => (
                  <motion.div key={rollout.id} {...staggerIn(index)} className="rounded-lg border border-gray-200 bg-white p-3 shadow-sm">
                    <Link to={`/rollouts/${rollout.id}`} className="font-medium text-blue-600 hover:underline">
                      {rollout.university.code} · {rollout.course.code}
                    </Link>
                    <p className="text-xs text-gray-500">
                      {rollout.course.title} · {rollout.semester_label || rollout.term?.name || rollout.term?.code || "—"}
                    </p>
                    <motion.div className="mt-2 flex flex-wrap gap-2">
                      <StatusPill meta={meta} status={rollout.status} stage={rollout.content_stage} />
                      {rollout.slot_summary && (
                        <Badge tone={SLOT_BADGE[rollout.slot_summary.status].tone}>{rollout.slot_summary.status_display}</Badge>
                      )}
                    </motion.div>
                    <p className="mt-2 text-xs text-gray-600">{labelFor(meta, "WaitingOn", rollout.waiting_on)}</p>
                  </motion.div>
                ))}
              </motion.div>
              <div className="hidden md:block">
                <StickyTable headers={["University · Course", "Status", "Waiting on", "LTP & Slots", "Resources", "Owner", "Updated"]}>
                  {rollouts.data.map((rollout, index) => {
                    const slot = rollout.slot_summary;
                    const slotStyle = slot ? SLOT_BADGE[slot.status] : null;
                    return (
                      <motion.tr key={rollout.id} {...staggerIn(index)} className="hover:bg-gray-50">
                        <StickyTdFirst>
                          <div className="flex flex-wrap items-center gap-1.5">
                            <Link to={`/rollouts/${rollout.id}`} className="font-medium text-blue-600 hover:underline">
                              {rollout.university.code} · {rollout.course.code}
                            </Link>
                            {rollout.is_tentative && <Badge tone="amber">Tentative</Badge>}
                          </div>
                          <div className="text-xs text-gray-500">
                            {rollout.course.title} · {rollout.semester_label || rollout.term?.name || rollout.term?.code || "—"}
                          </div>
                        </StickyTdFirst>
                        <StickyTd>
                          <StatusPill meta={meta} status={rollout.status} stage={rollout.content_stage} />
                        </StickyTd>
                        <StickyTd>
                          <span className="flex flex-col items-start gap-1">
                            {labelFor(meta, "WaitingOn", rollout.waiting_on)}
                            {rollout.edit_sla && <SlaPill status={rollout.edit_sla.status} />}
                          </span>
                        </StickyTd>
                        <StickyTd className="whitespace-nowrap text-xs">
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
                              {slot.ltp_label && <span className="text-gray-500">LTP {slot.ltp_label}</span>}
                            </div>
                          ) : (
                            <span className="text-gray-400">—</span>
                          )}
                        </StickyTd>
                        <StickyTd className="text-xs">
                          <VersionBadge version={rollout.current_version} />
                        </StickyTd>
                        <StickyTd className="text-xs">{rollout.coordinator?.full_name ?? "—"}</StickyTd>
                        <StickyTd className="whitespace-nowrap text-xs text-gray-500">{formatDateTime(rollout.updated_at)}</StickyTd>
                      </motion.tr>
                    );
                  })}
                </StickyTable>
              </div>
            </>
          ) : (
            <>
              <motion.div className="space-y-3 md:hidden" initial={false}>
                {rollouts.data.map((rollout, index) => (
                  <motion.div key={rollout.id} {...staggerIn(index)} className="rounded-lg border border-gray-200 bg-white p-3">
                    <Link to={`/rollouts/${rollout.id}`} className="font-medium text-blue-600">
                      {rollout.course.code} — {rollout.semester_label || rollout.term?.name || "—"}
                    </Link>
                    <div className="mt-2">
                      <StatusPill meta={meta} status={rollout.status} stage={rollout.content_stage} />
                    </div>
                  </motion.div>
                ))}
              </motion.div>
              <div className="hidden md:block">
                <StickyTable headers={["University", "Course", "Batch & Semester", "Status", "Waiting on", "Version", "Coordinator", "Updated"]}>
                  {rollouts.data.map((rollout, index) => (
                    <motion.tr key={rollout.id} {...staggerIn(index)} className="hover:bg-gray-50">
                      <StickyTdFirst className="font-medium">{rollout.university.code}</StickyTdFirst>
                      <StickyTd>
                        <Link to={`/rollouts/${rollout.id}`} className="text-blue-600 hover:underline">
                          {rollout.course.code}
                        </Link>
                      </StickyTd>
                      <StickyTd>{rollout.semester_label || rollout.term?.name || "—"}</StickyTd>
                      <StickyTd>
                        <StatusPill meta={meta} status={rollout.status} stage={rollout.content_stage} />
                      </StickyTd>
                      <StickyTd>{labelFor(meta, "WaitingOn", rollout.waiting_on)}</StickyTd>
                      <StickyTd>{rollout.current_version ? <VersionBadge version={rollout.current_version} /> : "—"}</StickyTd>
                      <StickyTd>{rollout.coordinator?.full_name ?? "—"}</StickyTd>
                      <StickyTd className="text-xs text-gray-500">{formatDateTime(rollout.updated_at)}</StickyTd>
                    </motion.tr>
                  ))}
                </StickyTable>
              </div>
            </>
          )
        ) : (
          <EmptyState>No rollouts match the current filter.</EmptyState>
        )}
      </Card>
    </div>
  );
}
