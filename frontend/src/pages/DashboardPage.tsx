import { motion } from "motion/react";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import { api } from "../api/client";
import type { AttentionRow, Dashboard, Meta, RolloutStatus, SlotAttentionRow, SlotFeasibilityStatus, Term } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { Heatmap } from "../components/Heatmap";
import { AreaChart } from "../components/tremor/AreaChart";
import { BarChart } from "../components/tremor/BarChart";
import { BarList } from "../components/tremor/BarList";
import { DonutChart } from "../components/tremor/DonutChart";
import { ProgressCircle } from "../components/tremor/ProgressCircle";
import { Badge, Card, EmptyState, ErrorBanner, PageHeader, Select, SlaPill, Spinner, Stat, STATUS_LABELS, StatusPill, Table, Td } from "../components/ui";
import { formatDateTime, timeSince } from "../lib/format";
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

export default function DashboardPage() {
  const navigate = useNavigate();
  const { meta } = useAuth();
  const terms = useApi(() => api.get<Term[]>("/terms/"), []);
  const [term, setTerm] = useState("");
  const { data, error, loading } = useApi(() => api.get<Dashboard>("/dashboard/", { term }), [term]);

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
      <PageHeader title="Dashboard" subtitle="Where every course rollout stands and who it is waiting on." />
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
            hint={`${data.open_edit_requests} edits open · ${data.rollouts_by_status.approved_by_university ?? 0} to hand over · ${data.rollouts_by_status.csi_sequence_review ?? 0} sequence reviews`}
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
