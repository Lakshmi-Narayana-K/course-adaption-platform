import { useState } from "react";
import { Link } from "react-router-dom";

import { api } from "../api/client";
import type { DeliveryFeedback, Meta, Rollout } from "../api/types";
import { useCan } from "../auth/AuthContext";
import { Button, Card, EmptyState, ErrorBanner, Field, Input, PageHeader, Select, Spinner, Table, Td, TextArea } from "../components/ui";
import { errorMessage, useApi } from "../lib/useApi";

export function DeliveryPage() {
  const can = useCan();
  const canLog = can("log_delivery_feedback");
  const rollouts = useApi(() => api.get<Rollout[]>("/delivery/rollouts/"), []);
  const feedback = useApi(() => api.get<DeliveryFeedback[]>("/delivery/feedback/"), []);
  const meta = useApi(() => api.get<Meta>("/meta/"), []);
  const [rolloutId, setRolloutId] = useState("");
  const [channel, setChannel] = useState("in_app");
  const [body, setBody] = useState("");
  const [zohoUrl, setZohoUrl] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const channels =
    meta.data?.enums.DeliveryFeedbackChannel?.map((c) => ({ value: c.value, label: c.label })) ?? [
      { value: "in_app", label: "In the portal" },
      { value: "zoho", label: "Zoho ticket" },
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
                  label: `${r.course.code} · ${r.university.code} · ${r.term.code} (${r.status_display})`,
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
      <Card title="Live rollouts">
        {rollouts.loading && !rollouts.data ? (
          <Spinner />
        ) : rollouts.data?.length ? (
          <Table headers={["Course", "University", "Term", "Status", ""]}>
            {rollouts.data.map((r) => (
              <tr key={r.id} className="hover:bg-gray-50">
                <Td>{r.course.code}</Td>
                <Td>{r.university.code}</Td>
                <Td>{r.term.code}</Td>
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
              <li key={item.id} className="rounded-md border border-gray-100 px-3 py-2">
                <div className="font-medium text-gray-900">
                  {item.rollout.label}{" "}
                  <span className="text-xs font-normal text-gray-500">· {item.channel_display}</span>
                </div>
                <p className="mt-1 text-gray-700">{item.body}</p>
                {item.zoho_ticket_url && (
                  <a href={item.zoho_ticket_url} target="_blank" rel="noreferrer noopener" className="mt-1 inline-block text-xs text-blue-600 hover:underline">
                    Zoho ticket
                  </a>
                )}
              </li>
            ))}
          </ul>
        ) : (
          <EmptyState>No feedback logged yet.</EmptyState>
        )}
      </Card>
    </div>
  );
}