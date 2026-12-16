import { CalendarDays, Pencil } from "lucide-react";
import { motion } from "motion/react";
import { useMemo, useState } from "react";

import { api } from "../api/client";
import type { Term, University, UniversityTermCalendar } from "../api/types";
import { useCan } from "../auth/AuthContext";
import { isRunning } from "../components/SemesterPicker";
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

/** Per-university semester teaching calendars driving automated LTP slot feasibility. */
export function TermCalendarsPage() {
  const can = useCan();
  const canEdit = can("manage_rollouts");
  const terms = useApi(() => api.get<Term[]>("/terms/"), []);
  const universities = useApi(() => api.get<University[]>("/universities/"), []);
  const [selectedTermId, setSelectedTermId] = useState("");
  const defaultTerm = useMemo(
    () => (terms.data ?? []).find((item) => isRunning(item)) ?? terms.data?.[0],
    [terms.data],
  );
  const activeTermId = selectedTermId || defaultTerm?.id || "";
  const activeTerm = (terms.data ?? []).find((item) => item.id === activeTermId) ?? null;

  const calendars = useApi(
    () =>
      activeTermId
        ? api.get<UniversityTermCalendar[]>("/term-calendars/", { term: activeTermId })
        : Promise.resolve([]),
    [activeTermId],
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

  const loading = (terms.loading && !terms.data) || (universities.loading && !universities.data);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Term calendars"
        subtitle="Configure each university's semester dates, working days per week, exam prep breaks, and negotiated buffer slots so CSI's slot feasibility check runs automatically."
      />
      <ErrorBanner message={terms.error ?? universities.error ?? calendars.error} />
      <Card
        title={activeTerm ? `${activeTerm.name} (${activeTerm.code})` : "Select a semester"}
        actions={
          (terms.data?.length ?? 0) > 0 && (
            <Select
              aria-label="Semester"
              className="w-56"
              value={activeTermId}
              onChange={(event) => setSelectedTermId(event.target.value)}
              options={(terms.data ?? []).map((item) => ({ value: item.id, label: item.name }))}
            />
          )
        }
      >
        {loading || (calendars.loading && !calendars.data) ? (
          <Spinner />
        ) : !activeTerm ? (
          <EmptyState>No semesters exist yet.</EmptyState>
        ) : universities.data?.length ? (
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
            {universities.data.map((university, index) => {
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

      {editing && activeTerm && (
        <CalendarModal
          university={editing.university}
          term={activeTerm}
          calendar={editing.calendar}
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null);
            void calendars.reload();
          }}
        />
      )}
    </div>
  );
}

function CalendarModal({
  university,
  term,
  calendar,
  onClose,
  onSaved,
}: {
  university: University;
  term: Term;
  calendar: UniversityTermCalendar | null;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [startDate, setStartDate] = useState(calendar?.start_date ?? term.start_date);
  const [endDate, setEndDate] = useState(calendar?.end_date ?? term.end_date);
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
        term_id: term.id,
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
    <Modal open title={`${university.code} · ${term.name} calendar`} onClose={onClose} wide>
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
