import { Columns2, Download, ExternalLink, FileText, X } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useEffect, useRef, useState } from "react";

import { downloadFile, fetchFile } from "../api/client";
import type { CourseVersion } from "../api/types";
import { documentFilename, documentKind, googlePreviewUrl } from "../lib/documents";
import { formatDateTime } from "../lib/format";
import { EASE_OUT } from "../lib/motion";
import { cx } from "../lib/tremor/cx";
import { errorMessage } from "../lib/useApi";
import { versionName } from "./VersionTimeline";
import { Button, ErrorBanner, Select, Spinner } from "./ui";

/**
 * Slide-over that renders course documents inside the platform: Word files via
 * docx-preview, Google Docs through their embeddable preview. Any two versions
 * can be shown side by side.
 */
export function DocumentViewer({
  versions,
  openId,
  initialCompareId = "",
  onClose,
}: {
  versions: CourseVersion[];
  openId: string | null;
  initialCompareId?: string;
  onClose: () => void;
}) {
  const [primaryId, setPrimaryId] = useState(openId ?? "");
  const [compareId, setCompareId] = useState(initialCompareId);

  useEffect(() => {
    if (!openId) return;
    setPrimaryId(openId);
    if (initialCompareId) {
      setCompareId(initialCompareId);
    } else {
      const approvedBase = versions.find(
        (v) => v.is_base && v.review_status === "approved" && v.id !== openId,
      );
      setCompareId(approvedBase?.id ?? "");
    }
  }, [openId, initialCompareId, versions]);

  useEffect(() => {
    if (!openId) return;
    const onKey = (event: KeyboardEvent) => event.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [openId, onClose]);

  const primary = versions.find((version) => version.id === primaryId);
  const compared = versions.find((version) => version.id === compareId && version.id !== primaryId);
  const options = versions.map((version) => ({ value: version.id, label: `${versionName(version)} · ${formatDateTime(version.created_at)}` }));

  return (
    <AnimatePresence>
      {openId && (
        <motion.div key="viewer" className="fixed inset-0 z-40 flex justify-end" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: 0.15 }}>
          <div className="absolute inset-0 bg-gray-950/30" onMouseDown={onClose} />
          <motion.aside
            role="dialog"
            aria-label="Document viewer"
            initial={{ x: "100%" }}
            animate={{ x: 0 }}
            exit={{ x: "100%" }}
            transition={{ duration: 0.3, ease: EASE_OUT }}
            className={cx("relative flex h-full w-full flex-col bg-white shadow-2xl transition-[max-width] duration-300", compared ? "max-w-[1400px]" : "max-w-4xl")}
          >
            <header className="flex flex-wrap items-center gap-3 border-b border-gray-200 px-4 py-3">
              <FileText className="size-5 text-blue-600" />
              <Select aria-label="Version" className="w-64" value={primaryId} onChange={(event) => setPrimaryId(event.target.value)} options={options} />
              <div className="flex items-center gap-2 text-sm text-gray-500">
                <Columns2 className="size-4" />
                <Select
                  aria-label="Compare with"
                  className="w-64"
                  value={compared ? compareId : ""}
                  onChange={(event) => setCompareId(event.target.value)}
                  placeholder="Compare with…"
                  options={options.filter((option) => option.value !== primaryId)}
                />
              </div>
              <button type="button" aria-label="Close viewer" onClick={onClose} className="ml-auto rounded-md p-1.5 text-gray-500 hover:bg-gray-100">
                <X className="size-5" />
              </button>
            </header>
            <div className={cx("grid min-h-0 flex-1", compared ? "grid-cols-2 divide-x divide-gray-200" : "grid-cols-1")}>
              {primary && <DocumentPane key={primary.id} version={primary} />}
              <AnimatePresence>
                {compared && (
                  <motion.div key={compared.id} className="min-h-0" initial={{ opacity: 0, x: 24 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.25, ease: EASE_OUT }}>
                    <DocumentPane version={compared} />
                  </motion.div>
                )}
              </AnimatePresence>
            </div>
          </motion.aside>
        </motion.div>
      )}
    </AnimatePresence>
  );
}

export function DocumentPane({ version }: { version: CourseVersion }) {
  const kind = documentKind(version);
  const preview = kind === "google" ? googlePreviewUrl(version.artifact_url) : null;

  return (
    <section className="flex h-full min-h-0 flex-col" aria-label={`Document ${versionName(version)}`}>
      <div className="flex flex-wrap items-center gap-2 border-b border-gray-100 bg-gray-50 px-4 py-2 text-sm">
        <span className="font-semibold text-gray-900">{versionName(version)}</span>
        <span className="text-xs text-gray-500">
          {version.created_by.full_name} · {formatDateTime(version.created_at)}
        </span>
        <span className="ml-auto flex gap-2">
          {kind === "word" && (
            <Button variant="secondary" onClick={() => void downloadFile(version.artifact_file_url, documentFilename(version))}>
              <Download className="size-4" /> Download
            </Button>
          )}
          {version.artifact_url && (
            <a href={version.artifact_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-sm font-medium text-blue-600 hover:bg-blue-50">
              <ExternalLink className="size-4" /> Open in Google
            </a>
          )}
        </span>
        {version.notes && <p className="w-full text-xs text-gray-600">What changed: {version.notes}</p>}
      </div>
      <div className="min-h-0 flex-1 overflow-auto bg-gray-100">
        {kind === "word" && <WordDocument url={version.artifact_file_url} />}
        {kind === "google" &&
          (preview ? (
            <iframe title={`Google document ${versionName(version)}`} src={preview} className="h-full min-h-[70vh] w-full border-0 bg-white" allow="autoplay" />
          ) : (
            <p className="p-6 text-sm text-gray-600">This link can't be previewed here. Use “Open in Google”.</p>
          ))}
        {kind === "none" && <p className="p-6 text-sm text-gray-600">No document attached to this version.</p>}
      </div>
    </section>
  );
}

function WordDocument({ url }: { url: string }) {
  const container = useRef<HTMLDivElement>(null);
  const [state, setState] = useState<{ loading: boolean; error: string | null }>({ loading: true, error: null });

  useEffect(() => {
    let cancelled = false;
    setState({ loading: true, error: null });
    (async () => {
      try {
        const [blob, { renderAsync }] = await Promise.all([fetchFile(url), import("docx-preview")]);
        if (cancelled || !container.current) return;
        container.current.innerHTML = "";
        await renderAsync(blob, container.current, undefined, { className: "docx", inWrapper: true, ignoreWidth: true, ignoreHeight: true, breakPages: false });
        if (!cancelled) setState({ loading: false, error: null });
      } catch (err) {
        if (!cancelled) setState({ loading: false, error: errorMessage(err) });
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [url]);

  return (
    <div className="p-4">
      {state.loading && <Spinner label="Loading document…" />}
      <ErrorBanner message={state.error} />
      <motion.div ref={container} data-testid="word-document" initial={{ opacity: 0 }} animate={{ opacity: state.loading ? 0 : 1 }} transition={{ duration: 0.3 }} className="docx-host" />
    </div>
  );
}
