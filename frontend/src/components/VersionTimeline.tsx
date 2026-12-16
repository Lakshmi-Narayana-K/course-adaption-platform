import { Columns2, Eye, FileText } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useState } from "react";

import type { CourseVersion, ReviewStatus, VersionBrief } from "../api/types";
import { documentFilename, documentKind } from "../lib/documents";
import { formatDate, formatDateTime } from "../lib/format";
import { Collapse, DisclosureButton, EASE_OUT } from "../lib/motion";
import { cx } from "../lib/tremor/cx";
import { Button, EmptyState } from "./ui";

export function versionName(version: Pick<VersionBrief, "label" | "is_base" | "university_code">): string {
  if (version.is_base) return `Base ${version.label}`;
  return version.university_code ? `${version.university_code} ${version.label}` : version.label;
}

/** Compact version chip; hovering or focusing it previews what the version is. */
export function VersionBadge({ version }: { version: VersionBrief }) {
  const [open, setOpen] = useState(false);
  return (
    <span
      className="relative inline-flex"
      tabIndex={0}
      onMouseEnter={() => setOpen(true)}
      onMouseLeave={() => setOpen(false)}
      onFocus={() => setOpen(true)}
      onBlur={() => setOpen(false)}
    >
      <span
        className={cx(
          "inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 text-xs font-medium ring-1 ring-inset",
          version.is_base ? "bg-gray-50 text-gray-700 ring-gray-500/30" : "bg-blue-50 text-blue-700 ring-blue-600/20",
        )}
      >
        <FileText className="size-3" />
        {versionName(version)}
      </span>
      <AnimatePresence>
        {open && (
          <motion.span
            role="tooltip"
            initial={{ opacity: 0, y: 4 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: 4 }}
            transition={{ duration: 0.15 }}
            className="absolute left-0 top-full z-20 mt-1 w-max max-w-64 rounded-md bg-gray-900 px-2 py-1 text-xs text-white shadow-lg"
          >
            {version.is_base ? "Shared as the NIAT base curriculum" : "University-specific version"} · {formatDate(version.created_at)}
          </motion.span>
        )}
      </AnimatePresence>
    </span>
  );
}

const REVIEW_BADGES: Record<Exclude<ReviewStatus, "approved">, { label: string; className: string }> = {
  awaiting_csi_head: { label: "Pending approval", className: "bg-violet-100 text-violet-800" },
  changes_requested: { label: "Changes requested by CSI Head", className: "bg-orange-100 text-orange-800" },
  superseded: { label: "Replaced by a newer upload", className: "bg-gray-100 text-gray-600" },
};

function ReviewBadge({ status }: { status: ReviewStatus }) {
  if (status === "approved") return null;
  const badge = REVIEW_BADGES[status];
  return <span className={cx("rounded-full px-2 py-0.5 text-xs font-medium", badge.className)}>{badge.label}</span>;
}

/**
 * Newest-first version history: the current (latest approved) version is shown in full, newer
 * uploads still waiting on the CSI Head sit above it, and older versions stay folded away
 * until asked for, each expanding to its details.
 */
export function VersionTimeline({
  versions,
  emptyText = "No versions yet.",
  onView,
  onCompare,
}: {
  versions: CourseVersion[];
  emptyText?: string;
  onView: (version: CourseVersion) => void;
  onCompare?: (primary: CourseVersion, compareWith: CourseVersion) => void;
}) {
  const olderThan = (versionId: string) => {
    const index = versions.findIndex((version) => version.id === versionId);
    return index >= 0 && index + 1 < versions.length ? versions[index + 1] : null;
  };
  const [showOlder, setShowOlder] = useState(false);
  if (!versions.length) return <EmptyState>{emptyText}</EmptyState>;
  const approvedIndex = versions.findIndex((version) => version.review_status === "approved");
  const unapproved = approvedIndex >= 0 ? versions.slice(0, approvedIndex) : versions;
  const current = approvedIndex >= 0 ? versions[approvedIndex] : null;
  const older = approvedIndex >= 0 ? versions.slice(approvedIndex + 1) : [];

  return (
    <div>
      <div className="relative space-y-3 border-l-2 border-gray-100 pl-5">
        <AnimatePresence initial={false}>
          {unapproved.map((version) => (
            <motion.div key={version.id} layout initial={{ opacity: 0, y: -12 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.35, ease: EASE_OUT }} className="relative">
              <span className="absolute -left-[26px] top-3.5 size-2 rounded-full bg-violet-400 ring-2 ring-white" />
              <VersionDetails version={version} olderVersion={olderThan(version.id)} onView={onView} onCompare={onCompare} />
            </motion.div>
          ))}
        </AnimatePresence>
        {current && (
          <AnimatePresence initial={false}>
            <motion.div
              key={current.id}
              layout
              initial={{ opacity: 0, y: -12 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.35, ease: EASE_OUT }}
              className="relative"
            >
              <span className="absolute -left-[27px] top-3 flex size-3 items-center justify-center">
                <span className="absolute size-3 animate-ping rounded-full bg-blue-400 opacity-40 motion-reduce:animate-none" />
                <span className="relative size-2.5 rounded-full bg-blue-600 ring-2 ring-white" />
              </span>
              <VersionDetails version={current} current olderVersion={olderThan(current.id)} onView={onView} onCompare={onCompare} />
            </motion.div>
          </AnimatePresence>
        )}
        <Collapse open={showOlder} className="-ml-8 pl-8">
          <ol aria-label="Older versions" className="space-y-2 pt-1">
            {older.map((version) => (
              <OlderVersion key={version.id} version={version} olderVersion={olderThan(version.id)} onView={onView} onCompare={onCompare} />
            ))}
          </ol>
        </Collapse>
      </div>
      {older.length > 0 && (
        <DisclosureButton open={showOlder} onToggle={() => setShowOlder((value) => !value)} className="mt-3 pl-5">
          {showOlder ? "Hide older versions" : `Show ${older.length} older version${older.length > 1 ? "s" : ""}`}
        </DisclosureButton>
      )}
    </div>
  );
}

function VersionDetails({
  version,
  current = false,
  olderVersion = null,
  onView,
  onCompare,
}: {
  version: CourseVersion;
  current?: boolean;
  olderVersion?: CourseVersion | null;
  onView: (version: CourseVersion) => void;
  onCompare?: (primary: CourseVersion, compareWith: CourseVersion) => void;
}) {
  const kind = documentKind(version);
  return (
    <div
      className={cx(
        "rounded-lg border p-3",
        current ? "border-blue-200 bg-blue-50/40" : version.review_status === "awaiting_csi_head" ? "border-dashed border-violet-300 bg-violet-50/30" : "border-gray-200",
      )}
    >
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <span className="font-semibold text-gray-900">{versionName(version)}</span>
        {current && version.review_status === "approved" && (
          <span className="rounded-full bg-blue-600 px-2 py-0.5 text-xs font-medium text-white">Current</span>
        )}
        <ReviewBadge status={version.review_status} />
        <span className="text-xs text-gray-500">
          {version.created_by.full_name} · {formatDateTime(version.created_at)}
        </span>
      </div>
      {version.notes && <p className="mt-1.5 whitespace-pre-wrap text-sm text-gray-700">{version.notes}</p>}
      {version.review_status === "changes_requested" && version.review_note && (
        <p className="mt-1.5 rounded-md bg-orange-50 px-2 py-1 text-xs text-orange-900">
          <span className="font-medium">CSI Head:</span> {version.review_note}
        </p>
      )}
      <div className="mt-2 flex items-center gap-3 text-xs text-gray-500">
        {kind !== "none" && (
          <>
            <Button variant={current ? "primary" : "secondary"} onClick={() => onView(version)}>
              <Eye className="size-4" /> View document
            </Button>
            {olderVersion && documentKind(olderVersion) !== "none" && onCompare && (
              <Button variant="ghost" onClick={() => onCompare(version, olderVersion)}>
                <Columns2 className="size-4" /> Compare with previous
              </Button>
            )}
          </>
        )}
        <span>{kind === "word" ? documentFilename(version) : kind === "google" ? "Google document" : "No document"}</span>
      </div>
    </div>
  );
}

function OlderVersion({
  version,
  olderVersion = null,
  onView,
  onCompare,
}: {
  version: CourseVersion;
  olderVersion?: CourseVersion | null;
  onView: (version: CourseVersion) => void;
  onCompare?: (primary: CourseVersion, compareWith: CourseVersion) => void;
}) {
  const [open, setOpen] = useState(false);
  return (
    <li className="relative">
      <span className="absolute -left-[26px] top-2.5 size-2 rounded-full bg-gray-300 ring-2 ring-white" />
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setOpen((value) => !value)}
        className="flex w-full items-center justify-between rounded-md px-2 py-1.5 text-left text-sm hover:bg-gray-50"
      >
        <span>
          <span className="font-medium text-gray-800">{versionName(version)}</span>
          {version.review_status !== "approved" && <span className="ml-2 text-xs text-gray-400">{REVIEW_BADGES[version.review_status].label}</span>}
          <span className="ml-2 text-xs text-gray-500">
            {version.created_by.full_name} · {formatDate(version.created_at)}
          </span>
        </span>
        <span className="text-xs text-gray-400">{open ? "Hide" : "Details"}</span>
      </button>
      <Collapse open={open}>
        <div className="pt-1">
          <VersionDetails version={version} olderVersion={olderVersion} onView={onView} onCompare={onCompare} />
        </div>
      </Collapse>
    </li>
  );
}
