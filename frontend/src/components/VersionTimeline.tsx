import { Eye, FileText } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useState } from "react";

import type { CourseVersion, VersionBrief } from "../api/types";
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

/**
 * Newest-first version history: the current version is shown in full, older versions
 * stay folded away until asked for, and each older entry expands to its details.
 */
export function VersionTimeline({ versions, emptyText = "No versions yet.", onView }: { versions: CourseVersion[]; emptyText?: string; onView: (version: CourseVersion) => void }) {
  const [showOlder, setShowOlder] = useState(false);
  if (!versions.length) return <EmptyState>{emptyText}</EmptyState>;
  const [current, ...older] = versions;

  return (
    <div>
      <div className="relative space-y-3 border-l-2 border-gray-100 pl-5">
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
            <VersionDetails version={current} current onView={onView} />
          </motion.div>
        </AnimatePresence>
        <Collapse open={showOlder} className="-ml-8 pl-8">
          <ol aria-label="Older versions" className="space-y-2 pt-1">
            {older.map((version) => (
              <OlderVersion key={version.id} version={version} onView={onView} />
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

function VersionDetails({ version, current = false, onView }: { version: CourseVersion; current?: boolean; onView: (version: CourseVersion) => void }) {
  const kind = documentKind(version);
  return (
    <div className={cx("rounded-lg border p-3", current ? "border-blue-200 bg-blue-50/40" : "border-gray-200")}>
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <span className="font-semibold text-gray-900">{versionName(version)}</span>
        {current && <span className="rounded-full bg-blue-600 px-2 py-0.5 text-xs font-medium text-white">Current</span>}
        <span className="text-xs text-gray-500">
          {version.created_by.full_name} · {formatDateTime(version.created_at)}
        </span>
      </div>
      {version.notes && <p className="mt-1.5 whitespace-pre-wrap text-sm text-gray-700">{version.notes}</p>}
      <div className="mt-2 flex items-center gap-3 text-xs text-gray-500">
        {kind !== "none" && (
          <Button variant={current ? "primary" : "secondary"} onClick={() => onView(version)}>
            <Eye className="size-4" /> View document
          </Button>
        )}
        <span>{kind === "word" ? documentFilename(version) : kind === "google" ? "Google document" : "No document"}</span>
      </div>
    </div>
  );
}

function OlderVersion({ version, onView }: { version: CourseVersion; onView: (version: CourseVersion) => void }) {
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
          <span className="ml-2 text-xs text-gray-500">
            {version.created_by.full_name} · {formatDate(version.created_at)}
          </span>
        </span>
        <span className="text-xs text-gray-400">{open ? "Hide" : "Details"}</span>
      </button>
      <Collapse open={open}>
        <div className="pt-1">
          <VersionDetails version={version} onView={onView} />
        </div>
      </Collapse>
    </li>
  );
}
