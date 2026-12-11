import { useState } from "react";

import { api, toFormData } from "../api/client";
import type { CourseVersion } from "../api/types";
import { errorMessage } from "../lib/useApi";
import { AskHeadToggle } from "./AskHeadToggle";
import { FileDropzone } from "./FileDropzone";
import { Button, ErrorBanner, Field, Input, Modal, TextArea } from "./ui";

/** Uploads the next version of the course document as a link, a file, or both. */
export function VersionUploadModal({
  open,
  title,
  hint,
  endpoint,
  askHeadHint,
  onClose,
  onSaved,
}: {
  open: boolean;
  title: string;
  hint?: string;
  endpoint: string;
  /** Offers coordinators to have the CSI Head approve this upload first. */
  askHeadHint?: string;
  onClose: () => void;
  onSaved: (version: CourseVersion) => void;
}) {
  const [url, setUrl] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [notes, setNotes] = useState("");
  const [askHead, setAskHead] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const save = async () => {
    setBusy(true);
    setError(null);
    try {
      const version = await api.post<CourseVersion>(endpoint, toFormData({ artifact_url: url, artifact_file: file, notes, ...(askHeadHint && { ask_csi_head: askHead }) }));
      setUrl("");
      setFile(null);
      setNotes("");
      setAskHead(false);
      onSaved(version);
      onClose();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal open={open} title={title} onClose={onClose}>
      <div className="space-y-3">
        <ErrorBanner message={error} />
        {hint && <p className="text-xs text-gray-500">{hint}</p>}
        <Field label="Google Docs link">
          <Input type="url" value={url} onChange={(event) => setUrl(event.target.value)} placeholder="https://docs.google.com/document/d/…" />
        </Field>
        <div className="flex items-center gap-3 text-xs font-medium uppercase tracking-wide text-gray-400">
          <span className="h-px flex-1 bg-gray-200" /> or <span className="h-px flex-1 bg-gray-200" />
        </div>
        <div className="text-sm">
          <span className="mb-1 block font-medium text-gray-900">Word file</span>
          <FileDropzone
            file={file}
            onChange={setFile}
            accept=".docx,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            label="Document file"
            hint="Word file (.docx)"
          />
        </div>
        <Field label="What changed">
          <TextArea value={notes} onChange={(event) => setNotes(event.target.value)} placeholder="e.g. Moved Graphs before Trees" />
        </Field>
        {askHeadHint && <AskHeadToggle checked={askHead} onChange={setAskHead} hint={askHeadHint} />}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button busy={busy} disabled={!url && !file} onClick={save}>
            {askHead ? "Upload and ask the CSI Head" : "Upload version"}
          </Button>
        </div>
      </div>
    </Modal>
  );
}
