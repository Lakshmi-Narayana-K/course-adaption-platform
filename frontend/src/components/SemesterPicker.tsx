import { CalendarPlus, Check, Search } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useState } from "react";

import { api } from "../api/client";
import type { Term } from "../api/types";
import { formatDate } from "../lib/format";
import { Collapse, EASE_OUT } from "../lib/motion";
import { cx } from "../lib/tremor/cx";
import { errorMessage } from "../lib/useApi";
import { Button, ErrorBanner, Field, Input } from "./ui";

const normalize = (value: string) => value.toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();

export function isRunning(term: Term, today = new Date().toISOString().slice(0, 10)): boolean {
  return term.start_date <= today && today <= term.end_date;
}

/**
 * Search the shared semesters, or add a new one when it isn't there. A semester added here is
 * available to everyone in CSI from then on.
 */
export function SemesterPicker({ semesters, value, onChange, onCreated }: { semesters: Term[]; value: string; onChange: (id: string) => void; onCreated: (semester: Term) => void }) {
  const [query, setQuery] = useState("");
  const [creating, setCreating] = useState(false);
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const needle = normalize(query);
  const words = needle.split(" ").filter(Boolean);
  const shown = semesters.filter((semester) => {
    const haystack = normalize(`${semester.name} ${semester.code}`);
    return words.every((word) => haystack.includes(word));
  });
  const exactMatch = semesters.some((semester) => normalize(semester.name) === needle);

  const openCreate = () => {
    setCreating(true);
    setError(null);
  };

  const create = async () => {
    setBusy(true);
    setError(null);
    try {
      const semester = await api.post<Term>("/terms/", { name: query.trim(), start_date: startDate, end_date: endDate });
      onCreated(semester);
      setCreating(false);
      setQuery("");
      setStartDate("");
      setEndDate("");
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="rounded-md border border-gray-200">
      <div className="flex items-center gap-2 border-b border-gray-100 px-3 py-2">
        <Search className="size-4 text-gray-400" />
        <input
          aria-label="Search semesters"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder="Search or name a new semester, e.g. Odd Semester 2026"
          className="w-full bg-transparent text-sm outline-none placeholder:text-gray-400"
        />
      </div>
      <ul role="listbox" aria-label="Semesters" className="max-h-44 overflow-y-auto py-1">
        <AnimatePresence initial={false}>
          {shown.map((semester) => {
            const selected = semester.id === value;
            return (
              <motion.li key={semester.id} layout initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: 0.15 }}>
                <button
                  type="button"
                  role="option"
                  aria-selected={selected}
                  onClick={() => onChange(semester.id)}
                  className={cx("flex w-full items-center justify-between gap-2 px-3 py-1.5 text-left text-sm", selected ? "bg-blue-50 text-blue-800" : "hover:bg-gray-50")}
                >
                  <span>
                    <span className="font-medium">{semester.name}</span>
                    <span className="ml-2 text-xs text-gray-500">
                      {formatDate(semester.start_date)} – {formatDate(semester.end_date)}
                    </span>
                  </span>
                  <span className="flex items-center gap-2">
                    {isRunning(semester) && <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-[11px] font-medium text-emerald-700">Running</span>}
                    {selected && <Check className="size-4 text-blue-600" />}
                  </span>
                </button>
              </motion.li>
            );
          })}
        </AnimatePresence>
        {!shown.length && <li className="px-3 py-3 text-center text-sm text-gray-500">No semester matches “{query}”.</li>}
      </ul>
      {needle && !exactMatch && !creating && (
        <button type="button" onClick={openCreate} className="flex w-full items-center gap-2 border-t border-gray-100 px-3 py-2 text-left text-sm font-medium text-blue-600 hover:bg-blue-50">
          <CalendarPlus className="size-4" /> Create semester “{query.trim()}”
        </button>
      )}
      <Collapse open={creating}>
        <motion.div initial={{ y: -4 }} animate={{ y: 0 }} transition={{ duration: 0.2, ease: EASE_OUT }} className="space-y-3 border-t border-gray-100 bg-gray-50/60 p-3">
          <ErrorBanner message={error} />
          <p className="text-xs text-gray-600">
            New semester <span className="font-semibold text-gray-900">{query.trim()}</span>. Everyone in CSI can pick it once it's created. Approximate dates are fine.
          </p>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Starts">
              <Input type="date" value={startDate} onChange={(event) => setStartDate(event.target.value)} />
            </Field>
            <Field label="Ends">
              <Input type="date" value={endDate} min={startDate || undefined} onChange={(event) => setEndDate(event.target.value)} />
            </Field>
          </div>
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setCreating(false)}>
              Cancel
            </Button>
            <Button busy={busy} disabled={!query.trim() || !startDate || !endDate} onClick={() => void create()}>
              Create semester
            </Button>
          </div>
        </motion.div>
      </Collapse>
    </div>
  );
}
