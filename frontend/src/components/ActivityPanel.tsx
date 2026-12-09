import { History, Lock, MessageSquare, Paperclip, Phone } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useState } from "react";

import { api, downloadFile, toFormData } from "../api/client";
import type { AuditLog, Communication, Contact } from "../api/types";
import { useAuth, useCan } from "../auth/AuthContext";
import { formatDateTime, formatDuration, labelFor } from "../lib/format";
import { EASE_OUT, staggerIn } from "../lib/motion";
import { errorMessage, useApi } from "../lib/useApi";
import { Badge, Button, Card, EmptyState, ErrorBanner, Field, Input, Modal, Select, Spinner, TextArea } from "./ui";

type Scope = { change_request: string } | { rollout: string; rollout_only: "true" };

/** Unified timeline: platform comments, logged offline interactions, and the audit trail. */
export function ActivityPanel({ scope, universityId, rolloutId }: { scope: Scope; universityId: string; rolloutId: string }) {
  const { meta } = useAuth();
  const can = useCan();
  const [tab, setTab] = useState<"messages" | "audit">("messages");
  const scopeKey = JSON.stringify(scope);
  const communications = useApi(() => api.get<Communication[]>("/communications/", scope), [scopeKey]);
  const audit = useApi(() => api.get<AuditLog[]>("/audit-logs/", scope), [scopeKey]);
  const [logging, setLogging] = useState(false);

  const canComment = can("comment_external") || can("comment_internal");
  const canLogInteraction = can("comment_internal");
  const target: Record<string, string> = "change_request" in scope ? { change_request_id: scope.change_request } : { rollout_id: scope.rollout };

  const refresh = () => {
    void communications.reload();
    void audit.reload();
  };

  return (
    <Card
      title={
        <div className="flex gap-1">
          {(["messages", "audit"] as const).map((key) => (
            <button
              key={key}
              type="button"
              onClick={() => setTab(key)}
              className={`relative rounded-sm px-2 py-1 text-sm ${tab === key ? "text-blue-700" : "text-gray-500 hover:bg-gray-50"}`}
            >
              {tab === key && <motion.span layoutId={`activity-tab-${scopeKey}`} className="absolute inset-0 rounded-sm bg-blue-50" transition={{ duration: 0.2, ease: EASE_OUT }} />}
              <span className="relative">{key === "messages" ? "Communication" : "Audit trail"}</span>
            </button>
          ))}
        </div>
      }
      actions={
        tab === "messages" &&
        canLogInteraction && (
          <Button variant="secondary" onClick={() => setLogging(true)}>
            <Phone className="h-4 w-4" /> Log interaction
          </Button>
        )
      }
    >
      {tab === "messages" ? (
        <div className="space-y-4">
          {communications.loading && !communications.data ? (
            <Spinner />
          ) : communications.data?.length ? (
            <ol className="space-y-3">
              <AnimatePresence initial={false}>
                {communications.data.map((entry) => (
                  <CommunicationItem key={entry.id} entry={entry} />
                ))}
              </AnimatePresence>
            </ol>
          ) : (
            <EmptyState>No messages yet.</EmptyState>
          )}
          {canComment && <Composer target={target} onPosted={refresh} />}
        </div>
      ) : audit.loading && !audit.data ? (
        <Spinner />
      ) : audit.data?.length ? (
        <ol className="space-y-2">
          {audit.data.map((log, index) => (
            <motion.li key={log.id} {...staggerIn(index)} className="flex gap-3 border-l-2 border-gray-200 pl-3 text-sm">
              <History className="mt-0.5 h-4 w-4 shrink-0 text-gray-400" />
              <div className="min-w-0">
                <div className="text-gray-800">
                  <span className="font-medium">{log.actor.full_name}</span>
                  {log.on_behalf_of && <span className="text-gray-500"> on behalf of {log.on_behalf_of}</span>}
                  <span className="text-gray-500"> · {log.event_type.replace("status_changed:", "").replace(/_/g, " ")}</span>
                </div>
                {log.to_status && (
                  <div className="text-xs text-gray-500">
                    {log.from_status ? `${labelFor(meta, log.entity_type === "change_request" ? "ChangeRequestStatus" : "RolloutStatus", log.from_status)} → ` : ""}
                    {labelFor(meta, log.entity_type === "change_request" ? "ChangeRequestStatus" : "RolloutStatus", log.to_status)}
                    {log.duration_in_previous_status_sec !== null && ` · ${formatDuration(log.duration_in_previous_status_sec)} in previous status`}
                  </div>
                )}
                {typeof log.after_data.reason === "string" && <div className="text-xs text-gray-600">Reason: {log.after_data.reason}</div>}
                <div className="text-xs text-gray-400">{formatDateTime(log.created_at)}</div>
              </div>
            </motion.li>
          ))}
        </ol>
      ) : (
        <EmptyState>No audit entries.</EmptyState>
      )}
      {logging && <InteractionModal target={target} universityId={universityId} rolloutId={rolloutId} onClose={() => setLogging(false)} onSaved={refresh} canPostExternal={can("comment_external")} />}
    </Card>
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
      className={`rounded-md border p-3 text-sm ${entry.visibility === "external" ? "border-sky-200 bg-sky-50/40" : "border-gray-200"}`}
    >
      <div className="flex flex-wrap items-center gap-2 text-xs text-gray-500">
        {isLog ? <Phone className="h-3.5 w-3.5" /> : <MessageSquare className="h-3.5 w-3.5" />}
        <span className="font-medium text-gray-800">{entry.author.full_name}</span>
        {entry.on_behalf_of && <span>on behalf of {entry.on_behalf_of}</span>}
        {isLog && <Badge tone="indigo">{entry.channel}</Badge>}
        {entry.visibility === "internal" ? (
          <Badge>
            <Lock className="mr-1 h-3 w-3" /> Internal
          </Badge>
        ) : (
          <Badge tone="amber">Visible to university</Badge>
        )}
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
  const can = useCan();
  const chooseVisibility = can("comment_internal") && can("comment_external");
  const [body, setBody] = useState("");
  const [visibility, setVisibility] = useState(can("comment_internal") ? "internal" : "external");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const post = async () => {
    setBusy(true);
    setError(null);
    try {
      await api.post("/communications/", { ...target, body, visibility });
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
        {chooseVisibility ? (
          <Select
            aria-label="Visibility"
            value={visibility}
            onChange={(event) => setVisibility(event.target.value)}
            className="w-56"
            options={[
              { value: "internal", label: "Internal only" },
              { value: "external", label: "Visible to university" },
            ]}
          />
        ) : (
          <span className="text-xs text-gray-500">{visibility === "external" ? "Visible to the CSI team" : "Internal only"}</span>
        )}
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
  canPostExternal,
}: {
  target: Record<string, string>;
  universityId: string;
  rolloutId: string;
  onClose: () => void;
  onSaved: () => void;
  canPostExternal: boolean;
}) {
  const { meta } = useAuth();
  const contacts = useApi(() => api.get<Contact[]>("/contacts/", { university: universityId }), [universityId]);
  const [channel, setChannel] = useState("call");
  const [occurredAt, setOccurredAt] = useState(() => new Date().toISOString().slice(0, 16));
  const [participants, setParticipants] = useState("");
  const [contactIds, setContactIds] = useState<string[]>([]);
  const [body, setBody] = useState("");
  const [visibility, setVisibility] = useState("internal");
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
          visibility,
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
    <Modal open title="Log interaction" onClose={onClose} wide>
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
        {canPostExternal && (
          <div className="grid grid-cols-2 gap-3">
            <Field label="Visibility">
              <Select
                value={visibility}
                onChange={(event) => setVisibility(event.target.value)}
                options={[
                  { value: "internal", label: "Internal only" },
                  { value: "external", label: "Visible to university" },
                ]}
              />
            </Field>
            <Field label="On behalf of">
              <Input value={onBehalfOf} onChange={(event) => setOnBehalfOf(event.target.value)} />
            </Field>
          </div>
        )}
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
