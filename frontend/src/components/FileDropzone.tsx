import { FileText, UploadCloud, X } from "lucide-react";
import { useRef, useState } from "react";

import { cx } from "../lib/tremor/cx";

function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

/** `accept` extensions (".docx") a dropped file must match; MIME types are left to the picker. */
function matchesAccept(file: File, accept?: string): boolean {
  const extensions = (accept ?? "").split(",").map((item) => item.trim().toLowerCase()).filter((item) => item.startsWith("."));
  return !extensions.length || extensions.some((extension) => file.name.toLowerCase().endsWith(extension));
}

/** Drag a file in or browse for one; the chosen file shows as a removable chip. */
export function FileDropzone({
  file,
  onChange,
  accept,
  label,
  hint,
}: {
  file: File | null;
  onChange: (file: File | null) => void;
  accept?: string;
  /** Accessible name of the hidden file input. */
  label: string;
  /** What can be dropped, e.g. "Word file (.docx)". */
  hint: string;
}) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const choose = (next: File | undefined) => {
    if (!next) return;
    if (!matchesAccept(next, accept)) {
      setError(`${next.name} isn't a ${hint}.`);
      return;
    }
    setError(null);
    onChange(next);
  };

  const clear = () => {
    onChange(null);
    if (inputRef.current) inputRef.current.value = "";
  };

  return (
    <div>
      <input ref={inputRef} type="file" accept={accept} aria-label={label} className="sr-only" tabIndex={-1} onChange={(event) => choose(event.target.files?.[0])} />
      {file ? (
        <div className="flex items-center gap-3 rounded-md border border-gray-200 bg-gray-50 px-3 py-2">
          <span className="flex size-8 shrink-0 items-center justify-center rounded-md bg-blue-50 text-blue-600">
            <FileText className="size-4" />
          </span>
          <div className="min-w-0 flex-1">
            <div className="truncate text-sm font-medium text-gray-900">{file.name}</div>
            <div className="text-xs text-gray-500">{formatSize(file.size)}</div>
          </div>
          <button type="button" onClick={() => inputRef.current?.click()} className="text-xs font-medium text-blue-600 hover:underline">
            Replace
          </button>
          <button type="button" aria-label={`Remove ${file.name}`} onClick={clear} className="rounded p-1 text-gray-400 hover:bg-gray-200 hover:text-gray-700">
            <X className="size-4" />
          </button>
        </div>
      ) : (
        <button
          type="button"
          onClick={() => inputRef.current?.click()}
          onDragOver={(event) => {
            event.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(event) => {
            event.preventDefault();
            setDragging(false);
            choose(event.dataTransfer.files?.[0]);
          }}
          className={cx(
            "flex w-full flex-col items-center gap-1 rounded-md border-2 border-dashed px-4 py-5 text-sm transition-colors",
            dragging ? "border-blue-400 bg-blue-50" : "border-gray-300 hover:border-gray-400 hover:bg-gray-50",
          )}
        >
          <UploadCloud className={cx("size-6", dragging ? "text-blue-500" : "text-gray-400")} />
          <span className="text-gray-700">
            Drop a file here or <span className="font-medium text-blue-600">browse</span>
          </span>
          <span className="text-xs text-gray-500">{hint}</span>
        </button>
      )}
      {error && <p className="mt-1 text-xs text-red-600">{error}</p>}
    </div>
  );
}
