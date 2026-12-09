import { useState } from "react";

import { api, toFormData } from "../api/client";
import type { CourseVersion } from "../api/types";
import { errorMessage } from "../lib/useApi";
import { Button, ErrorBanner, Field, Input, Modal, TextArea } from "./ui";

/** Uploads the next version of the course document as a link, a file, or both. */
export function VersionUploadModal({
  open,
  title,
  hint,
  endpoint,
  onClose,
  onSaved,
}: {
  open: boolean;
  title: string;
  hint?: string;
  endpoint: string;
  onClose: () => void;
  onSaved: (version: CourseVersion) => void;
}) {
  const [url, setUrl] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [notes, setNotes] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const save = async () => {
    setBusy(true);
    setError(null);
    try {
      const version = await api.post<CourseVersion>(endpoint, toFormData({ artifact_url: url, artifact_file: file, notes }));
      setUrl("");
      setFile(null);
      setNotes("");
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
        <Field label="Or upload a Word file (.docx)">
          <input
            type="file"
            accept=".docx,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            aria-label="Document file"
            onChange={(event) => setFile(event.target.files?.[0] ?? null)} className="text-sm" />
        </Field>
        <Field label="What changed">
          <TextArea value={notes} onChange={(event) => setNotes(event.target.value)} placeholder="e.g. Moved Graphs before Trees" />
        </Field>
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button busy={busy} disabled={!url && !file} onClick={save}>
            Upload version
          </Button>
        </div>
      </div>
    </Modal>
  );
}
