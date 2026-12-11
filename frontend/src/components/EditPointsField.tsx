import { Plus, X } from "lucide-react";

import { Button, TextArea } from "./ui";

export const filledEdits = (edits: string[]) => edits.map((edit) => edit.trim()).filter(Boolean);

/** Any number of separate edit points; each one is tracked on its own. */
export function EditPointsField({ edits, onChange }: { edits: string[]; onChange: (edits: string[]) => void }) {
  const count = filledEdits(edits).length;
  const update = (index: number, value: string) => onChange(edits.map((edit, position) => (position === index ? value : edit)));

  return (
    <div className="space-y-2">
      <div className="flex items-baseline justify-between text-sm">
        <span className="font-medium text-gray-900">Edits (at least one)</span>
        <span className="text-xs text-gray-500">{count === 1 ? "1 edit" : `${count} edits`}</span>
      </div>
      <ol className="space-y-2">
        {edits.map((edit, index) => (
          <li key={index} className="flex items-start gap-2">
            <span className="mt-2 w-5 shrink-0 text-right text-xs font-medium text-gray-500">{index + 1}.</span>
            <TextArea aria-label={`Edit ${index + 1}`} rows={2} value={edit} onChange={(event) => update(index, event.target.value)} placeholder="What should change?" />
            {edits.length > 1 && (
              <button
                type="button"
                aria-label={`Remove edit ${index + 1}`}
                onClick={() => onChange(edits.filter((_, position) => position !== index))}
                className="mt-2 rounded p-1 text-gray-400 hover:bg-gray-100 hover:text-gray-700"
              >
                <X className="size-4" />
              </button>
            )}
          </li>
        ))}
      </ol>
      <Button variant="secondary" onClick={() => onChange([...edits, ""])}>
        <Plus className="size-4" /> Add another edit
      </Button>
    </div>
  );
}
