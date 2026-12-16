import { useEffect, useState } from "react";

import { api, toFormData } from "../api/client";
import type { CourseVersion } from "../api/types";
import { fetchGoogleDocumentTitle, googleDocumentId } from "../lib/googleDoc";
import { errorMessage } from "../lib/useApi";
import { AskHeadToggle } from "./AskHeadToggle";
import { FileDropzone } from "./FileDropzone";
import { Button, ErrorBanner, Field, Input, Modal, TextArea } from "./ui";

type Tab = "google" | "word";

/** Uploads the next version via Google link or Word file (separate tabs). */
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
  askHeadHint?: string;
  onClose: () => void;
  onSaved: (version: CourseVersion) => void | Promise<void>;
}) {
  const [tab, setTab] = useState<Tab>("google");
  const [url, setUrl] = useState("");
  const [linkTitle, setLinkTitle] = useState<string | null>(null);
  const [linkTitleBusy, setLinkTitleBusy] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [notes, setNotes] = useState("");
  const [askHead, setAskHead] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (tab !== "google" || !googleDocumentId(url)) {
      setLinkTitle(null);
      return;
    }
    const handle = window.setTimeout(() => {
      setLinkTitleBusy(true);
      void fetchGoogleDocumentTitle(url)
        .then((title) => setLinkTitle(title))
        .finally(() => setLinkTitleBusy(false));
    }, 400);
    return () => window.clearTimeout(handle);
  }, [url, tab]);

  const canSave = tab === "google" ? Boolean(url.trim()) : Boolean(file);

  const save = async () => {
    setBusy(true);
    setError(null);
    try {
      const version = await api.post<CourseVersion>(
        endpoint,
        toFormData({
          artifact_url: tab === "google" ? url : "",
          artifact_file: tab === "word" ? file : null,
          notes,
          ...(askHeadHint && { ask_csi_head: askHead }),
        }),
      );
      setUrl("");
      setFile(null);
      setNotes("");
      setAskHead(false);
      setTab("google");
      await Promise.resolve(onSaved(version));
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
        <div className="flex gap-1 rounded-lg border border-gray-200 bg-gray-50 p-1 text-sm">
          <button
            type="button"
            className={`flex-1 rounded-md px-3 py-1.5 ${tab === "google" ? "bg-white font-medium shadow-sm" : "text-gray-600"}`}
            onClick={() => setTab("google")}
          >
            Google link
          </button>
          <button
            type="button"
            className={`flex-1 rounded-md px-3 py-1.5 ${tab === "word" ? "bg-white font-medium shadow-sm" : "text-gray-600"}`}
            onClick={() => setTab("word")}
          >
            Word file
          </button>
        </div>
        {tab === "google" ? (
          <>
            <Field label="Google Docs link">
              <Input
                type="url"
                value={url}
                onChange={(event) => setUrl(event.target.value)}
                placeholder="https://docs.google.com/document/d/…"
              />
            </Field>
            {googleDocumentId(url) && (
              <p className="text-xs text-gray-600">
                {linkTitleBusy && "Checking document title…"}
                {!linkTitleBusy && linkTitle && (
                  <>
                    <span className="font-medium text-gray-900">Document: </span>
                    {linkTitle}
                  </>
                )}
                {!linkTitleBusy && !linkTitle && (
                  <span className="text-amber-800">
                    Could not read the title. Confirm the link opens in your browser. If CSI cannot preview it, share the Google Doc with
                    the NIAT service account or switch viewers to “Anyone with the link”.
                  </span>
                )}
              </p>
            )}
          </>
        ) : (
          <FileDropzone
            file={file}
            onChange={setFile}
            accept=".docx,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            label="Document file"
            hint="Word file (.docx)"
          />
        )}
        <Field label="What changed">
          <TextArea value={notes} onChange={(event) => setNotes(event.target.value)} placeholder="e.g. Moved Graphs before Trees" />
        </Field>
        {askHeadHint && <AskHeadToggle checked={askHead} onChange={setAskHead} hint={askHeadHint} />}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button busy={busy} disabled={!canSave} onClick={() => void save()}>
            {askHead ? "Upload and ask the CSI Head" : "Upload version"}
          </Button>
        </div>
      </div>
    </Modal>
  );
}