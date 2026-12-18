import { motion } from "motion/react";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import { api } from "../api/client";
import type { AttentionRow, Batch, Dashboard, Meta, RolloutStatus, SlotAttentionRow, SlotFeasibilityStatus, Term, WaitingOnCsiBreakdown } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { Heatmap } from "../components/Heatmap";
import { AreaChart } from "../components/tremor/AreaChart";
import { BarChart } from "../components/tremor/BarChart";
import { BarList } from "../components/tremor/BarList";
import { DonutChart } from "../components/tremor/DonutChart";
import { ProgressCircle } from "../components/tremor/ProgressCircle";
import { Badge, Card, EmptyState, ErrorBanner, PageHeader, Select, SlaPill, Spinner, Stat, STATUS_LABELS, StatusPill, Table, Td } from "../components/ui";
import { formatDate, formatDateTime, timeSince } from "../lib/format";
import { FadeIn, staggerIn } from "../lib/motion";
import type { AvailableChartColorsKeys } from "../lib/tremor/chartColors";
import { useApi } from "../lib/useApi";

type OpenSla = keyof Dashboard["edit_sla"];

const SLA_SLICES: { status: OpenSla; label: string; color: AvailableChartColorsKeys }[] = [
  { status: "on_track", label: "On track", color: "emerald" },
  { status: "at_risk", label: "At risk", color: "amber" },
  { status: "breached", label: "Breached", color: "red" },
];

const ROLLOUT_ORDER: RolloutStatus[] = [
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
const STATUS_COLORS: AvailableChartColorsKeys[] = [
  "gray",
  "violet",
  "amber",
  "cyan",
  "pink",
  "blue",
  "lime",
  "fuchsia",
  "indigo",
  "emerald",
];

const count = (value: number) => value.toLocaleString();

function csiBreakdownHint(breakdown: WaitingOnCsiBreakdown | undefined, data: Dashboard): string {
  if (!breakdown) {
    return `${data.open_edit_requests} edits open · ${data.rollouts_by_status.approved_by_university ?? 0} to hand over · ${data.rollouts_by_status.csi_sequence_review ?? 0} sequence reviews`;
  }
  const parts: string[] = [
    `${breakdown.edits_open} edits open`,
    `${breakdown.to_hand_over} to hand over`,
    `${breakdown.sequence_reviews} sequence reviews`,
    `${breakdown.head_changes_requested} Head changes`,
    `${breakdown.preparing} preparing`,
    `${breakdown.adaptation_requests} adaptation requests`,
    `${breakdown.course_edits_sent_back} course edits sent back`,
  ];
  return parts.join(" · ");
}

export default function DashboardPage() {
  const navigate = useNavigate();
  const { meta } = useAuth();
  const batches = useApi(() => api.get<Batch[]>("/batches/"), []);
  const terms = useApi(() => api.get<Term[]>("/terms/"), []);
  const [batchId, setBatchId] = useState("");
  const [semesterNumber, setSemesterNumber] = useState("");
  const [term, setTerm] = useState("");
  const [viewMode, setViewMode] = useState<"current" | "next">("current");
  const selectedBatch = (batches.data ?? []).find((b) => b.id === batchId);
  const { data, error, loading } = useApi(
    () =>
      api.get<Dashboard>("/dashboard/", {
        term: term || undefined,
        batch: batchId || undefined,
        semester_number: semesterNumber || undefined,
      }),
    [term, batchId, semesterNumber],
  );

  if (loading && !data) return <Spinner />;
  if (error || !data) return <ErrorBanner message={error} />;

  const statusLabels = ROLLOUT_ORDER.map((status) => STATUS_LABELS[status]);
  const byUniversity = data.by_university.map((row) =>
    Object.fromEntries([["university", row.university_code], ...ROLLOUT_ORDER.map((status, index) => [statusLabels[index], row.by_status[status] ?? 0])]),
  );
  const rolloutTotal = ROLLOUT_ORDER.reduce((sum, status) => sum + (data.rollouts_by_status[status] ?? 0), 0);
  const compliance = data.edit_sla_compliance;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Dashboard"
        subtitle="Where every course rollout stands and who it is waiting on."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Select
              aria-label="Filter by batch"
              className="w-52"
              value={batchId}
              onChange={(e) => {
                setBatchId(e.target.value);
                setSemesterNumber("");
              }}
              placeholder="All batches"
              options={(batches.data ?? []).map((b) => ({ value: b.id, label: b.display_name }))}
            />
            {selectedBatch && (
              <Select
                aria-label="Filter by semester"
                className="w-40"
                value={semesterNumber}
                onChange={(e) => setSemesterNumber(e.target.value)}
                placeholder="All semesters"
                options={selectedBatch.semesters.map((s) => ({
                  value: String(s.semester_number),
                  label: `Sem ${s.semester_number}${s.is_current ? " (Current)" : s.is_next ? " (Next)" : ""}`,
                }))}
              />
            )}
          </div>
        }
      />
      <div className="grid gap-3 md:grid-cols-4">
        <FadeIn>
          <Stat
            label="Waiting on the CSI Head"
            value={data.waiting_on.csi_head ?? 0}
            tone="indigo"
            hint="Rollouts plus course base versions and edits on the Approvals page"
          />
        </FadeIn>
        <FadeIn delay={0.05}>
          <Stat
            label="Waiting on CSI coordinators"
            value={data.waiting_on.csi_team ?? 0}
            tone="amber"
            hint={csiBreakdownHint(data.waiting_on_csi_breakdown, data)}
          />
        </FadeIn>
        <FadeIn delay={0.1}>
          <Card>
            <div className="flex items-center gap-4">
              <ProgressCircle
                aria-label="Edit SLA compliance"
                value={compliance.compliance_pct ?? 0}
                variant={compliance.compliance_pct === null ? "neutral" : compliance.compliance_pct < 80 ? "error" : "success"}
                radius={26}
                strokeWidth={6}
              >
                <span className="text-xs font-medium text-gray-900">{compliance.compliance_pct === null ? "—" : `${Math.round(compliance.compliance_pct)}%`}</span>
              </ProgressCircle>
              <div>
                <p className="text-sm text-gray-500">Edit SLA compliance</p>
                <p className="text-xs text-gray-500">
                  {compliance.met} on time · {compliance.breached} late of {compliance.completed} revisions
                </p>
              </div>
            </div>
          </Card>
        </FadeIn>
        <FadeIn delay={0.15}>
          <Stat
            label="Live rollouts"
            value={`${data.rollouts_by_status.live ?? 0} / ${rolloutTotal}`}
            tone="emerald"
            hint={`${data.rollouts_by_status.with_content_team ?? 0} with content · ${data.rollouts_by_status.with_program_ops ?? 0} with Program Ops`}
          />
        </FadeIn>
      </div>

      <FadeIn delay={0.1}>
        <Card title="Rollouts by university">
          {byUniversity.length ? (
            <BarChart
              className="h-56"
              data={byUniversity}
              index="university"
              categories={statusLabels}
              colors={STATUS_COLORS}
              type="stacked"
              allowDecimals={false}
              valueFormatter={count}
              yAxisWidth={32}
            />
          ) : (
            <EmptyState>No rollouts yet.</EmptyState>
          )}
        </Card>
      </FadeIn>

      <FadeIn delay={0.15} className="grid gap-6 lg:grid-cols-2">
        <SlaHealth summary={data.edit_sla} />
        <Card title="Rollouts by status">
          {rolloutTotal ? (
            <BarList
              data={ROLLOUT_ORDER.map((status) => ({ key: status, name: STATUS_LABELS[status], value: data.rollouts_by_status[status] ?? 0 }))}
              valueFormatter={count}
              sortOrder="none"
              onValueChange={(item) => navigate(`/rollouts?status=${item.key}`)}
            />
          ) : (
            <EmptyState>No rollouts yet.</EmptyState>
          )}
        </Card>
      </FadeIn>

      <FadeIn delay={0.18} className="grid gap-6 lg:grid-cols-2">
        <Card title="Slot feasibility (active rollouts)">
          <BarList
            data={(
              [
                { key: "overflow", name: "Exceeds available slots" },
                { key: "fits_with_buffer", name: "Fits with buffer slots" },
                { key: "fits", name: "Fits within base slots" },
                { key: "estimate_missing", name: "Slot estimate missing" },
                { key: "unconfigured", name: "Calendar or LTP not set" },
              ] as { key: SlotFeasibilityStatus; name: string }[]
            ).map((row) => ({ ...row, value: data.slot_feasibility[row.key] ?? 0 }))}
            valueFormatter={count}
            sortOrder="none"
            onValueChange={(item) => navigate(`/rollouts?slot_status=${item.key}`)}
          />
        </Card>
        <Card title="Post-approval delivery pipeline">
          <div className="divide-y divide-gray-100 text-sm">
            {data.delivery_pipeline.map((stage) => (
              <div key={stage.status} className="flex items-center justify-between gap-3 py-2.5 first:pt-0 last:pb-0">
                <div>
                  <Link
                    to={`/rollouts?status=${stage.status}`}
                    className="font-medium text-gray-900 hover:text-blue-600 hover:underline"
                  >
                    {stage.label}
                  </Link>
                  <div className="text-xs text-gray-500">
                    {stage.oldest_since ? `Oldest waiting ${timeSince(stage.oldest_since)}` : "Queue clear"}
                  </div>
                </div>
                <Badge tone={stage.count > 0 ? "indigo" : "slate"}>{stage.count}</Badge>
              </div>
            ))}
          </div>
        </Card>
      </FadeIn>

      <FadeIn delay={0.2}>
        <Card title={`University edits at risk (${data.needs_attention.length})`}>
          <AttentionTable meta={meta} rows={data.needs_attention} />
        </Card>
      </FadeIn>

      <FadeIn delay={0.22}>
        <Card title={`Slot fit bottlenecks (${data.slot_attention.length})`}>
          <SlotAttentionTable rows={data.slot_attention} />
        </Card>
      </FadeIn>

      <Card title="Weekly edit requests (last 12 weeks)" collapsible>
        <AreaChart
          className="h-56"
          data={data.weekly_trend.map((week) => ({
            week: new Date(`${week.week_start}T00:00`).toLocaleDateString("en-IN", { day: "numeric", month: "short" }),
            "Edits requested": week.requested,
            "Revisions sent back": week.returned,
            "Sent back late": week.breached,
          }))}
          index="week"
          categories={["Edits requested", "Revisions sent back", "Sent back late"]}
          colors={["blue", "emerald", "red"]}
          allowDecimals={false}
          valueFormatter={count}
          yAxisWidth={32}
        />
      </Card>

      {((data.batch_current?.length ?? 0) > 0 || (data.batch_next?.length ?? 0) > 0) && (
        <Card
          title={viewMode === "current" ? "Current semester by batch" : "Next semester readiness"}
          actions={
            <div className="flex rounded-md border border-gray-200 bg-white p-0.5 text-xs">
              <button
                type="button"
                onClick={() => setViewMode("current")}
                className={`rounded-sm px-2.5 py-1 ${viewMode === "current" ? "bg-blue-500 text-white" : "text-gray-600 hover:bg-gray-50"}`}
              >
                Current semester
              </button>
              <button
                type="button"
                onClick={() => setViewMode("next")}
                className={`rounded-sm px-2.5 py-1 ${viewMode === "next" ? "bg-blue-500 text-white" : "text-gray-600 hover:bg-gray-50"}`}
              >
                Next semester
              </button>
            </div>
          }
        >
          {viewMode === "current" ? (
            <div className="space-y-6">
              {(data.batch_current ?? []).map((group) => (
                <div key={group.batch_id} className="space-y-2">
                  <h3 className="text-sm font-semibold text-gray-800">{group.semester_label}</h3>
                  {group.cells.length > 0 ? (
                    <Heatmap
                      heatmap={{
                        term: null,
                        universities: group.universities,
                        courses: group.courses,
                        cells: group.cells.map((c) => ({ ...c, edit_rounds: 0 })),
                      }}
                    />
                  ) : (
                    <p className="text-xs text-gray-500">No rollouts raised yet for this batch-semester.</p>
                  )}
                </div>
              ))}
            </div>
          ) : (
            <div className="space-y-4">
              {(data.batch_next ?? []).map((item) => (
                <div key={item.batch_id} className="rounded-md border border-gray-200 p-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="text-sm font-semibold text-gray-900">{item.semester_label}</div>
                    <div className="flex items-center gap-2 text-xs text-gray-500">
                      <span>Starts {formatDate(item.start_date)}</span>
                      {item.within_six_weeks && <Badge tone="amber">Within 6 weeks</Badge>}
                    </div>
                  </div>
                  {item.not_raised.length > 0 ? (
                    <div className="mt-2 text-xs text-gray-700">
                      <span className="font-medium text-amber-800">
                        {item.not_raised.length} planned rollout{item.not_raised.length === 1 ? "" : "s"} not yet raised:
                      </span>{" "}
                      {item.not_raised
                        .slice(0, 8)
                        .map((nr) => `${nr.university_code} · ${nr.course_code}`)
                        .join(", ")}
                      {item.not_raised.length > 8 && ` +${item.not_raised.length - 8} more`}
                    </div>
                  ) : (
                    <p className="mt-2 text-xs text-emerald-700">All curriculum courses for next semester have been raised.</p>
                  )}
                  {item.not_approved_within_six_weeks.length > 0 && (
                    <div className="mt-2 rounded bg-rose-50 px-2.5 py-1.5 text-xs text-rose-800">
                      <span className="font-semibold">
                        6-week approval warning ({item.not_approved_within_six_weeks.length}):
                      </span>{" "}
                      {item.not_approved_within_six_weeks.map((r, i) => (
                        <span key={r.rollout_id}>
                          {i > 0 && ", "}
                          <Link to={`/rollouts/${r.rollout_id}`} className="underline">
                            {r.university_code} · {r.course_code} ({r.status_display})
                          </Link>
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </Card>
      )}

      <Card
        title={`University × Course${data.heatmap.term ? ` · ${data.heatmap.term.name}` : ""}`}
        collapsible
        actions={<Select aria-label="Heatmap semester" className="w-40" value={term} onChange={(event) => setTerm(event.target.value)} placeholder="Current semester" options={(terms.data ?? []).map((item) => ({ value: item.id, label: item.name }))} />}
      >
        <Heatmap heatmap={data.heatmap} />
      </Card>
    </div>
  );
}

export function SlaHealth({ summary }: { summary: Record<OpenSla, number> }) {
  const slices = SLA_SLICES.filter((slice) => summary[slice.status] > 0);
  const total = SLA_SLICES.reduce((sum, slice) => sum + summary[slice.status], 0);
  return (
    <Card title="Open university edit requests">
      {total ? (
        <div className="flex flex-col items-center gap-6 sm:flex-row">
          <DonutChart
            className="h-40 w-40 shrink-0"
            data={slices.map((slice) => ({ name: slice.label, value: summary[slice.status] }))}
            category="name"
            value="value"
            colors={slices.map((slice) => slice.color)}
            showLabel
            label={count(total)}
            valueFormatter={count}
          />
          <ul className="w-full space-y-2 text-sm" aria-label="SLA breakdown">
            {SLA_SLICES.map((slice) => (
              <li key={slice.status} className="flex items-center justify-between gap-3">
                <span className="flex items-center gap-2 text-gray-600">
                  <span className={`size-2.5 rounded-xs ${DOT[slice.color]}`} aria-hidden="true" />
                  {slice.label}
                </span>
                <span className="font-medium text-gray-900">{summary[slice.status]}</span>
              </li>
            ))}
          </ul>
          <p className="text-xs text-gray-500 sm:hidden">Two working days from the request until the revision is back with the university.</p>
        </div>
      ) : (
        <EmptyState>No university is waiting on edits.</EmptyState>
      )}
    </Card>
  );
}

const DOT: Partial<Record<AvailableChartColorsKeys, string>> = {
  emerald: "bg-emerald-500",
  amber: "bg-amber-500",
  red: "bg-red-500",
};

function AttentionTable({ meta, rows }: { meta: Meta | null; rows: AttentionRow[] }) {
  if (!rows.length) return <EmptyState>No edit request is at risk or breached.</EmptyState>;
  return (
    <Table headers={["University · Course", "Status", "Edit SLA", "Coordinator", "Due"]}>
      {rows.map((row, index) => (
        <motion.tr key={row.rollout_id} {...staggerIn(index)} className="hover:bg-gray-50">
          <Td>
            <Link to={`/rollouts/${row.rollout_id}`} className="font-medium text-blue-600 hover:underline">
              {row.university_code} · {row.course_code}
            </Link>
            <div className="text-xs text-gray-500">{row.term_code}</div>
          </Td>
          <Td>
            <StatusPill meta={meta} status={row.status} />
          </Td>
          <Td>
            <SlaPill status={row.sla_status} />
          </Td>
          <Td>{row.coordinator_name || "—"}</Td>
          <Td className="text-xs text-gray-500">{formatDateTime(row.sla_due_at)}</Td>
        </motion.tr>
      ))}
    </Table>
  );
}

function SlotAttentionTable({ rows }: { rows: SlotAttentionRow[] }) {
  if (!rows.length) return <EmptyState>No active rollout is over slots or using buffer.</EmptyState>;
  return (
    <Table headers={["University · Course", "Slot fit", "LTP", "Req / Avail", "Coordinator"]}>
      {rows.map((row, index) => (
        <motion.tr key={row.rollout_id} {...staggerIn(index)} className="hover:bg-gray-50">
          <Td>
            <Link to={`/rollouts/${row.rollout_id}`} className="font-medium text-blue-600 hover:underline">
              {row.university_code} · {row.course_code}
            </Link>
            <div className="text-xs text-gray-500">{row.term_code}</div>
          </Td>
          <Td>
            <Badge tone={row.slot_status === "overflow" ? "rose" : "amber"}>
              {row.slot_status === "overflow" ? "Overflow" : "Buffer"}
            </Badge>
          </Td>
          <Td className="whitespace-nowrap text-xs text-gray-700">
            {row.ltp_label}
            {row.ltp_source === "university_override" && (
              <span className="ml-1 rounded bg-blue-50 px-1 py-0.5 text-[10px] font-medium text-blue-700">
                override
              </span>
            )}
          </Td>
          <Td className="whitespace-nowrap text-xs font-medium text-gray-800">
            {row.required_slots} / {row.total_available_slots}
          </Td>
          <Td className="text-xs">{row.coordinator_name || "—"}</Td>
        </motion.tr>
      ))}
    </Table>
  );
}
