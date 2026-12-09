import { Plus } from "lucide-react";
import { useState } from "react";

import { api } from "../api/client";
import type { Course, SlotInfo, Term, University } from "../api/types";
import { useCurrentUser } from "../auth/AuthContext";
import { Badge, Button, Card, EmptyState, ErrorBanner, Field, Input, Modal, PageHeader, Select, Spinner, Stat, Table, Td } from "../components/ui";
import { isCsi } from "../lib/format";
import { errorMessage, useApi } from "../lib/useApi";

const FIT_LABEL = { fits: "Fits", over: "Over slot", unknown: "Unknown" } as const;
const FIT_TONE = { fits: "emerald", over: "rose", unknown: "slate" } as const;

export function SlotTrackerPage() {
  const user = useCurrentUser();
  const [term, setTerm] = useState("");
  const [university, setUniversity] = useState("");
  const [fit, setFit] = useState("");
  const terms = useApi(() => api.get<Term[]>("/terms/"), []);
  const universities = useApi(() => api.get<University[]>("/universities/"), []);
  const slots = useApi(() => api.get<SlotInfo[]>("/slots/", { term, university, fit_status: fit }), [term, university, fit]);
  const [editing, setEditing] = useState<SlotInfo | "new" | null>(null);

  const rows = slots.data ?? [];
  const over = rows.filter((row) => row.fit_status === "over").length;

  return (
    <div>
      <PageHeader
        title="Slot vs Content Tracker"
        subtitle="Allotted university slot hours against course content hours."
        actions={
          isCsi(user.role) && (
            <Button onClick={() => setEditing("new")}>
              <Plus className="h-4 w-4" /> Add slot
            </Button>
          )
        }
      />
      <div className="mb-6 grid gap-3 md:grid-cols-3">
        <Stat label="Tracked slots" value={rows.length} />
        <Stat label="Over slot" value={over} tone={over ? "rose" : "emerald"} />
        <Stat label="Fits" value={rows.length - over} tone="emerald" />
      </div>
      <Card>
        <div className="mb-4 flex flex-wrap gap-3">
          <Select aria-label="Term" className="w-40" value={term} onChange={(event) => setTerm(event.target.value)} placeholder="All terms" options={(terms.data ?? []).map((item) => ({ value: item.id, label: item.code }))} />
          <Select aria-label="University" className="w-48" value={university} onChange={(event) => setUniversity(event.target.value)} placeholder="All universities" options={(universities.data ?? []).map((item) => ({ value: item.id, label: item.code }))} />
          <Select
            aria-label="Fit"
            className="w-40"
            value={fit}
            onChange={(event) => setFit(event.target.value)}
            placeholder="Any fit"
            options={[
              { value: "over", label: "Over slot" },
              { value: "fits", label: "Fits" },
            ]}
          />
        </div>
        <ErrorBanner message={slots.error} />
        {slots.loading && !slots.data ? (
          <Spinner />
        ) : rows.length ? (
          <Table headers={["University", "Course", "Term", "Allotted", "Content", "Self-learning", "Gap", "Fit", "Notes", ""]}>
            {rows.map((row) => {
              const gap = Number(row.allotted_hours) - Number(row.content_hours);
              return (
                <tr key={row.id}>
                  <Td className="font-medium">{row.university_code}</Td>
                  <Td>{row.course_code}</Td>
                  <Td>{row.term_code}</Td>
                  <Td>{row.allotted_hours}</Td>
                  <Td>{row.content_hours}</Td>
                  <Td>{row.self_learning_hours}</Td>
                  <Td className={gap < 0 ? "font-medium text-rose-600" : "text-emerald-700"}>{gap > 0 ? `+${gap}` : gap}</Td>
                  <Td>
                    <Badge tone={FIT_TONE[row.fit_status]}>{FIT_LABEL[row.fit_status]}</Badge>
                  </Td>
                  <Td className="max-w-xs text-xs text-slate-500">{row.notes || "—"}</Td>
                  <Td>
                    {isCsi(user.role) && (
                      <Button variant="ghost" onClick={() => setEditing(row)}>
                        Edit
                      </Button>
                    )}
                  </Td>
                </tr>
              );
            })}
          </Table>
        ) : (
          <EmptyState>No slot information yet.</EmptyState>
        )}
      </Card>
      {editing && <SlotModal slot={editing === "new" ? null : editing} terms={terms.data ?? []} universities={universities.data ?? []} onClose={() => setEditing(null)} onSaved={() => void slots.reload()} />}
    </div>
  );
}

function SlotModal({ slot, terms, universities, onClose, onSaved }: { slot: SlotInfo | null; terms: Term[]; universities: University[]; onClose: () => void; onSaved: () => void }) {
  const courses = useApi(() => api.get<Course[]>("/courses/"), []);
  const [universityId, setUniversityId] = useState(slot?.university ?? "");
  const [courseId, setCourseId] = useState(slot?.course ?? "");
  const [termId, setTermId] = useState(slot?.term ?? terms[0]?.id ?? "");
  const [allotted, setAllotted] = useState(slot?.allotted_hours ?? "");
  const [content, setContent] = useState(slot?.content_hours ?? "");
  const [selfLearning, setSelfLearning] = useState(slot?.self_learning_hours ?? "");
  const [notes, setNotes] = useState(slot?.notes ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const save = async () => {
    setBusy(true);
    setError(null);
    const hours = { allotted_hours: allotted, content_hours: content || "0", self_learning_hours: selfLearning || "0", notes };
    try {
      if (slot) await api.patch(`/slots/${slot.id}/`, hours);
      else await api.post("/slots/", { ...hours, university_id: universityId, course_id: courseId, term_id: termId });
      onSaved();
      onClose();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal open title={slot ? `Edit slot · ${slot.university_code} ${slot.course_code}` : "Add slot"} onClose={onClose}>
      <div className="space-y-3">
        <ErrorBanner message={error} />
        {!slot && (
          <div className="grid grid-cols-3 gap-3">
            <Field label="University">
              <Select value={universityId} onChange={(event) => setUniversityId(event.target.value)} placeholder="Select" options={universities.map((item) => ({ value: item.id, label: item.code }))} />
            </Field>
            <Field label="Course">
              <Select value={courseId} onChange={(event) => setCourseId(event.target.value)} placeholder="Select" options={(courses.data ?? []).map((item) => ({ value: item.id, label: item.code }))} />
            </Field>
            <Field label="Term">
              <Select value={termId} onChange={(event) => setTermId(event.target.value)} options={terms.map((item) => ({ value: item.id, label: item.code }))} />
            </Field>
          </div>
        )}
        <div className="grid grid-cols-3 gap-3">
          <Field label="Allotted hours">
            <Input type="number" min="0" step="0.5" value={allotted} onChange={(event) => setAllotted(event.target.value)} />
          </Field>
          <Field label="Content hours">
            <Input type="number" min="0" step="0.5" value={content} onChange={(event) => setContent(event.target.value)} />
          </Field>
          <Field label="Self-learning">
            <Input type="number" min="0" step="0.5" value={selfLearning} onChange={(event) => setSelfLearning(event.target.value)} />
          </Field>
        </div>
        <Field label="Notes">
          <Input value={notes} onChange={(event) => setNotes(event.target.value)} />
        </Field>
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button busy={busy} disabled={!allotted || (!slot && (!universityId || !courseId || !termId))} onClick={save}>
            Save
          </Button>
        </div>
      </div>
    </Modal>
  );
}
