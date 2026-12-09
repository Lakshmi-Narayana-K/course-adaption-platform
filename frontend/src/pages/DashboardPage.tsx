import { AlertOctagon } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";

import { api } from "../api/client";
import type { ContentDashboard, CsiDashboard, LeadershipDashboard, RequestRow, SlaStatus, Term } from "../api/types";
import { useAuth, useCurrentUser } from "../auth/AuthContext";
import { Heatmap } from "../components/Heatmap";
import { Card, EmptyState, ErrorBanner, Input, PageHeader, Select, SlaPill, Spinner, Stat, StatusPill, Table, Td } from "../components/ui";
import { formatDateTime, labelFor } from "../lib/format";
import { useApi } from "../lib/useApi";

type Tab = "csi" | "content" | "leadership";

const DEFAULT_TAB: Record<string, Tab> = {
  csi_coordinator: "csi",
  content: "content",
  team_member: "content",
  leadership: "leadership",
};

export function DashboardPage() {
  const user = useCurrentUser();
  const available: Tab[] = user.role === "csi_coordinator" || user.role === "leadership" ? ["csi", "content", "leadership"] : ["content", "leadership"];
  const [tab, setTab] = useState<Tab>(DEFAULT_TAB[user.role] ?? "content");

  return (
    <div>
      <PageHeader
        title="Dashboard"
        actions={
          <div className="flex rounded-md border border-slate-200 bg-white p-0.5">
            {available.map((key) => (
              <button
                key={key}
                type="button"
                onClick={() => setTab(key)}
                className={`rounded px-3 py-1 text-sm ${tab === key ? "bg-indigo-600 text-white" : "text-slate-600 hover:bg-slate-50"}`}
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

function SlaSummary({ summary }: { summary: Record<SlaStatus, number> }) {
  return (
    <div className="grid gap-3 md:grid-cols-5">
      <Stat label="On track" value={summary.on_track} tone="emerald" />
      <Stat label="At risk" value={summary.at_risk} tone="amber" />
      <Stat label="Breached" value={summary.breached} tone="rose" />
      <Stat label="Paused (with university)" value={summary.paused} />
      <Stat label="Met" value={summary.met} tone="indigo" />
    </div>
  );
}

function RequestTable({ rows, empty }: { rows: RequestRow[]; empty: string }) {
  const { meta } = useAuth();
  if (!rows.length) return <EmptyState>{empty}</EmptyState>;
  return (
    <Table headers={["Ref", "University · Course", "Status", "SLA", "Owner", "Due"]}>
      {rows.map((row) => (
        <tr key={row.id} className="hover:bg-slate-50">
          <Td>
            <Link to={`/requests/${row.id}`} className="font-medium text-indigo-600 hover:underline">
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
          <Td className="text-xs text-slate-500">{formatDateTime(row.sla_due_at)}</Td>
        </tr>
      ))}
    </Table>
  );
}

function CsiView() {
  const { meta } = useAuth();
  const { data, error, loading } = useApi(() => api.get<CsiDashboard>("/dashboards/csi/"), []);
  if (loading && !data) return <Spinner />;
  if (error || !data) return <ErrorBanner message={error} />;
  return (
    <div className="space-y-6">
      <SlaSummary summary={data.sla_summary} />
      <div className="grid gap-3 md:grid-cols-3">
        <Stat label="Pending triage" value={data.pending_triage.length} tone="amber" />
        <Stat label="Awaiting instructor validation" value={data.awaiting_validation} tone="indigo" />
        <Stat label="In conflict review" value={data.in_conflict_review} tone={data.in_conflict_review ? "rose" : "slate"} />
      </div>
      <div className="grid gap-6 lg:grid-cols-2">
        <Card title={`Overdue (${data.overdue.length})`}>
          <RequestTable rows={data.overdue} empty="Nothing overdue." />
        </Card>
        <Card title={`At risk (${data.at_risk.length})`}>
          <RequestTable rows={data.at_risk} empty="Nothing at risk." />
        </Card>
      </div>
      <Card title={`My open items (${data.my_open_items.length})`}>
        <RequestTable rows={data.my_open_items} empty="No open items assigned to you." />
      </Card>
      <Card title="Pending triage (logged, not yet routed)">
        <RequestTable rows={data.pending_triage} empty="Triage queue is empty." />
      </Card>
      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Open requests by university">
          {data.open_by_university.length ? (
            <Table headers={["University", "Open", "Breakdown"]}>
              {data.open_by_university.map((row) => (
                <tr key={row.university_code}>
                  <Td className="font-medium">{row.university_code}</Td>
                  <Td>{row.total}</Td>
                  <Td>
                    <div className="flex flex-wrap gap-1">
                      {Object.entries(row.by_status).map(([status, count]) => (
                        <StatusPill key={status} status={status} label={`${labelFor(meta, "ChangeRequestStatus", status)}: ${count}`} />
                      ))}
                    </div>
                  </Td>
                </tr>
              ))}
            </Table>
          ) : (
            <EmptyState>No open requests.</EmptyState>
          )}
        </Card>
        <Card title="Rollouts by status">
          <div className="flex flex-wrap gap-2">
            {Object.entries(data.rollouts_by_status).map(([status, count]) => (
              <Link key={status} to={`/rollouts`}>
                <StatusPill status={status} label={`${labelFor(meta, "RolloutStatus", status)}: ${count}`} />
              </Link>
            ))}
          </div>
        </Card>
      </div>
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
      <Card title="Assigned to me">
        <RequestTable rows={data.assigned_to_me} empty="Nothing assigned to you." />
      </Card>
      {data.queue_by_course.length ? (
        data.queue_by_course.map((group) => (
          <Card key={group.course_code} title={`${group.course_code} · ${group.count} in queue`}>
            <RequestTable rows={group.requests} empty="" />
          </Card>
        ))
      ) : (
        <Card>
          <EmptyState>The content queue is empty.</EmptyState>
        </Card>
      )}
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

  return (
    <div className="space-y-6">
      <div className="grid gap-3 md:grid-cols-4">
        <Stat label="Open requests" value={Object.values(data.pending_by_status).reduce((sum, value) => sum + value, 0)} />
        <Stat label="SLA compliance (resolved)" value={compliance.compliance_pct === null ? "—" : `${compliance.compliance_pct}%`} tone={compliance.compliance_pct !== null && compliance.compliance_pct < 80 ? "rose" : "emerald"} />
        <Stat label="Stuck requests" value={data.stuck_requests.length} tone={data.stuck_requests.length ? "rose" : "slate"} />
        <Stat label="Deviating versions" value={data.deviations.length} tone="amber" />
      </div>
      <SlaSummary summary={data.sla_summary} />

      <Card
        title={`University × Course heatmap${data.heatmap.term ? ` · ${data.heatmap.term.code}` : ""}`}
        actions={<Select aria-label="Heatmap term" className="w-40" value={term} onChange={(event) => setTerm(event.target.value)} placeholder="Latest term" options={(terms.data ?? []).map((item) => ({ value: item.id, label: item.code }))} />}
      >
        <Heatmap heatmap={data.heatmap} />
      </Card>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Pending by status">
          {Object.keys(data.pending_by_status).length ? (
            <div className="space-y-2">
              {Object.entries(data.pending_by_status).map(([status, count]) => {
                const max = Math.max(...Object.values(data.pending_by_status));
                return (
                  <div key={status} className="flex items-center gap-3 text-sm">
                    <span className="w-44 shrink-0 text-slate-600">{labelFor(meta, "ChangeRequestStatus", status)}</span>
                    <div className="h-3 flex-1 rounded bg-slate-100">
                      <div className="h-3 rounded bg-indigo-500" style={{ width: `${(count / max) * 100}%` }} />
                    </div>
                    <span className="w-6 text-right font-medium">{count}</span>
                  </div>
                );
              })}
            </div>
          ) : (
            <EmptyState>No open requests.</EmptyState>
          )}
        </Card>
        <Card title="Average turnaround (resolved, excluding time with university)">
          {data.avg_turnaround_by_university.length ? (
            <Table headers={["University", "Resolved", "Avg hours"]}>
              {data.avg_turnaround_by_university.map((row) => (
                <tr key={row.university_code}>
                  <Td className="font-medium">{row.university_code}</Td>
                  <Td>{row.resolved_count}</Td>
                  <Td>{row.avg_turnaround_hours}</Td>
                </tr>
              ))}
            </Table>
          ) : (
            <EmptyState>No resolved requests yet.</EmptyState>
          )}
        </Card>
      </div>

      <Card
        title={
          <span className="flex items-center gap-2">
            <AlertOctagon className="h-4 w-4 text-rose-500" /> Stuck requests (no activity for {data.stuck_days}+ days)
          </span>
        }
        actions={
          <label className="flex items-center gap-2 text-xs text-slate-500">
            Days
            <Input aria-label="Stuck days" className="w-16" type="number" min="1" value={stuckDays} onChange={(event) => setStuckDays(event.target.value)} />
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
                <Td className="text-xs text-slate-600">{row.deviation_summary}</Td>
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
