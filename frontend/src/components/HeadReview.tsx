import { Check, Clock, Eye, FilePen, FileText, Undo2 } from "lucide-react";
import { motion } from "motion/react";
import { useState, type ReactNode } from "react";

import { api } from "../api/client";
import type { Course, CourseEditFields, CourseEditProposal, CourseVersion } from "../api/types";
import { useCan } from "../auth/AuthContext";
import { formatDateTime } from "../lib/format";
import { EASE_OUT } from "../lib/motion";
import { cx } from "../lib/tremor/cx";
import { errorMessage } from "../lib/useApi";
import { useToast } from "./Toast";
import { Button, ErrorBanner, Field, Modal, TextArea } from "./ui";

const FIELD_LABELS: Record<keyof CourseEditFields, string> = {
  code: "Code",
  title: "Title",
  description: "Description",
  credits: "Credits",
  credits_override_note: "Credits override note",
  lecture_classes_per_week: "Lecture / wk",
  tutorial_classes_per_week: "Tutorial / wk",
  practice_classes_per_week: "Practice / wk",
};

/** Approve / Request changes for the CSI Head; the request needs a reason. */
export function ReviewButtons({ endpoint, subject, onDone }: { endpoint: string; subject: string; onDone: () => void }) {
  const toast = useToast();
  const [asking, setAsking] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [approveNote, setApproveNote] = useState("");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState<"approve" | "request_changes" | null>(null);
  const [error, setError] = useState<string | null>(null);

  const review = async (action: "approve" | "request_changes") => {
    setBusy(action);
    setError(null);
    try {
      await api.post(endpoint, {
        action,
        reason: action === "request_changes" ? reason : approveNote.trim(),
      });
      setAsking(false);
      setConfirming(false);
      toast(action === "approve" ? "Approved." : "Sent back with requested changes.");
      onDone();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(null);
    }
  };

  return (
    <>
      <div className="flex flex-wrap gap-2">
        <Button variant="secondary" onClick={() => setAsking(true)}>
          <Undo2 className="size-4" /> Request changes
        </Button>
        <Button busy={busy === "approve"} onClick={() => setConfirming(true)}>
          <Check className="size-4" /> Approve
        </Button>
      </div>
      {!asking && !confirming && <ErrorBanner message={error} />}
      <Modal open={confirming} title={`Approve: ${subject}`} onClose={() => setConfirming(false)}>
        <div className="space-y-3">
          <ErrorBanner message={error} />
          <p className="text-sm text-gray-700">
            This publishes the document to coordinators and universities that rely on it. Confirm only after you have reviewed the file.
          </p>
          <Field label="Note for coordinators (optional)" hint="Recorded on the approval audit trail.">
            <TextArea value={approveNote} onChange={(event) => setApproveNote(event.target.value)} rows={2} />
          </Field>
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setConfirming(false)}>
              Cancel
            </Button>
            <Button busy={busy === "approve"} onClick={() => void review("approve")}>
              Approve
            </Button>
          </div>
        </div>
      </Modal>
      <Modal open={asking} title={`Request changes: ${subject}`} onClose={() => setAsking(false)}>
        <div className="space-y-3">
          <ErrorBanner message={error} />
          <Field label="What should change? (required)" hint="The coordinator sees this at the top of the course page.">
            <TextArea autoFocus value={reason} onChange={(event) => setReason(event.target.value)} />
          </Field>
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setAsking(false)}>
              Cancel
            </Button>
            <Button busy={busy === "request_changes"} disabled={!reason.trim()} onClick={() => void review("request_changes")}>
              Send back
            </Button>
          </div>
        </div>
      </Modal>
    </>
  );
}

function ReviewCard({ tone, icon, title, meta, actions, children }: { tone: "violet" | "orange"; icon: ReactNode; title: ReactNode; meta: ReactNode; actions?: ReactNode; children?: ReactNode }) {
  return (
    <motion.section
      layout
      initial={{ opacity: 0, y: -8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.3, ease: EASE_OUT }}
      className={cx("rounded-lg border p-4", tone === "violet" ? "border-violet-200 bg-violet-50/60" : "border-orange-200 bg-orange-50/60")}
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex min-w-0 gap-3">
          <span className={cx("mt-0.5 flex size-8 shrink-0 items-center justify-center rounded-full", tone === "violet" ? "bg-violet-100 text-violet-700" : "bg-orange-100 text-orange-700")}>{icon}</span>
          <div className="min-w-0">
            <h3 className="text-sm font-semibold text-gray-900">{title}</h3>
            <p className="mt-0.5 text-xs text-gray-600">{meta}</p>
          </div>
        </div>
        {actions}
      </div>
      {children && <div className="mt-3 pl-11">{children}</div>}
    </motion.section>
  );
}

function SentBackNote({ by, at, note }: { by?: string; at: string | null; note: string }) {
  return (
    <blockquote className="rounded-md border-l-4 border-orange-400 bg-white px-3 py-2 text-sm text-gray-800 shadow-sm">
      <p className="whitespace-pre-wrap">{note}</p>
      <footer className="mt-1 text-xs text-gray-500">
        {by ?? "CSI Head"} · {formatDateTime(at)}
      </footer>
    </blockquote>
  );
}

/** A coordinator's base version: waiting for the CSI Head, or sent back with what to change. */
export function PendingBaseVersion({ course, version, onView, onDone }: { course: Pick<Course, "code" | "latest_base_version">; version: CourseVersion; onView: (version: CourseVersion) => void; onDone: () => void }) {
  const can = useCan();
  const isHead = can("approve_outgoing");
  const waiting = version.review_status === "awaiting_csi_head";
  const current = course.latest_base_version ? `Base ${course.latest_base_version.label}` : "no base version";
  const viewButton = (
    <Button variant="ghost" onClick={() => onView(version)}>
      <Eye className="size-4" /> View
    </Button>
  );

  if (waiting) {
    return (
      <ReviewCard
        tone="violet"
        icon={isHead ? <FileText className="size-4" /> : <Clock className="size-4" />}
        title={isHead ? `Base ${version.label} of ${course.code} needs your approval` : `Base ${version.label} is waiting for the CSI Head`}
        meta={
          <>
            Uploaded by {version.created_by.full_name} · {formatDateTime(version.created_at)}. Rollouts keep using {current} until it's approved.
          </>
        }
        actions={
          <div className="flex flex-wrap items-center gap-2">
            {viewButton}
            {isHead && <ReviewButtons endpoint={`/versions/${version.id}/review/`} subject={`${course.code} Base ${version.label}`} onDone={onDone} />}
          </div>
        }
      >
        {version.notes && <p className="text-sm text-gray-700">{version.notes}</p>}
      </ReviewCard>
    );
  }
  return (
    <ReviewCard
      tone="orange"
      icon={<Undo2 className="size-4" />}
      title={`CSI Head requested changes on Base ${version.label}`}
      meta={isHead ? "Waiting for the coordinator to upload a corrected version." : `Upload a corrected base version; it goes to the CSI Head again. Rollouts keep using ${current}.`}
      actions={viewButton}
    >
      <SentBackNote by={version.reviewed_by?.full_name} at={version.reviewed_at} note={version.review_note} />
    </ReviewCard>
  );
}

/** A coordinator's edit to the course details, shown as a before/after diff. */
export function PendingCourseEdit({ proposal, onDone }: { proposal: CourseEditProposal; onDone: () => void }) {
  const can = useCan();
  const isHead = can("approve_outgoing");
  const waiting = proposal.status === "awaiting_csi_head";
  const fields = Object.keys(proposal.proposed_data) as (keyof CourseEditFields)[];
  return (
    <ReviewCard
      tone={waiting ? "violet" : "orange"}
      icon={waiting ? <FilePen className="size-4" /> : <Undo2 className="size-4" />}
      title={
        waiting
          ? isHead
            ? `${proposal.proposed_by.full_name} wants to change ${proposal.course_code}'s details`
            : "Your edit to the course details is waiting for the CSI Head"
          : "CSI Head requested changes to the course-details edit"
      }
      meta={`Proposed by ${proposal.proposed_by.full_name} · ${formatDateTime(proposal.created_at)}${waiting ? ". The course keeps its current details until approved." : ""}`}
      actions={waiting && isHead ? <ReviewButtons endpoint={`/course-edits/${proposal.id}/review/`} subject={`${proposal.course_code} details`} onDone={onDone} /> : undefined}
    >
      <dl className="space-y-2 text-sm">
        {fields.map((field) => (
          <div key={field} className="grid gap-1 sm:grid-cols-[6rem_1fr]">
            <dt className="text-xs uppercase tracking-wide text-gray-500">{FIELD_LABELS[field]}</dt>
            <dd className="space-y-0.5">
              <div className="text-gray-500 line-through decoration-gray-400">{proposal.previous_data[field] || "—"}</div>
              <div className="font-medium text-gray-900">{proposal.proposed_data[field] || "—"}</div>
            </dd>
          </div>
        ))}
      </dl>
      {!waiting && (
        <div className="mt-3">
          <SentBackNote by={proposal.reviewed_by?.full_name} at={proposal.reviewed_at} note={proposal.review_note} />
        </div>
      )}
    </ReviewCard>
  );
}
