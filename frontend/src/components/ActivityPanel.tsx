import { History, MessageSquare, Paperclip, Phone, X } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useEffect, useRef, useState } from "react";

import { api, downloadFile, toFormData } from "../api/client";
import type { AuditLog, Communication, Contact } from "../api/types";
import { useAuth, useCan } from "../auth/AuthContext";
import { formatDateTime, formatDuration, labelFor } from "../lib/format";
import { EASE_OUT } from "../lib/motion";
import { errorMessage, useApi } from "../lib/useApi";
import { FileDropzone } from "./FileDropzone";
import { Badge, Button, EmptyState, ErrorBanner, Field, Input, Modal, Select, Spinner, TextArea } from "./ui";

type Scope = { rollout: string } | { course: string };

type TimelineItem = { kind: "message"; at: string; entry: Communication } | { kind: "event"; at: string; log: AuditLog };

const EVENT_TEXT: Record<string, string> = {
  raised_for_approval: "asked the CSI Head to approve this before it goes out",
  sent_to_university: "sent the course to the university for review",
  version_uploaded: "uploaded a new version",
  base_version_uploaded: "uploaded a base version",
  base_version_submitted: "uploaded a base version and asked the CSI Head to approve it",
  base_version_approved: "approved the base version",
  base_version_changes_requested: "requested changes on the base version",
  course_edit_proposed: "asked the CSI Head to approve an edit to the course details",
  course_updated: "updated the course details",
  course_edit_approved: "approved the course-details edit",
  course_edit_changes_requested: "requested changes to the course-details edit",
  base_version_applied: "applied the new base version",
  rollout_updated: "updated the rollout",
  "status_changed:approve_and_send": "approved and sent it to the university",
  "status_changed:request_changes": "requested changes",
  "status_changed:submit_to_csi_head": "asked the CSI Head to approve the revision",
  "status_changed:send_to_university": "sent the revision to the university",
  "status_changed:approve": "approved the course",
  "status_changed:request_edits": "requested edits",
  "status_changed:hand_over_to_content": "handed it over to the content team",
  content_stage_updated: "updated the content stage",
  edits_added: "added more edits",
  "status_changed:ready_for_testing": "pushed it to beta for CSI testing",
  "status_changed:push_to_production": "pushed it to production",
  "status_changed:request_content_fixes": "sent it back to the content team",
  "status_changed:share_beta_with_university": "shared the beta with the university for review",
  "status_changed:approve_beta": "approved the beta",
  "status_changed:request_beta_changes": "requested changes to the beta",
  "status_changed:record_beta_approval": "recorded the university's beta approval",
  "status_changed:go_live": "marked the rollout live",
};

const REASON_EVENTS = new Set([
  "status_changed:request_changes",
  "status_changed:request_edits",
  "status_changed:request_content_fixes",
  "status_changed:request_beta_changes",
  "status_changed:record_beta_approval",
  "base_version_changes_requested",
  "course_edit_changes_requested",
]);

/**
 * One timeline of everything that happened: system events, comments and logged calls, emails
 * and meetings. Fills its container: the timeline scrolls, the composer stays at the bottom.
 */
export function ActivityPanel({
  scope,
  universityId,
  composerHint,
  title = "Activity",
  onClose,
}: {
  scope: Scope;
  universityId?: string;
  composerHint: string;
  title?: string;
  onClose?: () => void;
}) {
  const can = useCan();
  const scopeKey = JSON.stringify(scope);
  const communications = useApi(() => api.get<Communication[]>("/communications/", scope), [scopeKey]);
  const audit = useApi(() => api.get<AuditLog[]>("/audit-logs/", scope), [scopeKey]);
  const [logging, setLogging] = useState(false);

  const canLogInteraction = can("log_interaction") && "rollout" in scope && Boolean(universityId);
  const target: Record<string, string> = "rollout" in scope ? { rollout_id: scope.rollout } : { course_id: scope.course };
  const timeline: TimelineItem[] = [
    ...(communications.data ?? []).map((entry) => ({ kind: "message" as const, at: entry.occurred_at, entry })),
    ...(audit.data ?? []).filter((log) => !log.event_type.endsWith("_posted")).map((log) => ({ kind: "event" as const, at: log.created_at, log })),
  ].sort((a, b) => a.at.localeCompare(b.at));
  const loading = (communications.loading && !communications.data) || (audit.loading && !audit.data);
  const scroller = useRef<HTMLDivElement>(null);

  useEffect(() => {
    scroller.current?.scrollTo({ top: scroller.current.scrollHeight, behavior: "smooth" });
  }, [timeline.length]);

  const refresh = () => {
    void communications.reload();
    void audit.reload();
  };

  return (
    <section aria-label={title} className="flex h-full min-h-0 flex-col rounded-lg border border-gray-200 bg-white shadow-sm">
      <header className="flex items-center justify-between gap-2 border-b border-gray-100 px-4 py-3">
        <h2 className="text-sm font-semibold text-gray-900">{title}</h2>
        <div className="flex items-center gap-1">
          {canLogInteraction && (
            <Button variant="ghost" onClick={() => setLogging(true)} title="Log a call, email or meeting">
              <Phone className="h-4 w-4" /> Log
            </Button>
          )}
          {onClose && (
            <button type="button" aria-label="Close activity" onClick={onClose} className="rounded-md p-1.5 text-gray-500 hover:bg-gray-100">
              <X className="size-4" />
            </button>
          )}
        </div>
      </header>
      <div ref={scroller} className="min-h-0 flex-1 space-y-4 overflow-y-auto p-4">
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
      </div>
      {can("comment") && <Composer target={target} hint={composerHint} onPosted={refresh} />}
      {logging && universityId && <InteractionModal target={target} universityId={universityId} onClose={() => setLogging(false)} onSaved={refresh} />}
    </section>
  );
}

function EventItem({ log }: { log: AuditLog }) {
  const { meta } = useAuth();
  const statusEnum = "RolloutStatus";
  const note = typeof log.after_data.note === "string" && !REASON_EVENTS.has(log.event_type) ? log.after_data.note : "";
  return (
    <motion.li layout initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ duration: 0.2, ease: EASE_OUT }} className="flex gap-3 border-l-2 border-gray-200 pl-3 text-sm">
      <History className="mt-0.5 h-4 w-4 shrink-0 text-gray-400" />
      <div className="min-w-0">
        <div className="text-gray-800">
          <span className="font-medium">{log.actor.full_name}</span>
          {log.on_behalf_of && <span className="text-gray-500"> on behalf of {log.on_behalf_of}</span>}
          <span className="text-gray-600">
            {" "}
            {log.event_type === "content_stage_updated" && typeof log.after_data.stage === "string"
              ? `moved the stage to ${log.after_data.stage}`
              : log.event_type === "requested_edit_marked"
                ? `${log.after_data.done ? "marked done" : "reopened"} the edit “${String(log.after_data.edit ?? "")}”`
              : (EVENT_TEXT[log.event_type] ?? log.event_type.replace("status_changed:", "").replace(/_/g, " "))}
          </span>
        </div>
        {log.to_status && (
          <div className="text-xs text-gray-500">
            {log.from_status ? `${labelFor(meta, statusEnum, log.from_status)} → ` : ""}
            {labelFor(meta, statusEnum, log.to_status)}
            {log.duration_in_previous_status_sec !== null && ` · ${formatDuration(log.duration_in_previous_status_sec)} in previous status`}
          </div>
        )}
        {note && <div className="text-xs text-gray-600">Note: {note}</div>}
        <div className="text-xs text-gray-400">{formatDateTime(log.created_at)}</div>
      </div>
    </motion.li>
  );
}

function CommunicationItem({ entry }: { entry: Communication }) {
  const can = useCan();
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
        {entry.visibility === "internal" && can("view_internal") && <Badge tone="amber">CSI only</Badge>}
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

function Composer({ target, hint, onPosted }: { target: Record<string, string>; hint: string; onPosted: () => void }) {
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
    <div className="space-y-2 border-t border-gray-100 p-3">
      <ErrorBanner message={error} />
      <TextArea aria-label="Message" placeholder="Write a comment…" value={body} onChange={(event) => setBody(event.target.value)} />
      <div className="flex items-center justify-between">
        <span className="text-xs text-gray-500">{hint}</span>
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
  onClose,
  onSaved,
}: {
  target: Record<string, string>;
  universityId: string;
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
        <Field label="Link (email thread, minutes)">
          <Input type="url" value={attachmentUrl} onChange={(event) => setAttachmentUrl(event.target.value)} />
        </Field>
        <div className="text-sm">
          <span className="mb-1 block font-medium text-gray-900">Attachment</span>
          <FileDropzone file={file} onChange={setFile} label="Attachment" hint="Any file: minutes, email, recording" />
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
