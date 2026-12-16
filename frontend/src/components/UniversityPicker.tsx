import { Search, X } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useMemo, useState } from "react";

import type { University } from "../api/types";
import { Collapse, DisclosureButton } from "../lib/motion";
import { Badge } from "./ui";

const VISIBLE_CHIPS = 8;

function matches(university: University, query: string): boolean {
  const haystack = `${university.code} ${university.name} ${university.location}`.toLowerCase();
  return query
    .toLowerCase()
    .split(/\s+/)
    .every((word) => haystack.includes(word));
}

/** Multi-select built for dozens of universities: search, bulk select of the filtered list, and chips for the selection. */
export function UniversityPicker({
  universities,
  alreadyShared,
  selected,
  onChange,
  ready = true,
}: {
  universities: University[];
  alreadyShared: Set<string>;
  selected: string[];
  onChange: (ids: string[]) => void;
  /** When false, parent has not picked a semester yet. */
  ready?: boolean;
}) {
  const [query, setQuery] = useState("");
  const [showShared, setShowShared] = useState(false);

  const available = useMemo(() => universities.filter((university) => !alreadyShared.has(university.id)), [universities, alreadyShared]);
  const shared = useMemo(() => universities.filter((university) => alreadyShared.has(university.id)), [universities, alreadyShared]);
  const shown = useMemo(() => available.filter((university) => matches(university, query.trim())), [available, query]);
  const selectedSet = new Set(selected);
  const chosen = available.filter((university) => selectedSet.has(university.id));
  const allShownSelected = shown.length > 0 && shown.every((university) => selectedSet.has(university.id));

  const toggle = (id: string) => onChange(selectedSet.has(id) ? selected.filter((value) => value !== id) : [...selected, id]);
  const selectShown = () => onChange([...new Set([...selected, ...shown.map((university) => university.id)])]);
  const clear = () => onChange([]);

  if (!ready) {
    return (
      <p className="rounded-md border border-dashed border-gray-200 px-3 py-4 text-center text-sm text-gray-500">
        Choose a semester above, then pick universities.
      </p>
    );
  }

  return (
    <div className="rounded-md border border-gray-200">
      <div className="space-y-2 border-b border-gray-100 p-2">
        <div className="relative">
          <Search className="pointer-events-none absolute left-2.5 top-1/2 size-4 -translate-y-1/2 text-gray-400" />
          <input
            aria-label="Search universities"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Search by code, name or location"
            className="w-full rounded-md border border-gray-300 py-1.5 pl-8 pr-2 text-sm outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-200"
          />
        </div>
        <div className="flex items-center gap-3 text-xs">
          <span className="font-medium text-gray-700">{selected.length} selected</span>
          <button type="button" onClick={selectShown} disabled={!shown.length || allShownSelected} className="text-blue-600 hover:underline disabled:text-gray-400 disabled:no-underline">
            Select all shown ({shown.length})
          </button>
          {selected.length > 0 && (
            <button type="button" onClick={clear} className="text-gray-500 hover:underline">
              Clear
            </button>
          )}
        </div>
        {chosen.length > 0 && (
          <div className="flex flex-wrap gap-1" aria-label="Selected universities">
            <AnimatePresence initial={false}>
              {chosen.slice(0, VISIBLE_CHIPS).map((university) => (
                <motion.span
                  key={university.id}
                  layout
                  initial={{ opacity: 0, scale: 0.9 }}
                  animate={{ opacity: 1, scale: 1 }}
                  exit={{ opacity: 0, scale: 0.9 }}
                  className="inline-flex items-center gap-1 rounded-full bg-blue-50 py-0.5 pl-2 pr-1 text-xs font-medium text-blue-700"
                >
                  {university.code}
                  <button type="button" aria-label={`Remove ${university.code}`} onClick={() => toggle(university.id)} className="rounded-full p-0.5 hover:bg-blue-100">
                    <X className="size-3" />
                  </button>
                </motion.span>
              ))}
            </AnimatePresence>
            {chosen.length > VISIBLE_CHIPS && <span className="py-0.5 text-xs text-gray-500">+{chosen.length - VISIBLE_CHIPS} more</span>}
          </div>
        )}
      </div>

      <ul className="max-h-64 divide-y divide-gray-50 overflow-y-auto" aria-label="Universities">
        {shown.map((university) => (
          <li key={university.id}>
            <label className="flex cursor-pointer items-start gap-2 px-3 py-2 text-sm hover:bg-gray-50">
              <input type="checkbox" className="mt-0.5" checked={selectedSet.has(university.id)} onChange={() => toggle(university.id)} />
              <span className="min-w-0 flex-1">
                <span className="font-medium text-gray-900">{university.code}</span> · {university.name}
                <span className="block text-xs text-gray-500">
                  {[university.location, university.default_coordinator && `Coordinator: ${university.default_coordinator.full_name}`].filter(Boolean).join(" · ")}
                </span>
              </span>
              {!university.portal_login_enabled && <Badge tone="amber">No portal: CSI acts on behalf</Badge>}
            </label>
          </li>
        ))}
        {!shown.length && <li className="px-3 py-4 text-center text-sm text-gray-500">{available.length ? "No university matches your search." : "Already raised for every university this semester."}</li>}
      </ul>

      {shared.length > 0 && (
        <div className="border-t border-gray-100 px-3 py-2 text-xs text-gray-500">
          <DisclosureButton open={showShared} onToggle={() => setShowShared((value) => !value)} className="text-xs">

            {shared.length} already shared for this semester
          </DisclosureButton>
          <Collapse open={showShared}>
            <p className="pt-1">{shared.map((university) => university.code).join(", ")}</p>
          </Collapse>
        </div>
      )}
    </div>
  );
}
