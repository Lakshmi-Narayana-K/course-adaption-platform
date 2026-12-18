import { CalendarDays, Copy, Pencil } from "lucide-react";
import { motion } from "motion/react";
import { useMemo, useState } from "react";

import { api } from "../api/client";
import type { Batch, Term, University, UniversityTermCalendar } from "../api/types";
import { useCan } from "../auth/AuthContext";
import { isRunning } from "../components/SemesterPicker";
import { useToast } from "../components/Toast";
import {
  Badge,
  Button,
  Card,
  EmptyState,
  ErrorBanner,
  Field,
  Input,
  Modal,
  PageHeader,
  Select,
  Spinner,
  Table,
  Td,
  TextArea,
} from "../components/ui";
import { formatDate } from "../lib/format";
import { staggerIn } from "../lib/motion";
import { errorMessage, useApi } from "../lib/useApi";

/** Per-university batch-semester (or legacy term) teaching calendars driving automated LTP slot feasibility (#15, #36). */
export function TermCalendarsPage() {
  const can = useCan();
  const toast = useToast();
  const canEdit = can("manage_calendars");
  const batches = useApi(() => api.get<Batch[]>("/batches/"), []);
  const terms = useApi(() => api.get<Term[]>("/terms/"), []);
  const universities = useApi(() => api.get<University[]>("/universities/"), []);

  const [mode, setMode] = useState<"batch" | "term">("batch");
  const [selectedBatchId, setSelectedBatchId] = useState("");
  const [selectedSem, setSelectedSem] = useState("");
  const [selectedTermId, setSelectedTermId] = useState("");
  const [copyingFor, setCopyingFor] = useState<University | null>(null);

  const activeBatch = useMemo(() => {
    const list = batches.data ?? [];
    if (!list.length) return null;
    return list.find((b) => b.id === selectedBatchId) ?? list.find((b) => b.universities.length > 0) ?? list[0];
  }, [batches.data, selectedBatchId]);

  const activeSemNumber = useMemo(() => {
    if (!activeBatch) return null;
    const parsed = Number(selectedSem);
    if (parsed >= 1 && parsed <= activeBatch.total_semesters) return parsed;
    return activeBatch.current_semester_number;
  }, [activeBatch, selectedSem]);

  const activeSemObj = useMemo(
    () => activeBatch?.semesters.find((s) => s.semester_number === activeSemNumber) ?? null,
    [activeBatch, activeSemNumber],
  );

  const defaultTerm = useMemo(
    () => (terms.data ?? []).find((item) => isRunning(item)) ?? terms.data?.[0],
    [terms.data],
  );
  const activeTermId = selectedTermId || defaultTerm?.id || "";
  const activeTerm = (terms.data ?? []).find((item) => item.id === activeTermId) ?? null;

  const effectiveMode: "batch" | "term" = mode === "batch" && activeBatch ? "batch" : "term";

  const calendars = useApi(
    () => {
      if (effectiveMode === "batch" && activeBatch && activeSemNumber) {
        return api.get<UniversityTermCalendar[]>("/term-calendars/", {
          batch: activeBatch.id,
          semester_number: activeSemNumber,
        });
      }
      if (effectiveMode === "term" && activeTermId) {
        return api.get<UniversityTermCalendar[]>("/term-calendars/", { term: activeTermId });
      }
      return Promise.resolve([]);
    },
    [effectiveMode, activeBatch?.id, activeSemNumber, activeTermId],
  );

  const [editing, setEditing] = useState<{
    university: University;
    calendar: UniversityTermCalendar | null;
  } | null>(null);

  const calendarByUniversity = useMemo(() => {
    const map = new Map<string, UniversityTermCalendar>();
    for (const cal of calendars.data ?? []) {
      map.set(cal.university.id, cal);
    }
    return map;
  }, [calendars.data]);

  const visibleUniversities = useMemo(() => {
    const all = universities.data ?? [];
    if (effectiveMode === "batch" && activeBatch && activeBatch.universities.length > 0) {
      const ids = new Set(activeBatch.universities.map((u) => u.id));
      return all.filter((u) => ids.has(u.id));
    }
    return all;
  }, [universities.data, effectiveMode, activeBatch]);

  const loading = (batches.loading && !batches.data) || (terms.loading && !terms.data) || (universities.loading && !universities.data);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Term calendars"
        subtitle="Configure each university's batch-semester dates, working days per week, exam prep breaks, and buffer slots for automated slot feasibility."
      />
      <ErrorBanner message={batches.error ?? terms.error ?? universities.error ?? calendars.error} />
      <Card
        title={
          effectiveMode === "batch" && activeSemObj
            ? activeSemObj.label_with_dates
            : activeTerm
              ? `${activeTerm.name} (${activeTerm.code})`
              : "Select a batch & semester"
        }
        actions={
          <div className="flex flex-wrap items-center gap-2">
            {(batches.data?.length ?? 0) > 0 && (
              <Select
                aria-label="Calendar mode"
                className="w-36"
                value={effectiveMode}
                onChange={(e) => setMode(e.target.value as "batch" | "term")}
                options={[
                  { value: "batch", label: "By batch" },
                  { value: "term", label: "Legacy terms" },
                ]}
              />
            )}
            {effectiveMode === "batch" && activeBatch ? (
              <>
                <Select
                  aria-label="Batch"
                  className="w-52"
                  value={activeBatch.id}
                  onChange={(e) => {
                    setSelectedBatchId(e.target.value);
                    setSelectedSem("");
                  }}
                  options={(batches.data ?? []).map((b) => ({ value: b.id, label: b.display_name }))}
                />
                <Select
                  aria-label="Semester"
                  className="w-44"
                  value={String(activeSemNumber ?? "")}
                  onChange={(e) => setSelectedSem(e.target.value)}
                  options={activeBatch.semesters.map((s) => ({
                    value: String(s.semester_number),
                    label: `Sem ${s.semester_number}${s.is_current ? " (Current)" : s.is_next ? " (Next)" : ""}`,
                  }))}
                />
              </>
            ) : (
              (terms.data?.length ?? 0) > 0 && (
                <Select
                  aria-label="Semester"
                  className="w-56"
                  value={activeTermId}
                  onChange={(event) => setSelectedTermId(event.target.value)}
                  options={(terms.data ?? []).map((item) => ({ value: item.id, label: item.name }))}
                />
              )
            )}
          </div>
        }
      >
        {loading || (calendars.loading && !calendars.data) ? (
          <Spinner />
        ) : visibleUniversities.length ? (
          <Table
            headers={[
              "University",
              "Semester window",
              "Days / wk",
              "Deductions",
              "Net teaching",
              "Buffer slots",
              "Notes",
              ...(canEdit ? [""] : []),
            ]}
          >
            {visibleUniversities.map((university, index) => {
              const cal = calendarByUniversity.get(university.id) ?? null;
              return (
                <motion.tr key={university.id} {...staggerIn(index)} className="hover:bg-gray-50">
                  <Td>
                    <div className="font-medium text-gray-900">{university.code}</div>
                    <div className="text-xs text-gray-500">{university.name}</div>
                  </Td>
                  <Td className="whitespace-nowrap text-xs">
                    {cal ? (
                      <span>
                        {formatDate(cal.start_date)} – {formatDate(cal.end_date)}
                      </span>
                    ) : (
                      <Badge tone="amber">Not configured</Badge>
                    )}
                  </Td>
                  <Td className="text-xs">
                    {cal ? `${cal.teaching_days_per_week} days/wk` : "—"}
                  </Td>
                  <Td className="text-xs text-gray-600">
                    {cal ? `${cal.exam_prep_days} exam + ${cal.excluded_days} excl.` : "—"}
                  </Td>
                  <Td className="whitespace-nowrap text-xs">
                    {cal ? (
                      <span>
                        <strong className="text-gray-900">{cal.net_teaching_days}d</strong>{" "}
                        <span className="text-gray-500">({cal.teaching_weeks} wks)</span>
                      </span>
                    ) : (
                      "—"
                    )}
                  </Td>
                  <Td className="text-xs font-medium text-gray-900">
                    {cal ? `+${cal.buffer_slots}` : "—"}
                  </Td>
                  <Td className="max-w-xs text-xs text-gray-500">{cal?.notes || "—"}</Td>
                  {canEdit && (
                    <Td className="text-right">
                      <div className="flex justify-end gap-1.5">
                        {effectiveMode === "batch" && activeBatch && activeSemNumber && (batches.data?.length ?? 0) > 1 && (
                          <Button variant="ghost" onClick={() => setCopyingFor(university)} title="Copy calendar from another batch">
                            <Copy className="size-3.5" /> Copy
                          </Button>
                        )}
                        <Button
                          variant={cal ? "secondary" : "primary"}
                          onClick={() => setEditing({ university, calendar: cal })}
                        >
                          {cal ? (
                            <>
                              <Pencil className="size-3.5" /> Edit
                            </>
                          ) : (
                            <>
                              <CalendarDays className="size-3.5" /> Configure
                            </>
                          )}
                        </Button>
                      </div>
                    </Td>
                  )}
                </motion.tr>
              );
            })}
          </Table>
        ) : (
          <EmptyState>No universities configured yet.</EmptyState>
        )}
      </Card>

      {editing && (effectiveMode === "batch" ? Boolean(activeBatch && activeSemNumber) : Boolean(activeTerm)) && (
        <CalendarModal
          university={editing.university}
          term={effectiveMode === "term" ? activeTerm : null}
          batch={effectiveMode === "batch" ? activeBatch : null}
          semesterNumber={effectiveMode === "batch" ? activeSemNumber : null}
          semesterDates={activeSemObj ? { start_date: activeSemObj.start_date, end_date: activeSemObj.end_date } : null}
          calendar={editing.calendar}
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null);
            toast("Calendar saved.");
            void calendars.reload();
          }}
        />
      )}

      {copyingFor && activeBatch && activeSemNumber && (
        <CopyCalendarModal
          university={copyingFor}
          targetBatch={activeBatch}
          targetSemester={activeSemNumber}
          batches={batches.data ?? []}
          onClose={() => setCopyingFor(null)}
          onCopied={() => {
            setCopyingFor(null);
            toast("Calendar copied.");
            void calendars.reload();
          }}
        />
      )}
    </div>
  );
}

function CopyCalendarModal({
  university,
  targetBatch,
  targetSemester,
  batches,
  onClose,
  onCopied,
}: {
  university: University;
  targetBatch: Batch;
  targetSemester: number;
  batches: Batch[];
  onClose: () => void;
  onCopied: () => void;
}) {
  const otherBatches = batches.filter((b) => b.id !== targetBatch.id);
  const [sourceBatchId, setSourceBatchId] = useState(otherBatches[0]?.id ?? targetBatch.id);
  const sourceBatch = batches.find((b) => b.id === sourceBatchId);
  const [sourceSem, setSourceSem] = useState(String(sourceBatch?.current_semester_number ?? 1));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const copy = async () => {
    setBusy(true);
    setError(null);
    try {
      await api.post("/term-calendars/copy/", {
        university_id: university.id,
        source_batch_id: sourceBatchId,
        source_semester_number: Number(sourceSem),
        target_batch_id: targetBatch.id,
        target_semester_number: targetSemester,
      });
      onCopied();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal open title={`Copy calendar to ${university.code} · ${targetBatch.name} · Sem ${targetSemester}`} onClose={onClose}>
      <div className="space-y-3">
        <Field label="Copy from batch">
          <Select
            aria-label="Source batch"
            value={sourceBatchId}
            onChange={(e) => {
              setSourceBatchId(e.target.value);
              const next = batches.find((b) => b.id === e.target.value);
              if (next) setSourceSem(String(next.current_semester_number));
              setError(null);
            }}
            options={batches.map((b) => ({ value: b.id, label: b.display_name }))}
          />
        </Field>
        <Field label="Copy from semester">
          <Select
            aria-label="Source semester"
            value={sourceSem}
            onChange={(e) => {
              setSourceSem(e.target.value);
              setError(null);
            }}
            options={(sourceBatch?.semesters ?? []).map((s) => ({
              value: String(s.semester_number),
              label: `Sem ${s.semester_number}${s.is_current ? " (Current)" : ""}`,
            }))}
          />
        </Field>
        <ErrorBanner message={error} />
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button busy={busy} onClick={() => void copy()}>
            Copy calendar
          </Button>
        </div>
      </div>
    </Modal>
  );
}

function CalendarModal({
  university,
  term,
  batch,
  semesterNumber,
  semesterDates,
  calendar,
  onClose,
  onSaved,
}: {
  university: University;
  term: Term | null;
  batch: Batch | null;
  semesterNumber: number | null;
  semesterDates: { start_date: string; end_date: string } | null;
  calendar: UniversityTermCalendar | null;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [startDate, setStartDate] = useState(calendar?.start_date ?? semesterDates?.start_date ?? term?.start_date ?? "");
  const [endDate, setEndDate] = useState(calendar?.end_date ?? semesterDates?.end_date ?? term?.end_date ?? "");
  const [daysPerWeek, setDaysPerWeek] = useState(String(calendar?.teaching_days_per_week ?? 5));
  const [examPrepDays, setExamPrepDays] = useState(String(calendar?.exam_prep_days ?? 10));
  const [excludedDays, setExcludedDays] = useState(String(calendar?.excluded_days ?? 4));
  const [bufferSlots, setBufferSlots] = useState(String(calendar?.buffer_slots ?? 4));
  const [notes, setNotes] = useState(calendar?.notes ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const dateInvalid = endDate < startDate;
  const rawDays = useMemo(() => {
    if (dateInvalid || !startDate || !endDate) return 0;
    const start = new Date(startDate);
    const end = new Date(endDate);
    const teachingDaysPerWeek = Math.min(6, Math.max(1, Number.parseInt(daysPerWeek, 10) || 5));
    let count = 0;
    for (let cursor = new Date(start); cursor <= end; cursor.setDate(cursor.getDate() + 1)) {
      if (cursor.getDay() < teachingDaysPerWeek) count += 1;
    }
    return count;
  }, [startDate, endDate, daysPerWeek, dateInvalid]);
  const netTeaching = Math.max(
    0,
    rawDays - Math.max(0, Number.parseInt(examPrepDays, 10) || 0) - Math.max(0, Number.parseInt(excludedDays, 10) || 0),
  );
  const teachingWeeks = (Number.parseInt(daysPerWeek, 10) || 5) > 0 ? (netTeaching / (Number.parseInt(daysPerWeek, 10) || 5)).toFixed(1) : "0";

  const save = async () => {
    if (dateInvalid) {
      setError("End date must be on or after the start date.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await api.put("/term-calendars/", {
        university_id: university.id,
        ...(batch && semesterNumber
          ? { batch_id: batch.id, semester_number: semesterNumber }
          : term
            ? { term_id: term.id }
            : {}),
        start_date: startDate,
        end_date: endDate,
        teaching_days_per_week: Number.parseInt(daysPerWeek, 10) || 5,
        exam_prep_days: Math.max(0, Number.parseInt(examPrepDays, 10) || 0),
        excluded_days: Math.max(0, Number.parseInt(excludedDays, 10) || 0),
        buffer_slots: Math.max(0, Number.parseInt(bufferSlots, 10) || 0),
        notes: notes.trim(),
      });
      onSaved();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal
      open
      title={`${university.code} · ${batch && semesterNumber ? `${batch.name} · Sem ${semesterNumber}` : (term?.name ?? "")} calendar`}
      onClose={onClose}
      wide
    >
      <div className="space-y-3">
        <ErrorBanner message={error} />
        <p className="text-xs text-gray-500">
          Global program holidays are automatically deducted from working days between the start and end dates.
        </p>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Semester start date">
            <Input type="date" value={startDate} onChange={(event) => setStartDate(event.target.value)} />
          </Field>
          <Field label="Semester end date" error={dateInvalid ? "Must be on or after the start date." : null}>
            <Input type="date" value={endDate} onChange={(event) => setEndDate(event.target.value)} />
          </Field>
        </div>
        <div className="rounded-md border border-blue-100 bg-blue-50/50 px-3 py-2 text-xs text-gray-700">
          <strong className="text-gray-900">Preview: </strong>
          {dateInvalid ? "Fix the date range to see teaching days." : (
            <>
              {rawDays} working days in range → <strong>{netTeaching}</strong> net teaching days (
              {teachingWeeks} weeks at {daysPerWeek} days/wk) · buffer slots: {bufferSlots || 0}
            </>
          )}
        </div>
        <div className="grid gap-3 sm:grid-cols-4">
          <Field label="Teaching days / wk">
            <Select
              aria-label="Teaching days per week"
              value={daysPerWeek}
              onChange={(event) => setDaysPerWeek(event.target.value)}
              options={[
                { value: "5", label: "5 (Mon–Fri)" },
                { value: "6", label: "6 (Mon–Sat)" },
              ]}
            />
          </Field>
          <Field label="Exam prep days">
            <Input
              type="number"
              min={0}
              max={120}
              value={examPrepDays}
              onChange={(event) => setExamPrepDays(event.target.value)}
            />
          </Field>
          <Field label="Excluded days" hint="Fests / breaks">
            <Input
              type="number"
              min={0}
              max={120}
              value={excludedDays}
              onChange={(event) => setExcludedDays(event.target.value)}
            />
          </Field>
          <Field label="Buffer slots" hint="Extra classes">
            <Input
              type="number"
              min={0}
              max={100}
              value={bufferSlots}
              onChange={(event) => setBufferSlots(event.target.value)}
            />
          </Field>
        </div>
        <Field label="Notes (optional)">
          <TextArea
            value={notes}
            onChange={(event) => setNotes(event.target.value)}
            placeholder="e.g. Mid-sem exam break Oct 12–17; Dean approved 4 Saturday buffer slots"
          />
        </Field>
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button busy={busy} disabled={!startDate || !endDate} onClick={() => void save()}>
            Save calendar
          </Button>
        </div>
      </div>
    </Modal>
  );
}
