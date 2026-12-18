import { useState } from "react";
import { Link } from "react-router-dom";

import { api } from "../api/client";
import type { Batch, DeliveryFeedback, Meta, Rollout, UserBrief } from "../api/types";
import { useCan, useCurrentUser } from "../auth/AuthContext";
import { Button, Card, EmptyState, ErrorBanner, Field, Input, PageHeader, Select, Spinner, Table, Td, TextArea } from "../components/ui";
import { errorMessage, useApi } from "../lib/useApi";

function FeedbackRow({
  item,
  canTriage,
  statusOptions,
  users,
  onPatched,
}: {
  item: DeliveryFeedback;
  canTriage: boolean;
  statusOptions: { value: string; label: string }[];
  users: UserBrief[];
  onPatched: () => Promise<void>;
}) {
  const [status, setStatus] = useState(item.status);
  const [ownerId, setOwnerId] = useState(item.owner?.id?.toString() ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const save = async () => {
    setBusy(true);
    setError(null);
    try {
      await api.patch(`/delivery/feedback/${item.id}/`, {
        status,
        owner_id: ownerId ? Number(ownerId) : null,
      });
      await onPatched();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const dirty = status !== item.status || ownerId !== (item.owner?.id?.toString() ?? "");

  return (
    <li className="rounded-md border border-gray-100 px-3 py-2">
      <div className="font-medium text-gray-900">
        <Link to={`/rollouts/${item.rollout.id}`} className="text-blue-600 hover:underline">
          {item.rollout.label}
        </Link>{" "}
        <span className="text-xs font-normal text-gray-500">· {item.channel_display}</span>
        <span className="ml-2 text-xs font-normal text-gray-600">{item.status_display}</span>
        {item.owner && <span className="ml-2 text-xs text-gray-500">Owner: {item.owner.full_name}</span>}
      </div>
      <p className="mt-1 text-gray-700">{item.body}</p>
      {item.zoho_ticket_url && (
        <a href={item.zoho_ticket_url} target="_blank" rel="noreferrer noopener" className="mt-1 inline-block text-xs text-blue-600 hover:underline">
          Zoho ticket
        </a>
      )}
      {canTriage && (
        <div className="mt-3 grid gap-2 border-t border-gray-100 pt-3 md:grid-cols-[1fr_1fr_auto] md:items-end">
          <Field label="Status">
            <Select aria-label="Feedback status" value={status} onChange={(e) => setStatus(e.target.value)} options={statusOptions} />
          </Field>
          <Field label="Owner (CSI)">
            <Select
              aria-label="Feedback owner"
              value={ownerId}
              onChange={(e) => setOwnerId(e.target.value)}
              placeholder="Unassigned"
              options={users.map((user) => ({ value: String(user.id), label: user.full_name }))}
            />
          </Field>
          <Button className="md:mb-0.5" busy={busy} disabled={!dirty} onClick={() => void save()}>
            Update
          </Button>
        </div>
      )}
      <ErrorBanner message={error} />
    </li>
  );
}

export function DeliveryPage() {
  const can = useCan();
  const user = useCurrentUser();
  const canLog = can("log_delivery_feedback");
  const canTriage = can("view_internal");
  const isCoordinator = user.role === "csi_member";
  const [scope, setScope] = useState<"mine" | "all">(isCoordinator ? "mine" : "all");
  const [batchId, setBatchId] = useState("");
  const [semesterNumber, setSemesterNumber] = useState("");
  const batches = useApi(() => api.get<Batch[]>("/batches/"), []);
  const rollouts = useApi(
    () =>
      api.get<Rollout[]>("/delivery/rollouts/", {
        scope: isCoordinator ? scope : undefined,
        batch: batchId || undefined,
        semester_number: semesterNumber || undefined,
      }),
    [scope, batchId, semesterNumber, isCoordinator],
  );
  const feedback = useApi(
    () =>
      api.get<DeliveryFeedback[]>("/delivery/feedback/", {
        batch: batchId || undefined,
        semester_number: semesterNumber || undefined,
      }),
    [batchId, semesterNumber],
  );
  const meta = useApi(() => api.get<Meta>("/meta/"), []);
  const users = useApi(() => (canTriage ? api.get<UserBrief[]>("/users/") : Promise.resolve([])), [canTriage]);
  const [rolloutId, setRolloutId] = useState("");
  const [channel, setChannel] = useState("in_app");
  const [body, setBody] = useState("");
  const [zohoUrl, setZohoUrl] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const selectedBatch = (batches.data ?? []).find((b) => b.id === batchId);

  const channels =
    meta.data?.enums.DeliveryFeedbackChannel?.map((c) => ({ value: c.value, label: c.label })) ?? [
      { value: "in_app", label: "In the portal" },
      { value: "zoho", label: "Zoho ticket" },
    ];
  const statusOptions =
    meta.data?.enums.DeliveryFeedbackStatus?.map((c) => ({ value: c.value, label: c.label })) ?? [
      { value: "open", label: "Open" },
      { value: "csi_reviewing", label: "CSI reviewing" },
      { value: "resolved", label: "Resolved" },
    ];

  const submit = async () => {
    if (!rolloutId) return;
    setBusy(true);
    setError(null);
    try {
      await api.post("/delivery/feedback/", {
        rollout_id: rolloutId,
        channel,
        body,
        zoho_ticket_url: zohoUrl,
      });
      setBody("");
      setZohoUrl("");
      await feedback.reload();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader title="Delivery" subtitle="Live and loading rollouts for your assigned universities, plus delivery feedback." />
      <div className="flex flex-wrap items-center gap-3">
        {isCoordinator && (
          <Select
            aria-label="University scope"
            className="w-48"
            value={scope}
            onChange={(e) => setScope(e.target.value as "mine" | "all")}
            options={[
              { value: "mine", label: "My assigned universities" },
              { value: "all", label: "All universities" },
            ]}
          />
        )}
        <Select
          aria-label="Batch"
          className="w-56"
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
            aria-label="Semester"
            className="w-44"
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
      {canLog && (
        <Card title="Log delivery feedback">
          <ErrorBanner message={error} />
          <div className="grid gap-3 md:grid-cols-2">
            <Field label="Rollout">
              <Select
                aria-label="Rollout"
                value={rolloutId}
                onChange={(e) => setRolloutId(e.target.value)}
                placeholder={rollouts.data ? "Choose rollout" : "Loading…"}
                options={(rollouts.data ?? []).map((r) => ({
                  value: r.id,
                  label: `${r.course.code} · ${r.university.code} · ${r.semester_label || r.term?.code || ""} (${r.status_display})`,
                }))}
              />
            </Field>
            <Field label="Channel">
              <Select aria-label="Channel" value={channel} onChange={(e) => setChannel(e.target.value)} options={channels} />
            </Field>
          </div>
          <Field label="Issue details">
            <TextArea value={body} onChange={(e) => setBody(e.target.value)} rows={3} />
          </Field>
          <Field label="Zoho ticket URL (optional)" hint="Paste the desk ticket when capability managers raised it outside the portal.">
            <Input type="url" value={zohoUrl} onChange={(e) => setZohoUrl(e.target.value)} placeholder="https://desk.zoho.in/…" />
          </Field>
          <Button className="mt-3" disabled={busy || !body.trim() || !rolloutId} onClick={() => void submit()}>
            Submit feedback
          </Button>
        </Card>
      )}
      <Card title="Live and loading">
        {rollouts.loading && !rollouts.data ? (
          <Spinner />
        ) : rollouts.data?.length ? (
          <Table headers={["Course", "University", "Batch & Semester", "Status", ""]}>
            {rollouts.data.map((r) => (
              <tr key={r.id} className="hover:bg-gray-50">
                <Td>{r.course.code}</Td>
                <Td>{r.university.code}</Td>
                <Td>{r.semester_label || r.term?.code || "—"}</Td>
                <Td>{r.status_display}</Td>
                <Td>
                  <Link to={`/rollouts/${r.id}`} className="text-sm text-blue-600 hover:underline">
                    Open
                  </Link>
                </Td>
              </tr>
            ))}
          </Table>
        ) : (
          <EmptyState>No rollouts in delivery scope.</EmptyState>
        )}
      </Card>
      <Card title="Feedback log">
        {feedback.loading && !feedback.data ? (
          <Spinner />
        ) : feedback.data?.length ? (
          <ul className="space-y-3 text-sm">
            {feedback.data.map((item) => (
              <FeedbackRow
                key={item.id}
                item={item}
                canTriage={canTriage}
                statusOptions={statusOptions}
                users={users.data ?? []}
                onPatched={() => feedback.reload()}
              />
            ))}
          </ul>
        ) : (
          <EmptyState>No feedback logged yet.</EmptyState>
        )}
      </Card>
    </div>
  );
}