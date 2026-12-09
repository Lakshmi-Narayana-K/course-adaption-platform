import { AlertOctagon } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import { api } from "../api/client";
import type { ContentDashboard, CsiDashboard, LeadershipDashboard, Meta, RequestRow, SlaStatus, Term } from "../api/types";
import { useAuth, useCurrentUser } from "../auth/AuthContext";
import { Heatmap } from "../components/Heatmap";
import { AreaChart } from "../components/tremor/AreaChart";
import { BarChart } from "../components/tremor/BarChart";
import { BarList } from "../components/tremor/BarList";
import { DonutChart } from "../components/tremor/DonutChart";
import { ProgressCircle } from "../components/tremor/ProgressCircle";
import { Card, EmptyState, ErrorBanner, Input, PageHeader, Select, SlaPill, Spinner, Stat, StatusPill, Table, Td } from "../components/ui";
import { formatDateTime, labelFor } from "../lib/format";
import type { AvailableChartColorsKeys } from "../lib/tremor/chartColors";
import { useApi } from "../lib/useApi";

type Tab = "csi" | "content" | "leadership";

const DEFAULT_TAB: Record<string, Tab> = {
  csi_coordinator: "csi",
  content: "content",
  team_member: "content",
  leadership: "leadership",
};

const SLA_SLICES: { status: SlaStatus; label: string; color: AvailableChartColorsKeys }[] = [
  { status: "on_track", label: "On track", color: "emerald" },
  { status: "at_risk", label: "At risk", color: "amber" },
  { status: "breached", label: "Breached", color: "red" },
  { status: "paused", label: "Paused (with university)", color: "gray" },
  { status: "met", label: "Met", color: "blue" },
];

const STATUS_CHART_COLORS: AvailableChartColorsKeys[] = ["blue", "amber", "violet", "cyan", "emerald", "pink", "lime", "fuchsia", "gray"];

const count = (value: number) => value.toLocaleString();

export default function DashboardPage() {
  const user = useCurrentUser();
  const available: Tab[] = user.role === "csi_coordinator" || user.role === "leadership" ? ["csi", "content", "leadership"] : ["content", "leadership"];
  const [tab, setTab] = useState<Tab>(DEFAULT_TAB[user.role] ?? "content");

  return (
    <div>
      <PageHeader
        title="Dashboard"
        actions={
          <div className="flex rounded-md border border-gray-200 bg-white p-0.5 shadow-xs">
            {available.map((key) => (
              <button
                key={key}
                type="button"
                onClick={() => setTab(key)}
                className={`rounded-sm px-3 py-1 text-sm ${tab === key ? "bg-blue-500 text-white" : "text-gray-600 hover:bg-gray-50"}`}
              >
                {key === "csi" ? "CSI Coordinator" : key === "content" ? "Content & Teams" : "Leadership"}
              </button>
            ))}
          </div>
        }
      />
      {tab === "csi" && <CsiView />}
      {tab === "content" && <ContentView />}
      {tab === "leadership" && <LeadershipView />}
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
      {rows.map((row) => (
        <tr key={row.id} className="hover:bg-gray-50">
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
        </tr>
      ))}
    </Table>
  );
}

function statusBars(meta: Meta | null, enumName: string, counts: Record<string, number>) {
  return Object.entries(counts).map(([status, value]) => ({ key: status, name: labelFor(meta, enumName, status), value }));
}

function CsiView() {
  const { meta } = useAuth();
  const navigate = useNavigate();
  const { data, error, loading } = useApi(() => api.get<CsiDashboard>("/dashboards/csi/"), []);
  if (loading && !data) return <Spinner />;
  if (error || !data) return <ErrorBanner message={error} />;

  const statuses = [...new Set(data.open_by_university.flatMap((row) => Object.keys(row.by_status)))];
  const statusLabels = statuses.map((status) => labelFor(meta, "ChangeRequestStatus", status));
  const byUniversity = data.open_by_university.map((row) =>
    Object.fromEntries([["university", row.university_code], ...statuses.map((status, index) => [statusLabels[index], row.by_status[status] ?? 0])]),
  );
  const openTotal = data.open_by_university.reduce((sum, row) => sum + row.total, 0);

  return (
    <div className="space-y-6">
      <div className="grid gap-3 md:grid-cols-4">
        <Stat label="Open requests" value={openTotal} />
        <Stat label="Pending triage" value={data.pending_triage.length} tone="amber" />
        <Stat label="Awaiting instructor validation" value={data.awaiting_validation} tone="indigo" />
        <Stat label="In conflict review" value={data.in_conflict_review} tone={data.in_conflict_review ? "rose" : "slate"} />
      </div>
      <Card title="Open requests by university">
        {byUniversity.length ? (
          <BarChart
            className="h-56"
            data={byUniversity}
            index="university"
            categories={statusLabels}
            colors={STATUS_CHART_COLORS}
            type="stacked"
            allowDecimals={false}
            valueFormatter={count}
            yAxisWidth={32}
          />
        ) : (
          <EmptyState>No open requests.</EmptyState>
        )}
      </Card>
      <div className="grid gap-6 lg:grid-cols-2">
        <SlaHealth summary={data.sla_summary} />
        <Card title="Rollouts by status">
          {Object.keys(data.rollouts_by_status).length ? (
            <BarList data={statusBars(meta, "RolloutStatus", data.rollouts_by_status)} valueFormatter={count} onValueChange={() => navigate("/rollouts")} />
          ) : (
            <EmptyState>No rollouts yet.</EmptyState>
          )}
        </Card>
      </div>
      <Card title={`Needs attention · ${data.overdue.length} overdue · ${data.at_risk.length} at risk`}>
        <RequestTable rows={[...data.overdue, ...data.at_risk]} empty="Nothing overdue or at risk." />
      </Card>
      <Card title={`My open items (${data.my_open_items.length})`}>
        <RequestTable rows={data.my_open_items} empty="No open items assigned to you." />
      </Card>
      <Card title="Pending triage (logged, not yet routed)">
        <RequestTable rows={data.pending_triage} empty="Triage queue is empty." />
      </Card>
    </div>
  );
}

function ContentView() {
  const { data, error, loading } = useApi(() => api.get<ContentDashboard>("/dashboards/content/"), []);
  if (loading && !data) return <Spinner />;
  if (error || !data) return <ErrorBanner message={error} />;
  const total = data.queue_by_course.reduce((sum, group) => sum + group.count, 0);
  return (
    <div className="space-y-6">
      <div className="grid gap-3 md:grid-cols-3">
        <Stat label="With Content" value={total} tone="amber" />
        <Stat label="Assigned to me" value={data.assigned_to_me.length} tone="indigo" />
        <Stat label="Ready for CSI to send" value={data.ready_for_csi} tone="emerald" />
      </div>
      <div className="grid gap-6 lg:grid-cols-5">
        <Card title="Queue by course" className="lg:col-span-2">
          {data.queue_by_course.length ? (
            <BarList data={data.queue_by_course.map((group) => ({ name: group.course_code, value: group.count }))} valueFormatter={count} />
          ) : (
            <EmptyState>The content queue is empty.</EmptyState>
          )}
        </Card>
        <Card title="Assigned to me" className="lg:col-span-3">
          <RequestTable rows={data.assigned_to_me} empty="Nothing assigned to you." />
        </Card>
      </div>
      {data.queue_by_course.map((group) => (
        <Card key={group.course_code} title={`${group.course_code} · ${group.count} in queue`}>
          <RequestTable rows={group.requests} empty="" />
        </Card>
      ))}
    </div>
  );
}

function LeadershipView() {
  const { meta } = useAuth();
  const terms = useApi(() => api.get<Term[]>("/terms/"), []);
  const [term, setTerm] = useState("");
  const [stuckDays, setStuckDays] = useState("5");
  const validStuck = /^\d+$/.test(stuckDays) && Number(stuckDays) > 0 ? stuckDays : "5";
  const { data, error, loading } = useApi(() => api.get<LeadershipDashboard>("/dashboards/leadership/", { term, stuck_days: validStuck }), [term, validStuck]);
  if (loading && !data) return <Spinner />;
  if (error || !data) return <ErrorBanner message={error} />;
  const compliance = data.sla_compliance;
  const openTotal = Object.values(data.pending_by_status).reduce((sum, value) => sum + value, 0);

  return (
    <div className="space-y-6">
      <div className="grid gap-3 md:grid-cols-4">
        <Stat label="Open requests" value={openTotal} />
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
                {compliance.met} met · {compliance.breached} breached of {compliance.resolved} resolved
              </p>
            </div>
          </div>
        </Card>
        <Stat label="Stuck requests" value={data.stuck_requests.length} tone={data.stuck_requests.length ? "rose" : "slate"} />
        <Stat label="Deviating versions" value={data.deviations.length} tone="amber" />
      </div>

      <div className="grid gap-6 lg:grid-cols-5">
        <div className="lg:col-span-2">
          <SlaHealth summary={data.sla_summary} />
        </div>
        <Card title="Pending by status" className="lg:col-span-3">
          {openTotal ? <BarList data={statusBars(meta, "ChangeRequestStatus", data.pending_by_status)} valueFormatter={count} /> : <EmptyState>No open requests.</EmptyState>}
        </Card>
      </div>

      <Card title="Weekly trend (last 12 weeks)">
        <AreaChart
          className="h-56"
          data={data.weekly_trend.map((week) => ({
            week: new Date(`${week.week_start}T00:00`).toLocaleDateString("en-IN", { day: "numeric", month: "short" }),
            Created: week.created,
            Resolved: week.resolved,
            "Resolved late": week.breached,
          }))}
          index="week"
          categories={["Created", "Resolved", "Resolved late"]}
          colors={["blue", "emerald", "red"]}
          allowDecimals={false}
          valueFormatter={count}
          yAxisWidth={32}
        />
      </Card>

      <Card
        title={`University × Course heatmap${data.heatmap.term ? ` · ${data.heatmap.term.code}` : ""}`}
        actions={<Select aria-label="Heatmap term" className="w-40" value={term} onChange={(event) => setTerm(event.target.value)} placeholder="Current term" options={(terms.data ?? []).map((item) => ({ value: item.id, label: item.code }))} />}
      >
        <Heatmap heatmap={data.heatmap} />
      </Card>

      <Card title="Average turnaround by university (hours, excluding time with university)">
        {data.avg_turnaround_by_university.length ? (
          <BarChart
            className="h-56"
            data={data.avg_turnaround_by_university.map((row) => ({ university: row.university_code, "Avg hours": row.avg_turnaround_hours, Resolved: row.resolved_count }))}
            index="university"
            categories={["Avg hours"]}
            colors={["violet"]}
            valueFormatter={(value) => `${value} h`}
            showLegend={false}
            yAxisWidth={48}
          />
        ) : (
          <EmptyState>No resolved requests yet.</EmptyState>
        )}
      </Card>

      <Card
        title={
          <span className="flex items-center gap-2">
            <AlertOctagon className="size-4 text-rose-500" /> Stuck requests (no activity for {data.stuck_days}+ days)
          </span>
        }
        actions={
          <label className="flex items-center gap-2 text-xs text-gray-500">
            Days
            <Input aria-label="Stuck days" className="w-20" type="number" min="1" value={stuckDays} onChange={(event) => setStuckDays(event.target.value)} />
          </label>
        }
      >
        <RequestTable rows={data.stuck_requests} empty="No stuck requests." />
      </Card>

      <Card title="Deviations from base curriculum">
        {data.deviations.length ? (
          <Table headers={["Course", "University", "Term", "Version", "Summary"]}>
            {data.deviations.map((row) => (
              <tr key={row.version_id}>
                <Td className="font-medium">{row.course_code}</Td>
                <Td>{row.university_code}</Td>
                <Td>{row.term_code}</Td>
                <Td>{row.version_label}</Td>
                <Td className="text-xs text-gray-600">{row.deviation_summary}</Td>
              </tr>
            ))}
          </Table>
        ) : (
          <EmptyState>No deviations recorded.</EmptyState>
        )}
      </Card>
    </div>
  );
}
