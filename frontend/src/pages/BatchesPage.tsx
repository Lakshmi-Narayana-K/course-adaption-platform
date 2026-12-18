import { GraduationCap, Plus } from "lucide-react";
import { useState } from "react";

import { api } from "../api/client";
import type { Batch, Course, Rollout, University } from "../api/types";
import { useCan } from "../auth/AuthContext";
import { useToast } from "../components/Toast";
import { Badge, Button, Card, EmptyState, ErrorBanner, Field, Input, Modal, PageHeader, Select, Spinner, Table, Td } from "../components/ui";
import { formatDate } from "../lib/format";
import { errorMessage, useApi } from "../lib/useApi";

export function BatchesPage() {
  const can = useCan();
  const toast = useToast();
  const canManageBatches = can("manage_batches");
  const canManagePlatform = can("manage_platform");

  const batches = useApi(() => api.get<Batch[]>("/batches/"), []);
  const universities = useApi(() => api.get<University[]>("/universities/"), []);
  const courses = useApi(() => api.get<Course[]>("/courses/"), []);
  const unmapped = useApi(
    () => (canManagePlatform ? api.get<Rollout[]>("/platform/rollouts/unmapped/") : Promise.resolve([])),
    [canManagePlatform],
  );

  const [editingBatch, setEditingBatch] = useState<Batch | "new" | null>(null);
  const [curriculumBatch, setCurriculumBatch] = useState<Batch | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [mapDrafts, setMapDrafts] = useState<Record<string, { batchId: string; semesterNumber: string }>>({});

  const closeSemester = async (batch: Batch) => {
    if (
      !window.confirm(
        `Close Sem ${batch.current_semester_number} for ${batch.display_name}? All Live rollouts in Sem ${batch.current_semester_number} will become Completed (read-only) and the batch will move to Sem ${batch.current_semester_number + 1}.`,
      )
    ) {
      return;
    }
    setBusyId(batch.id);
    setError(null);
    try {
      const res = await api.post<{ batch: Batch; completed_rollouts: number }>(`/batches/${batch.id}/close-semester/`);
      toast(
        `${batch.name} moved to Sem ${res.batch.current_semester_number} (${res.completed_rollouts} rollout${res.completed_rollouts === 1 ? "" : "s"} marked Completed).`,
      );
      await batches.reload();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusyId(null);
    }
  };

  const mapLegacyRollout = async (rolloutId: string) => {
    const draft = mapDrafts[rolloutId];
    if (!draft?.batchId || !draft?.semesterNumber) return;
    setBusyId(rolloutId);
    setError(null);
    try {
      await api.post(`/platform/rollouts/${rolloutId}/map-batch/`, {
        batch_id: draft.batchId,
        semester_number: Number(draft.semesterNumber),
      });
      toast("Rollout mapped to batch and semester.");
      await unmapped.reload();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Batches & Curriculum"
        subtitle="Intake groups spanning universities, their current semester, curriculum map, and semester rollover."
        actions={
          canManageBatches && (
            <Button onClick={() => setEditingBatch("new")}>
              <Plus className="h-4 w-4" /> New batch
            </Button>
          )
        }
      />
      <ErrorBanner message={error ?? batches.error} />

      {batches.loading && !batches.data ? (
        <Spinner />
      ) : batches.data?.length ? (
        <div className="space-y-4">
          {batches.data.map((batch) => {
            const currentSemInfo = batch.semesters.find((s) => s.is_current);
            return (
              <Card
                key={batch.id}
                title={
                  <span className="inline-flex items-center gap-2">
                    <GraduationCap className="size-4 text-blue-600" />
                    {batch.display_name}
                    <Badge tone="indigo">Sem {batch.current_semester_number} of {batch.total_semesters}</Badge>
                  </span>
                }
                actions={
                  canManageBatches && (
                    <div className="flex flex-wrap gap-2">
                      <Button variant="secondary" onClick={() => setEditingBatch(batch)}>
                        Edit batch
                      </Button>
                      <Button variant="secondary" onClick={() => setCurriculumBatch(batch)}>
                        Curriculum map
                      </Button>
                      {batch.current_semester_number < batch.total_semesters && (
                        <Button
                          variant="primary"
                          busy={busyId === batch.id}
                          onClick={() => void closeSemester(batch)}
                        >
                          Close Sem {batch.current_semester_number}
                        </Button>
                      )}
                    </div>
                  )
                }
              >
                <div className="grid gap-3 text-sm md:grid-cols-3">
                  <div>
                    <span className="text-xs font-medium uppercase tracking-wide text-gray-500">Current semester</span>
                    <div className="mt-0.5 font-medium text-gray-900">
                      {currentSemInfo?.label_with_dates ?? `Sem ${batch.current_semester_number}`}
                    </div>
                    <div className="text-xs text-gray-500">Batch started {formatDate(batch.start_date)}</div>
                  </div>
                  <div>
                    <span className="text-xs font-medium uppercase tracking-wide text-gray-500">
                      Universities ({batch.universities.length})
                    </span>
                    <div className="mt-1 flex flex-wrap gap-1">
                      {batch.universities.length ? (
                        batch.universities.map((u) => (
                          <Badge key={u.id} tone="slate">
                            {u.code}
                          </Badge>
                        ))
                      ) : (
                        <span className="text-xs text-gray-400">No universities assigned</span>
                      )}
                    </div>
                  </div>
                  <div>
                    <span className="text-xs font-medium uppercase tracking-wide text-gray-500">Curriculum map</span>
                    {batch.curriculum.length ? (
                      <ul className="mt-1 space-y-0.5 text-xs text-gray-700">
                        {batch.curriculum.map((group) => (
                          <li key={group.semester_number}>
                            <span className="font-medium">Sem {group.semester_number}:</span>{" "}
                            {group.courses.map((c) => c.course_code).join(", ")}
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <div className="mt-1 text-xs text-gray-400">No courses mapped yet.</div>
                    )}
                  </div>
                </div>
              </Card>
            );
          })}
        </div>
      ) : (
        <Card>
          <EmptyState>No batches configured yet.</EmptyState>
        </Card>
      )}

      {canManagePlatform && (unmapped.data?.length ?? 0) > 0 && (
        <Card title={`Unmapped legacy rollouts (${unmapped.data?.length ?? 0})`}>
          <p className="mb-3 text-xs text-gray-500">Assign each odd/even rollout to its batch and semester before retiring legacy terms.</p>
          <Table headers={["Rollout", "Legacy term", "Batch", "Semester", ""]}>
            {(unmapped.data ?? []).map((r) => {
              const draft = mapDrafts[r.id] ?? { batchId: "", semesterNumber: "" };
              const chosenBatch = (batches.data ?? []).find((b) => b.id === draft.batchId);
              return (
                <tr key={r.id}>
                  <Td className="font-medium">
                    {r.university.code} · {r.course.code}
                  </Td>
                  <Td>{r.term?.name ?? "—"}</Td>
                  <Td>
                    <Select
                      aria-label="Batch"
                      value={draft.batchId}
                      onChange={(e) =>
                        setMapDrafts((prev) => ({
                          ...prev,
                          [r.id]: { batchId: e.target.value, semesterNumber: "" },
                        }))
                      }
                      placeholder="Select batch"
                      options={(batches.data ?? []).map((b) => ({ value: b.id, label: b.display_name }))}
                    />
                  </Td>
                  <Td>
                    <Select
                      aria-label="Semester"
                      value={draft.semesterNumber}
                      disabled={!chosenBatch}
                      onChange={(e) =>
                        setMapDrafts((prev) => ({
                          ...prev,
                          [r.id]: { ...draft, semesterNumber: e.target.value },
                        }))
                      }
                      placeholder="Semester"
                      options={(chosenBatch?.semesters ?? []).map((s) => ({
                        value: String(s.semester_number),
                        label: `Sem ${s.semester_number}`,
                      }))}
                    />
                  </Td>
                  <Td>
                    <Button
                      busy={busyId === r.id}
                      disabled={!draft.batchId || !draft.semesterNumber}
                      onClick={() => void mapLegacyRollout(r.id)}
                    >
                      Map
                    </Button>
                  </Td>
                </tr>
              );
            })}
          </Table>
        </Card>
      )}

      {editingBatch && (
        <BatchFormModal
          batch={editingBatch === "new" ? null : editingBatch}
          universities={universities.data ?? []}
          onClose={() => setEditingBatch(null)}
          onSaved={() => {
            toast(editingBatch === "new" ? "Batch created." : "Batch updated.");
            void batches.reload();
          }}
        />
      )}

      {curriculumBatch && (
        <CurriculumModal
          batch={curriculumBatch}
          courses={(courses.data ?? []).filter((c) => !c.is_test_data)}
          onClose={() => setCurriculumBatch(null)}
          onSaved={() => {
            toast("Curriculum updated.");
            void batches.reload();
          }}
        />
      )}
    </div>
  );
}

function BatchFormModal({
  batch,
  universities,
  onClose,
  onSaved,
}: {
  batch: Batch | null;
  universities: University[];
  onClose: () => void;
  onSaved: () => void;
}) {
  const [name, setName] = useState(batch?.name ?? "");
  const [intakeYear, setIntakeYear] = useState(batch?.intake_year ? String(batch.intake_year) : "");
  const [intakeLabel, setIntakeLabel] = useState(batch?.intake_label ?? "");
  const [startDate, setStartDate] = useState(batch?.start_date ?? "");
  const [totalSemesters, setTotalSemesters] = useState(String(batch?.total_semesters ?? 8));
  const [currentSemester, setCurrentSemester] = useState(String(batch?.current_semester_number ?? 1));
  const [selectedUnis, setSelectedUnis] = useState<string[]>(batch?.universities.map((u) => u.id) ?? []);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const toggleUni = (id: string) => {
    setSelectedUnis((prev) => (prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]));
  };

  const save = async () => {
    setBusy(true);
    setError(null);
    const payload = {
      name: name.trim(),
      intake_year: intakeYear.trim() ? Number(intakeYear) : null,
      intake_label: intakeLabel.trim(),
      start_date: startDate,
      total_semesters: Number(totalSemesters),
      current_semester_number: Number(currentSemester),
      university_ids: selectedUnis,
    };
    try {
      if (batch) await api.patch(`/batches/${batch.id}/`, payload);
      else await api.post("/batches/", payload);
      onSaved();
      onClose();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal open title={batch ? `Edit ${batch.name}` : "New batch"} onClose={onClose} wide>
      <div className="space-y-3">
        <div className="grid gap-3 md:grid-cols-2">
          <Field label="Batch name" required hint="e.g. Batch 5">
            <Input value={name} onChange={(e) => setName(e.target.value)} />
          </Field>
          <Field label="Intake year" hint="Leave blank only for special intake labels">
            <Input type="number" value={intakeYear} onChange={(e) => setIntakeYear(e.target.value)} placeholder="2027" />
          </Field>
        </div>
        <div className="grid gap-3 md:grid-cols-3">
          <Field label="Start date" required>
            <Input type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} />
          </Field>
          <Field label="Total semesters" required>
            <Input type="number" min={1} max={12} value={totalSemesters} onChange={(e) => setTotalSemesters(e.target.value)} />
          </Field>
          <Field label="Current semester" required>
            <Input type="number" min={1} max={12} value={currentSemester} onChange={(e) => setCurrentSemester(e.target.value)} />
          </Field>
        </div>
        <Field label="Intake label (optional)" hint="Used when no intake year is set, e.g. Initial intake">
          <Input value={intakeLabel} onChange={(e) => setIntakeLabel(e.target.value)} />
        </Field>
        <Field label="Universities in this batch">
          <div className="mt-1 grid max-h-40 grid-cols-2 gap-1.5 overflow-y-auto rounded-md border border-gray-200 p-2 sm:grid-cols-3">
            {universities.map((u) => (
              <label key={u.id} className="flex items-center gap-2 text-xs text-gray-700">
                <input type="checkbox" checked={selectedUnis.includes(u.id)} onChange={() => toggleUni(u.id)} />
                <span>{u.code} · {u.name}</span>
              </label>
            ))}
          </div>
        </Field>
        <ErrorBanner message={error} />
        <div className="flex justify-end gap-2 pt-2">
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button busy={busy} disabled={!name.trim() || !startDate} onClick={() => void save()}>
            {batch ? "Save changes" : "Create batch"}
          </Button>
        </div>
      </div>
    </Modal>
  );
}

function CurriculumModal({
  batch,
  courses,
  onClose,
  onSaved,
}: {
  batch: Batch;
  courses: Course[];
  onClose: () => void;
  onSaved: () => void;
}) {
  const [semesterNumber, setSemesterNumber] = useState(String(batch.current_semester_number));
  const initialIds = (sem: number) =>
    batch.curriculum.find((g) => g.semester_number === sem)?.courses.map((c) => c.course_id) ?? [];
  const [selectedCourses, setSelectedCourses] = useState<string[]>(() => initialIds(batch.current_semester_number));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const onChangeSem = (val: string) => {
    setSemesterNumber(val);
    setSelectedCourses(initialIds(Number(val)));
    setError(null);
  };

  const toggleCourse = (id: string) => {
    setSelectedCourses((prev) => (prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]));
  };

  const save = async () => {
    setBusy(true);
    setError(null);
    try {
      await api.put(`/batches/${batch.id}/curriculum/`, {
        semester_number: Number(semesterNumber),
        course_ids: selectedCourses,
      });
      onSaved();
      onClose();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal open title={`Curriculum map — ${batch.display_name}`} onClose={onClose}>
      <div className="space-y-3">
        <Field label="Semester">
          <Select
            aria-label="Semester"
            value={semesterNumber}
            onChange={(e) => onChangeSem(e.target.value)}
            options={batch.semesters.map((s) => ({
              value: String(s.semester_number),
              label: `${s.label_with_dates}${s.is_current ? " (Current)" : s.is_next ? " (Next)" : ""}`,
            }))}
          />
        </Field>
        <Field label="Courses due in this semester">
          <div className="mt-1 max-h-56 space-y-1.5 overflow-y-auto rounded-md border border-gray-200 p-2">
            {courses.map((course) => (
              <label key={course.id} className="flex items-center gap-2 text-sm text-gray-800">
                <input
                  type="checkbox"
                  checked={selectedCourses.includes(course.id)}
                  onChange={() => toggleCourse(course.id)}
                />
                <span className="font-medium">{course.code}</span>
                <span className="text-gray-500">{course.title}</span>
              </label>
            ))}
          </div>
        </Field>
        <ErrorBanner message={error} />
        <div className="flex justify-end gap-2 pt-2">
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button busy={busy} onClick={() => void save()}>
            Save curriculum
          </Button>
        </div>
      </div>
    </Modal>
  );
}
