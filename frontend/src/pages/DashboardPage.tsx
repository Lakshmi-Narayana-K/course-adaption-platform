import { motion } from "motion/react";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import { api } from "../api/client";
import type { Dashboard, RequestRow, RolloutStatus, SlaStatus, Term } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { Heatmap } from "../components/Heatmap";
import { AreaChart } from "../components/tremor/AreaChart";
import { BarChart } from "../components/tremor/BarChart";
import { BarList } from "../components/tremor/BarList";
import { DonutChart } from "../components/tremor/DonutChart";
import { ProgressCircle } from "../components/tremor/ProgressCircle";
import { Card, EmptyState, ErrorBanner, PageHeader, Select, SlaPill, Spinner, Stat, StatusPill, Table, Td } from "../components/ui";
import { formatDateTime, labelFor } from "../lib/format";
import { FadeIn, staggerIn } from "../lib/motion";
import type { AvailableChartColorsKeys } from "../lib/tremor/chartColors";
import { useApi } from "../lib/useApi";

const SLA_SLICES: { status: SlaStatus; label: string; color: AvailableChartColorsKeys }[] = [
  { status: "on_track", label: "On track", color: "emerald" },
  { status: "at_risk", label: "At risk", color: "amber" },
  { status: "breached", label: "Breached", color: "red" },
  { status: "paused", label: "Paused (with university)", color: "gray" },
  { status: "met", label: "Met", color: "blue" },
];

const ROLLOUT_ORDER: RolloutStatus[] = ["shared", "in_review", "approved", "live"];
const REQUEST_STATUS_COLORS: AvailableChartColorsKeys[] = ["amber", "cyan"];

const count = (value: number) => value.toLocaleString();

export default function DashboardPage() {
  const { meta } = useAuth();
  const navigate = useNavigate();
  const terms = useApi(() => api.get<Term[]>("/terms/"), []);
  const [term, setTerm] = useState("");
  const { data, error, loading } = useApi(() => api.get<Dashboard>("/dashboard/", { term }), [term]);

  if (loading && !data) return <Spinner />;
  if (error || !data) return <ErrorBanner message={error} />;

  const statuses = ["open", "sent_for_review"] as const;
  const statusLabels = statuses.map((status) => labelFor(meta, "ChangeRequestStatus", status));
  const byUniversity = data.open_by_university.map((row) =>
    Object.fromEntries([["university", row.university_code], ...statuses.map((status, index) => [statusLabels[index], row.by_status[status] ?? 0])]),
  );
  const rolloutTotal = ROLLOUT_ORDER.reduce((sum, status) => sum + (data.rollouts_by_status[status] ?? 0), 0);
  const compliance = data.sla_compliance;

  return (
    <div className="space-y-6">
      <PageHeader title="Dashboard" subtitle="Where every course rollout and change request stands right now." />
      <div className="grid gap-3 md:grid-cols-4">
        <FadeIn>
          <Stat label="Open requests" value={data.open_requests} hint="Raised and not yet resolved or rejected" />
        </FadeIn>
        <FadeIn delay={0.05}>
          <Stat label="Waiting on university" value={data.waiting_on_university} tone="indigo" hint="Sent for review; SLA paused" />
        </FadeIn>
        <FadeIn delay={0.1}>
          <Card>
            <div className="flex items-center gap-4">
              <ProgressCircle
                aria-label="SLA compliance"
                value={compliance.compliance_pct ?? 0}
                variant={compliance.compliance_pct === null ? "neutral" : compliance.compliance_pct < 80 ? "error" : "success"}
                radius={26}
                strokeWidth={6}
              >
                <span className="text-xs font-medium text-gray-900">{compliance.compliance_pct === null ? "—" : `${Math.round(compliance.compliance_pct)}%`}</span>
              </ProgressCircle>
              <div>
                <p className="text-sm text-gray-500">SLA compliance</p>
                <p className="text-xs text-gray-500">
                  {compliance.met} met · {compliance.breached} late of {compliance.resolved} resolved
                </p>
              </div>
            </div>
          </Card>
        </FadeIn>
        <FadeIn delay={0.15}>
          <Stat label="Live rollouts" value={`${data.rollouts_by_status.live ?? 0} / ${rolloutTotal}`} tone="emerald" hint="Approved and running this term" />
        </FadeIn>
      </div>

      <FadeIn delay={0.1}>
        <Card title="Open requests by university">
          {byUniversity.length ? (
            <BarChart
              className="h-56"
              data={byUniversity}
              index="university"
              categories={statusLabels}
              colors={REQUEST_STATUS_COLORS}
              type="stacked"
              allowDecimals={false}
              valueFormatter={count}
              yAxisWidth={32}
            />
          ) : (
            <EmptyState>No open requests.</EmptyState>
          )}
        </Card>
      </FadeIn>

      <FadeIn delay={0.15} className="grid gap-6 lg:grid-cols-2">
        <SlaHealth summary={data.sla_summary} />
        <Card title="Rollouts by status">
          {rolloutTotal ? (
            <BarList
              data={ROLLOUT_ORDER.map((status) => ({ key: status, name: labelFor(meta, "RolloutStatus", status), value: data.rollouts_by_status[status] ?? 0 }))}
              valueFormatter={count}
              sortOrder="none"
              onValueChange={(item) => navigate(`/rollouts?status=${item.key}`)}
            />
          ) : (
            <EmptyState>No rollouts yet.</EmptyState>
          )}
        </Card>
      </FadeIn>

      <FadeIn delay={0.2}>
        <Card title={`Needs attention (${data.needs_attention.length})`}>
          <RequestTable rows={data.needs_attention} empty="Nothing breached or at risk." />
        </Card>
      </FadeIn>

      <Card title="Weekly trend (last 12 weeks)" collapsible>
        <AreaChart
          className="h-56"
          data={data.weekly_trend.map((week) => ({
            week: new Date(`${week.week_start}T00:00`).toLocaleDateString("en-IN", { day: "numeric", month: "short" }),
            Raised: week.created,
            Resolved: week.resolved,
            "Resolved late": week.breached,
          }))}
          index="week"
          categories={["Raised", "Resolved", "Resolved late"]}
          colors={["blue", "emerald", "red"]}
          allowDecimals={false}
          valueFormatter={count}
          yAxisWidth={32}
        />
      </Card>

      <Card
        title={`University × Course${data.heatmap.term ? ` · ${data.heatmap.term.code}` : ""}`}
        collapsible
        actions={<Select aria-label="Heatmap term" className="w-40" value={term} onChange={(event) => setTerm(event.target.value)} placeholder="Current term" options={(terms.data ?? []).map((item) => ({ value: item.id, label: item.code }))} />}
      >
        <Heatmap heatmap={data.heatmap} />
      </Card>
    </div>
  );
}

export function SlaHealth({ summary }: { summary: Record<SlaStatus, number> }) {
  const slices = SLA_SLICES.filter((slice) => summary[slice.status] > 0);
  const total = SLA_SLICES.reduce((sum, slice) => sum + summary[slice.status], 0);
  return (
    <Card title="SLA health">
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
        </div>
      ) : (
        <EmptyState>No requests to measure yet.</EmptyState>
      )}
    </Card>
  );
}

const DOT: Partial<Record<AvailableChartColorsKeys, string>> = {
  emerald: "bg-emerald-500",
  amber: "bg-amber-500",
  red: "bg-red-500",
  gray: "bg-gray-500",
  blue: "bg-blue-500",
};

function RequestTable({ rows, empty }: { rows: RequestRow[]; empty: string }) {
  const { meta } = useAuth();
  if (!rows.length) return <EmptyState>{empty}</EmptyState>;
  return (
    <Table headers={["Ref", "University · Course", "Status", "SLA", "Owner", "Due"]}>
      {rows.map((row, index) => (
        <motion.tr key={row.id} {...staggerIn(index)} className="hover:bg-gray-50">
          <Td>
            <Link to={`/requests/${row.id}`} className="font-medium text-blue-600 hover:underline">
              {row.reference_code}
            </Link>
          </Td>
          <Td>
            {row.university_code} · {row.course_code} · {row.term_code}
          </Td>
          <Td>
            <StatusPill status={row.status} label={labelFor(meta, "ChangeRequestStatus", row.status)} />
          </Td>
          <Td>
            <SlaPill status={row.sla_status} />
          </Td>
          <Td>{row.owner_name || "—"}</Td>
          <Td className="text-xs text-gray-500">{formatDateTime(row.sla_due_at)}</Td>
        </motion.tr>
      ))}
    </Table>
  );
}
