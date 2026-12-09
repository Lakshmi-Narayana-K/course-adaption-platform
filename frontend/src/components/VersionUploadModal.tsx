import { useState } from "react";

import { api, toFormData } from "../api/client";
import type { ChangeRequest, CourseVersion } from "../api/types";
import { errorMessage } from "../lib/useApi";
import { Button, ErrorBanner, Field, Input, Modal, TextArea } from "./ui";

/**
 * Format-agnostic version upload: a link, a file of any type, or both.
 * Base versions post to the course; adapted versions post to the rollout.
 */
export function VersionUploadModal({
  open,
  onClose,
  onSaved,
  endpoint,
  mode,
  openRequests = [],
}: {
  open: boolean;
  onClose: () => void;
  onSaved: (version: CourseVersion) => void;
  endpoint: string;
  mode: "base" | "adapted";
  openRequests?: ChangeRequest[];
}) {
  const [label, setLabel] = useState("");
  const [url, setUrl] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [contentHours, setContentHours] = useState("");
  const [selfLearningHours, setSelfLearningHours] = useState("");
  const [changelog, setChangelog] = useState("");
  const [publish, setPublish] = useState(true);
  const [deviation, setDeviation] = useState(false);
  const [deviationSummary, setDeviationSummary] = useState("");
  const [resolves, setResolves] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const toggleResolve = (id: string) =>
    setResolves((current) => (current.includes(id) ? current.filter((value) => value !== id) : [...current, id]));

  const save = async () => {
    setBusy(true);
    setError(null);
    try {
      const values: Record<string, unknown> = {
        version_label: label,
        artifact_url: url,
        artifact_file: file,
        content_hours: contentHours,
        self_learning_hours: selfLearningHours,
        changelog,
      };
      if (mode === "base") values.publish = publish;
      if (mode === "adapted") {
        values.is_deviation_from_base = deviation;
        values.deviation_summary = deviationSummary;
        values.resolves_change_request_ids = resolves;
      }
      const version = await api.post<CourseVersion>(endpoint, toFormData(values));
      onSaved(version);
      onClose();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal open={open} title={mode === "base" ? "Upload base version" : "Attach adapted version"} onClose={onClose} wide>
      <div className="space-y-3">
        <ErrorBanner message={error} />
        <p className="text-xs text-slate-500">
          Provide a link (Drive, Docs, LMS) or upload a file in any format. Published versions are immutable; changes need a new version.
        </p>
        <div className="grid grid-cols-3 gap-3">
          <Field label="Version label">
            <Input value={label} onChange={(event) => setLabel(event.target.value)} placeholder={mode === "base" ? "v1.0" : "v1.1"} />
          </Field>
          <Field label="Content hours">
            <Input type="number" min="0" step="0.5" value={contentHours} onChange={(event) => setContentHours(event.target.value)} />
          </Field>
          <Field label="Self-learning hours">
            <Input type="number" min="0" step="0.5" value={selfLearningHours} onChange={(event) => setSelfLearningHours(event.target.value)} />
          </Field>
        </div>
        <Field label="Link">
          <Input type="url" value={url} onChange={(event) => setUrl(event.target.value)} placeholder="https://" />
        </Field>
        <Field label="File (any format)">
          <input type="file" aria-label="Artifact file" onChange={(event) => setFile(event.target.files?.[0] ?? null)} className="text-sm" />
        </Field>
        <Field label="Changelog">
          <TextArea value={changelog} onChange={(event) => setChangelog(event.target.value)} />
        </Field>
        {mode === "base" && (
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={publish} onChange={(event) => setPublish(event.target.checked)} />
            Publish now (uncheck to save as draft)
          </label>
        )}
        {mode === "adapted" && (
          <>
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={deviation} onChange={(event) => setDeviation(event.target.checked)} />
              This version deviates from the base curriculum
            </label>
            {deviation && (
              <Field label="Deviation summary">
                <TextArea value={deviationSummary} onChange={(event) => setDeviationSummary(event.target.value)} />
              </Field>
            )}
            {openRequests.length > 0 && (
              <Field label="Resolves change requests">
                <div className="space-y-1 rounded-md border border-slate-200 p-2">
                  {openRequests.map((request) => (
                    <label key={request.id} className="flex items-center gap-2 text-sm">
                      <input type="checkbox" checked={resolves.includes(request.id)} onChange={() => toggleResolve(request.id)} />
                      <span className="font-medium">{request.reference_code}</span>
                      <span className="truncate text-slate-500">{request.description}</span>
                    </label>
                  ))}
                </div>
              </Field>
            )}
          </>
        )}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button busy={busy} disabled={!label || (!url && !file)} onClick={save}>
            Save version
          </Button>
        </div>
      </div>
    </Modal>
  );
}
