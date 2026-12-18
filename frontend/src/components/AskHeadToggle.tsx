import { useCan } from "../auth/AuthContext";

/** Coordinators act on their own; this opts in to waiting for the CSI Head's approval. Hidden for the Head. */
export function AskHeadToggle({
  checked,
  onChange,
  hint,
  locked = false,
}: {
  checked: boolean;
  onChange: (checked: boolean) => void;
  hint: string;
  locked?: boolean;
}) {
  const can = useCan();
  if (can("approve_outgoing")) return null;
  return (
    <label className="flex items-start gap-2 rounded-md border border-gray-200 px-3 py-2 text-sm">
      <input
        type="checkbox"
        className="mt-0.5"
        checked={locked ? true : checked}
        disabled={locked}
        onChange={(event) => {
          if (!locked) onChange(event.target.checked);
        }}
      />
      <span>
        <span className="font-medium text-gray-900">Ask the CSI Head to approve first</span>
        <span className="block text-xs text-gray-500">{hint}</span>
      </span>
    </label>
  );
}
