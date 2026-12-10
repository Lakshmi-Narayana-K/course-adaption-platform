import { History, MessageSquare, Paperclip, Phone } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useState } from "react";

import { api, downloadFile, toFormData } from "../api/client";
import type { AuditLog, Communication, Contact } from "../api/types";
import { useAuth, useCan } from "../auth/AuthContext";
import { formatDateTime, formatDuration, labelFor } from "../lib/format";
import { EASE_OUT } from "../lib/motion";
import { errorMessage, useApi } from "../lib/useApi";
import { Badge, Button, Card, EmptyState, ErrorBanner, Field, Input, Modal, Select, Spinner, TextArea } from "./ui";

type Scope = { change_request: string } | { rollout: string; rollout_only: "true" };

type TimelineItem = { kind: "message"; at: string; entry: Communication } | { kind: "event"; at: string; log: AuditLog };

const EVENT_TEXT: Record<string, string> = {
  shared: "shared the course with the university",
  share_requested: "asked the CSI Head to approve sharing",
  created: "raised this request",
  updated: "updated the request",
  version_uploaded: "uploaded a new version",
  base_version_uploaded: "uploaded a base version",
  rollout_updated: "updated the rollout",
  "status_changed:approve_share": "approved sharing with the university",
  "status_changed:send_back_share": "sent the share back to the coordinator",
  "status_changed:approve": "approved the rollout",
  "status_changed:go_live": "marked the rollout live",
  "status_changed:reopened": "moved the rollout back to review",
  "status_changed:send_for_review": "sent a version for review",
  "status_changed:approve_send": "approved sending the version for review",
  "status_changed:accept": "accepted the change",
  "status_changed:request_changes": "requested more changes",
  "status_changed:reject": "rejected the request",
  "status_changed:approve_rejection": "approved the rejection",
  "status_changed:send_back": "sent it back to the coordinator",
};

/** One timeline of everything that happened: system events, comments and logged calls, emails and meetings. */
export function ActivityPanel({ scope, universityId, rolloutId }: { scope: Scope; universityId: string; rolloutId: string }) {
  const can = useCan();
  const scopeKey = JSON.stringify(scope);
  const communications = useApi(() => api.get<Communication[]>("/communications/", scope), [scopeKey]);
  const audit = useApi(() => api.get<AuditLog[]>("/audit-logs/", scope), [scopeKey]);
  const [logging, setLogging] = useState(false);

  const canLogInteraction = can("comment_internal");
  const target: Record<string, string> = "change_request" in scope ? { change_request_id: scope.change_request } : { rollout_id: scope.rollout };
  const timeline: TimelineItem[] = [
    ...(communications.data ?? []).map((entry) => ({ kind: "message" as const, at: entry.occurred_at, entry })),
    ...(audit.data ?? []).filter((log) => !log.event_type.endsWith("_posted")).map((log) => ({ kind: "event" as const, at: log.created_at, log })),
  ].sort((a, b) => a.at.localeCompare(b.at));
  const loading = (communications.loading && !communications.data) || (audit.loading && !audit.data);

  const refresh = () => {
    void communications.reload();
    void audit.reload();
  };

  return (
    <Card
      title="Activity"
      actions={
        canLogInteraction && (
          <Button variant="secondary" onClick={() => setLogging(true)}>
            <Phone className="h-4 w-4" /> Log call, email or meeting
          </Button>
        )
      }
    >
      <div className="space-y-4">
        <ErrorBanner message={communications.error ?? audit.error} />
        {loading ? (
          <Spinner />
        ) : timeline.length ? (
          <ol className="space-y-3">
            <AnimatePresence initial={false}>
              {timeline.map((item) => (item.kind === "message" ? <CommunicationItem key={item.entry.id} entry={item.entry} /> : <EventItem key={item.log.id} log={item.log} />))}
            </AnimatePresence>
          </ol>
        ) : (
          <EmptyState>Nothing has happened here yet.</EmptyState>
        )}
        {can("comment_external") && <Composer target={target} onPosted={refresh} />}
      </div>
      {logging && <InteractionModal target={target} universityId={universityId} rolloutId={rolloutId} onClose={() => setLogging(false)} onSaved={refresh} />}
    </Card>
  );
}

function EventItem({ log }: { log: AuditLog }) {
  const { meta } = useAuth();
  const statusEnum = log.entity_type === "change_request" ? "ChangeRequestStatus" : "RolloutStatus";
  return (
    <motion.li layout initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ duration: 0.2, ease: EASE_OUT }} className="flex gap-3 border-l-2 border-gray-200 pl-3 text-sm">
      <History className="mt-0.5 h-4 w-4 shrink-0 text-gray-400" />
      <div className="min-w-0">
        <div className="text-gray-800">
          <span className="font-medium">{log.actor.full_name}</span>
          {log.on_behalf_of && <span className="text-gray-500"> on behalf of {log.on_behalf_of}</span>}
          <span className="text-gray-600"> {EVENT_TEXT[log.event_type] ?? log.event_type.replace("status_changed:", "").replace(/_/g, " ")}</span>
        </div>
        {log.to_status && (
          <div className="text-xs text-gray-500">
            {log.from_status ? `${labelFor(meta, statusEnum, log.from_status)} → ` : ""}
            {labelFor(meta, statusEnum, log.to_status)}
            {log.duration_in_previous_status_sec !== null && ` · ${formatDuration(log.duration_in_previous_status_sec)} in previous status`}
          </div>
        )}
        {typeof log.after_data.reason === "string" && log.after_data.reason && <div className="text-xs text-gray-600">Reason: {log.after_data.reason}</div>}
        <div className="text-xs text-gray-400">{formatDateTime(log.created_at)}</div>
      </div>
    </motion.li>
  );
}

function CommunicationItem({ entry }: { entry: Communication }) {
  const isLog = entry.entry_type === "interaction_log";
  return (
    <motion.li
      layout
      initial={{ opacity: 0, y: -8 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0 }}
      transition={{ duration: 0.25, ease: EASE_OUT }}
      className={`rounded-md border p-3 text-sm ${isLog ? "border-indigo-200 bg-indigo-50/30" : "border-gray-200"}`}
    >
      <div className="flex flex-wrap items-center gap-2 text-xs text-gray-500">
        {isLog ? <Phone className="h-3.5 w-3.5" /> : <MessageSquare className="h-3.5 w-3.5" />}
        <span className="font-medium text-gray-800">{entry.author.full_name}</span>
        {entry.on_behalf_of && <span>on behalf of {entry.on_behalf_of}</span>}
        {isLog && <Badge tone="indigo">{entry.channel}</Badge>}
        {entry.change_request_code && <Badge>{entry.change_request_code}</Badge>}
        <span>{formatDateTime(entry.occurred_at)}</span>
      </div>
      {(entry.participants_text || entry.contacts.length > 0) && (
        <div className="mt-1 text-xs text-gray-500">
          With: {[entry.participants_text, ...entry.contacts.map((contact) => `${contact.name} (${contact.designation_display})`)].filter(Boolean).join(", ")}
        </div>
      )}
      <p className="mt-2 whitespace-pre-wrap text-gray-700">{entry.body}</p>
      {(entry.attachment_url || entry.attachment_file_url) && (
        <div className="mt-2 flex gap-3 text-xs">
          {entry.attachment_url && (
            <a href={entry.attachment_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-blue-600 hover:underline">
              <Paperclip className="h-3 w-3" /> Link
            </a>
          )}
          {entry.attachment_file_url && (
            <button
              type="button"
              onClick={() => void downloadFile(entry.attachment_file_url, entry.attachment_name || "attachment")}
              className="inline-flex items-center gap-1 text-blue-600 hover:underline"
            >
              <Paperclip className="h-3 w-3" /> {entry.attachment_name || "Attachment"}
            </button>
          )}
        </div>
      )}
    </motion.li>
  );
}

function Composer({ target, onPosted }: { target: Record<string, string>; onPosted: () => void }) {
  const [body, setBody] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const post = async () => {
    setBusy(true);
    setError(null);
    try {
      await api.post("/communications/", { ...target, body });
      setBody("");
      onPosted();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-2 border-t border-gray-100 pt-3">
      <ErrorBanner message={error} />
      <TextArea aria-label="Message" placeholder="Write a comment…" value={body} onChange={(event) => setBody(event.target.value)} />
      <div className="flex items-center justify-between">
        <span className="text-xs text-gray-500">Everyone on this rollout sees comments.</span>
        <Button busy={busy} disabled={!body.trim()} onClick={post}>
          Post
        </Button>
      </div>
    </div>
  );
}

function InteractionModal({
  target,
  universityId,
  rolloutId,
  onClose,
  onSaved,
}: {
  target: Record<string, string>;
  universityId: string;
  rolloutId: string;
  onClose: () => void;
  onSaved: () => void;
}) {
  const { meta } = useAuth();
  const contacts = useApi(() => api.get<Contact[]>("/contacts/", { university: universityId }), [universityId]);
  const [channel, setChannel] = useState("call");
  const [occurredAt, setOccurredAt] = useState(() => new Date().toISOString().slice(0, 16));
  const [participants, setParticipants] = useState("");
  const [contactIds, setContactIds] = useState<string[]>([]);
  const [body, setBody] = useState("");
  const [attachmentUrl, setAttachmentUrl] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [onBehalfOf, setOnBehalfOf] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const toggle = (id: string) => setContactIds((current) => (current.includes(id) ? current.filter((value) => value !== id) : [...current, id]));

  const save = async () => {
    setBusy(true);
    setError(null);
    try {
      await api.post(
        "/communications/",
        toFormData({
          ...target,
          rollout_id: target.rollout_id ?? rolloutId,
          entry_type: "interaction_log",
          channel,
          occurred_at: new Date(occurredAt).toISOString(),
          participants_text: participants,
          contact_ids: contactIds,
          body,
          attachment_url: attachmentUrl,
          attachment_file: file,
          on_behalf_of: onBehalfOf,
        }),
      );
      onSaved();
      onClose();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal open title="Log a call, email or meeting" onClose={onClose} wide>
      <div className="space-y-3">
        <ErrorBanner message={error} />
        <div className="grid grid-cols-2 gap-3">
          <Field label="Channel">
            <Select value={channel} onChange={(event) => setChannel(event.target.value)} options={(meta?.enums.CommunicationChannel ?? []).filter((choice) => choice.value !== "platform")} />
          </Field>
          <Field label="When">
            <Input type="datetime-local" value={occurredAt} onChange={(event) => setOccurredAt(event.target.value)} />
          </Field>
        </div>
        <Field label="University contacts">
          <div className="flex flex-wrap gap-3 rounded-md border border-gray-200 p-2">
            {(contacts.data ?? []).map((contact) => (
              <label key={contact.id} className="flex items-center gap-1.5 text-sm">
                <input type="checkbox" checked={contactIds.includes(contact.id)} onChange={() => toggle(contact.id)} />
                {contact.name} <span className="text-xs text-gray-500">({contact.designation_display})</span>
              </label>
            ))}
            {!contacts.data?.length && <span className="text-xs text-gray-400">No contacts on file.</span>}
          </div>
        </Field>
        <Field label="Other participants">
          <Input value={participants} onChange={(event) => setParticipants(event.target.value)} placeholder="Names, teams" />
        </Field>
        <Field label="Summary">
          <TextArea rows={4} value={body} onChange={(event) => setBody(event.target.value)} />
        </Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Link (email thread, minutes)">
            <Input type="url" value={attachmentUrl} onChange={(event) => setAttachmentUrl(event.target.value)} />
          </Field>
          <Field label="Attachment">
            <input type="file" aria-label="Attachment" onChange={(event) => setFile(event.target.files?.[0] ?? null)} className="text-sm" />
          </Field>
        </div>
        <Field label="On behalf of (optional)">
          <Input value={onBehalfOf} onChange={(event) => setOnBehalfOf(event.target.value)} />
        </Field>
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button busy={busy} disabled={!body.trim()} onClick={save}>
            Save interaction
          </Button>
        </div>
      </div>
    </Modal>
  );
}
