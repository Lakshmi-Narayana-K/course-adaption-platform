import { Plus } from "lucide-react";
import { motion } from "motion/react";
import { useState } from "react";
import { Link } from "react-router-dom";

import { ApiError, api } from "../api/client";
import type { Batch, Course, Rollout, Term } from "../api/types";
import { useAuth, useCan } from "../auth/AuthContext";
import { AskHeadToggle } from "../components/AskHeadToggle";
import { VersionBadge } from "../components/VersionTimeline";
import { Badge, Button, Card, EmptyState, ErrorBanner, Field, Input, Modal, PageHeader, Select, Spinner, Table, Td, TextArea } from "../components/ui";
import { useToast } from "../components/Toast";
import { staggerIn } from "../lib/motion";
import { errorMessage, useApi } from "../lib/useApi";

export function CoursesPage() {
  const can = useCan();
  const { user } = useAuth();
  const catalogMode = Boolean(can("request_adaptation"));
  const [search, setSearch] = useState("");
  const { data, error, loading, reload } = useApi(
    () => api.get<Course[]>("/courses/", { search, ...(catalogMode ? { catalog: true } : {}) }),
    [search, catalogMode],
  );
  const toast = useToast();
  const [creating, setCreating] = useState(false);
  const [requesting, setRequesting] = useState<Course | null>(null);
  const [requestedCourseIds, setRequestedCourseIds] = useState<Set<string>>(() => new Set());
  const requirements = useApi(
    () =>
      user?.university
        ? api.get<import("../api/types").UniversityRequirement[]>(
            `/universities/${user.university.id}/requirements/`,
          )
        : Promise.resolve([]),
    [user?.university?.id],
  );

  return (
    <div>
      <PageHeader
        title="Courses"
        subtitle={
          can("view_internal")
            ? "NIAT base courses and their document versions."
            : catalogMode
              ? "NIAT courses you can request for adaptation, plus courses already in progress."
              : "Courses CSI has sent to your university."
        }
        actions={
          can("manage_courses") && (
            <Button onClick={() => setCreating(true)}>
              <Plus className="h-4 w-4" /> New course
            </Button>
          )
        }
      />
      <Card>
        <div className="mb-3 max-w-xs">
          <Input placeholder="Search by code or title" value={search} onChange={(event) => setSearch(event.target.value)} />
        </div>
        <ErrorBanner message={error} />
        {catalogMode && requirements.data && requirements.data.length > 0 && (
          <div className="mb-4 rounded-md border border-gray-200 bg-gray-50 px-3 py-2 text-sm text-gray-700">
            <strong className="text-gray-900">Standing university requirements</strong>
            <ul className="mt-1 list-disc pl-5">
              {requirements.data.slice(0, 4).map((item) => (
                <li key={item.id}>
                  <span className="font-medium">{item.title}</span>
                  <span className="text-gray-500"> · {item.category_display}</span>
                </li>
              ))}
            </ul>
          </div>
        )}
        {loading && !data ? (
          <Spinner />
        ) : data?.length ? (
          <Table
            headers={[
              "Code",
              "Title",
              "Default LTP",
              "Latest base version",
              "Description",
              ...(catalogMode ? ["Action"] : []),
            ]}
          >
            {data.map((course, index) => (
              <motion.tr key={course.id} {...staggerIn(index)} className="hover:bg-gray-50">
                <Td>
                  <Link to={`/courses/${course.id}`} className="font-medium text-blue-600 hover:underline">
                    {course.code}
                  </Link>
                </Td>
                <Td>{course.title}</Td>
                <Td className="whitespace-nowrap text-xs text-gray-600">
                  {course.weekly_ltp_classes > 0 ? (
                    <span>
                      <strong className="text-gray-900">
                        {course.lecture_classes_per_week}-{course.tutorial_classes_per_week}-{course.practice_classes_per_week}
                      </strong>
                      {course.credits !== null && ` · ${course.credits} cr`}
                    </span>
                  ) : (
                    <span className="text-gray-400">Not set</span>
                  )}
                </Td>
                <Td>
                  <span className="flex flex-wrap items-center gap-1.5">
                    {course.latest_base_version ? <VersionBadge version={course.latest_base_version} /> : <span className="text-xs text-gray-400">None approved yet</span>}
                    {course.pending_base_version?.review_status === "awaiting_csi_head" && <Badge tone="indigo">Base {course.pending_base_version.label} awaiting CSI Head</Badge>}
                    {course.pending_edit?.status === "awaiting_csi_head" && <Badge tone="indigo">Edit awaiting CSI Head</Badge>}
                  </span>
                </Td>
                <Td className="text-xs text-gray-500">{course.description || "—"}</Td>
                {catalogMode && (
                  <Td>
                    {course.latest_base_version ? (
                      requestedCourseIds.has(course.id) ? (
                        <Badge tone="emerald">Requested</Badge>
                      ) : (
                        <Button variant="secondary" onClick={() => setRequesting(course)}>
                          Request adaptation
                        </Button>
                      )
                    ) : (
                      <span className="text-xs text-gray-400">Not available yet</span>
                    )}
                  </Td>
                )}
              </motion.tr>
            ))}
          </Table>
        ) : (
          <EmptyState>No courses found.</EmptyState>
        )}
      </Card>
      <CourseFormModal open={creating} onClose={() => setCreating(false)} onSaved={() => void reload()} />
      <RequestAdaptationModal
        open={requesting !== null}
        course={requesting}
        onClose={() => setRequesting(null)}
        onSaved={(courseId, code) => {
          setRequestedCourseIds((prev) => new Set(prev).add(courseId));
          toast(`Adaptation requested for ${code}. CSI will follow up on Rollouts.`);
          void reload();
        }}
      />
      {catalogMode && can("manage_university_requirements") && user?.university && (
        <UniversityRequirementsPanel universityId={user.university.id} onChanged={() => void requirements.reload()} />
      )}
    </div>
  );
}

function RequestAdaptationModal({
  open,
  course,
  onClose,
  onSaved,
}: {
  open: boolean;
  course: Course | null;
  onClose: () => void;
  onSaved: (courseId: string, code: string) => void;
}) {
  const { data: batches } = useApi(() => api.get<Batch[]>("/batches/"), []);
  const { data: terms } = useApi(() => api.get<Term[]>("/terms/", { for_adaptation: 1 }), []);
  const { data: existingRollouts } = useApi(
    () => (open && course ? api.get<Rollout[]>("/rollouts/", { course: course.id }) : Promise.resolve([])),
    [open, course?.id],
  );
  const [selection, setSelection] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const batchSemOptions = (batches ?? []).flatMap((batch) =>
    batch.semesters.map((sem) => {
      const value = `batch:${batch.id}:${sem.semester_number}`;
      const already = (existingRollouts ?? []).some(
        (r) => r.batch?.id === batch.id && r.semester_number === sem.semester_number,
      );
      return {
        value,
        label: `${sem.label_with_dates}${sem.is_current ? " · Current" : sem.is_next ? " · Next" : ""}${already ? " — Already requested" : ""}`,
        disabled: already,
      };
    }),
  );

  const legacyTermOptions = (terms ?? []).map((term) => {
    const already = (existingRollouts ?? []).some((r) => r.term?.id === term.id);
    const noCal = term.adaptation_calendar_ready === false;
    return {
      value: `term:${term.id}`,
      label: `${term.code} — ${term.name}${already ? " — Already requested" : noCal ? " (no calendar yet)" : ""}`,
      disabled: already,
    };
  });

  const options = batchSemOptions.length > 0 ? batchSemOptions : legacyTermOptions;
  const selectedLegacyTerm = selection.startsWith("term:")
    ? (terms ?? []).find((t) => t.id === selection.slice(5))
    : null;

  const submit = async () => {
    if (!course || !selection) return;
    setBusy(true);
    setError(null);
    try {
      const payload: Record<string, unknown> = { course_id: course.id, note };
      if (selection.startsWith("batch:")) {
        const [, batchId, semNum] = selection.split(":");
        payload.batch_id = batchId;
        payload.semester_number = Number(semNum);
      } else if (selection.startsWith("term:")) {
        payload.term_id = selection.slice(5);
      }
      await api.post("/rollouts/request-adaptation/", payload);
      onSaved(course.id, course.code);
      onClose();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal open={open} title={course ? `Request ${course.code} adaptation` : ""} onClose={onClose}>
      <motion.div className="space-y-3">
        <Field label="Batch & Semester" hint="Pick the batch and semester you want this course adapted for. Current and next semesters are listed first.">
          <Select
            aria-label="Semester"
            value={selection}
            onChange={(event) => {
              setSelection(event.target.value);
              setError(null);
            }}
            placeholder={batches || terms ? "Choose batch & semester" : "Loading…"}
            options={options}
          />
        </Field>
        {selectedLegacyTerm?.adaptation_calendar_ready === false && (
          <p className="rounded-md bg-amber-50 px-3 py-2 text-xs text-amber-800">
            No calendar is configured yet for this semester. You can still submit — slot review will wait until CSI or Platform Admin sets the calendar.
          </p>
        )}
        <Field label="Context for CSI (optional)" hint="Council decision, calendar constraints, or contact person.">
          <TextArea
            value={note}
            onChange={(event) => {
              setNote(event.target.value);
              setError(null);
            }}
            rows={4}
          />
        </Field>
        <ErrorBanner message={error} />
        <motion.div layout className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button disabled={busy || !selection} onClick={() => void submit()}>
            Submit request
          </Button>
        </motion.div>
      </motion.div>
    </Modal>
  );
}

function UniversityRequirementsPanel({
  universityId,
  onChanged,
}: {
  universityId: string;
  onChanged: () => void;
}) {
  const [category, setCategory] = useState("credit_hours");
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const meta = useApi(() => api.get<import("../api/types").Meta>("/meta/"), []);

  const save = async () => {
    setBusy(true);
    setError(null);
    try {
      await api.post(`/universities/${universityId}/requirements/`, { category, title, body });
      setTitle("");
      setBody("");
      onChanged();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const categories =
    meta.data?.enums.UniversityRequirementCategory?.map((choice) => ({
      value: choice.value,
      label: choice.label,
    })) ?? [{ value: "credit_hours", label: "Credit / hours norms" }];

  return (
    <Card className="mt-4">
      <h2 className="text-sm font-semibold text-gray-900">Add standing requirement</h2>
      <p className="mt-1 text-xs text-gray-500">Registers expectations that apply across adaptations (visible to CSI when prepping documents).</p>
      <ErrorBanner message={error} />
      <div className="mt-3 grid gap-3 md:grid-cols-2">
        <Field label="Category">
          <Select aria-label="Category" value={category} onChange={(e) => setCategory(e.target.value)} options={categories} />
        </Field>
        <Field label="Title">
          <Input value={title} onChange={(e) => setTitle(e.target.value)} />
        </Field>
      </div>
      <div className="mt-3">
        <Field label="Details">
          <TextArea value={body} onChange={(e) => setBody(e.target.value)} rows={3} />
        </Field>
      </div>
      <Button className="mt-3" disabled={busy || !title.trim() || !body.trim()} onClick={() => void save()}>
        Save requirement
      </Button>
    </Card>
  );
}

function expectedCreditsFromLtp(l: number, t: number, p: number): number {
  return l + t + p * 0.5;
}

export function CourseFormModal({ open, onClose, onSaved, course }: { open: boolean; onClose: () => void; onSaved: () => void; course?: Course }) {
  const sentBackEdit = course?.pending_edit?.status === "changes_requested" ? course.pending_edit : null;
  const proposed = sentBackEdit?.proposed_data;

  const initL = proposed?.lecture_classes_per_week ?? course?.lecture_classes_per_week ?? 0;
  const initT = proposed?.tutorial_classes_per_week ?? course?.tutorial_classes_per_week ?? 0;
  const initP = proposed?.practice_classes_per_week ?? course?.practice_classes_per_week ?? 0;
  const initCredits = proposed?.credits !== undefined ? proposed.credits : course?.credits;

  const [askHead, setAskHead] = useState(Boolean(sentBackEdit));
  const [code, setCode] = useState(proposed?.code ?? course?.code ?? "");
  const [title, setTitle] = useState(proposed?.title ?? course?.title ?? "");
  const [description, setDescription] = useState(proposed?.description ?? course?.description ?? "");
  const [credits, setCredits] = useState(initCredits !== null && initCredits !== undefined ? String(initCredits) : "");
  const [creditsOverrideNote, setCreditsOverrideNote] = useState(
    proposed?.credits_override_note ?? course?.credits_override_note ?? "",
  );
  const [creditsTouched, setCreditsTouched] = useState(false);
  const [lecture, setLecture] = useState(String(initL));
  const [tutorial, setTutorial] = useState(String(initT));
  const [practice, setPractice] = useState(String(initP));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});

  const lNum = Math.max(0, Number.parseInt(lecture, 10) || 0);
  const tNum = Math.max(0, Number.parseInt(tutorial, 10) || 0);
  const pNum = Math.max(0, Number.parseInt(practice, 10) || 0);
  const computedCr = expectedCreditsFromLtp(lNum, tNum, pNum);
  const parsedCredits = credits.trim() ? Number.parseFloat(credits.trim()) : null;
  const creditsOverridden =
    parsedCredits !== null && Number.isFinite(parsedCredits) && lNum + tNum + pNum > 0 && Math.abs(parsedCredits - computedCr) > 0.001;

  const updateLtp = (field: "l" | "t" | "p", value: string) => {
    const nextL = field === "l" ? Math.max(0, Number.parseInt(value, 10) || 0) : lNum;
    const nextT = field === "t" ? Math.max(0, Number.parseInt(value, 10) || 0) : tNum;
    const nextP = field === "p" ? Math.max(0, Number.parseInt(value, 10) || 0) : pNum;
    if (field === "l") setLecture(value);
    if (field === "t") setTutorial(value);
    if (field === "p") setPractice(value);
    if (!creditsTouched && nextL + nextT + nextP > 0) {
      setCredits(String(expectedCreditsFromLtp(nextL, nextT, nextP)));
    }
    setError(null);
  };

  const validate = () => {
    const errors: Record<string, string> = {};
    if (!code.trim()) errors.code = "Code is required.";
    if (!title.trim()) errors.title = "Title is required.";
    if (lNum + tNum + pNum < 1) errors.lecture = "Set at least one of L, T, or P above 0.";
    if (parsedCredits !== null && (!Number.isFinite(parsedCredits) || parsedCredits < 0.5)) {
      errors.credits = "Credits must be at least 0.5.";
    }
    if (creditsOverridden && !creditsOverrideNote.trim()) {
      errors.credits_override_note = `Credits (${parsedCredits}) differ from L + T + P/2 (${computedCr}). Add a note explaining why.`;
    }
    setFieldErrors(errors);
    return Object.keys(errors).length === 0;
  };

  const save = async () => {
    if (!validate()) return;
    setBusy(true);
    setError(null);
    const payload = {
      code,
      title,
      description,
      credits: parsedCredits !== null && Number.isFinite(parsedCredits) ? parsedCredits : computedCr,
      credits_override_note: creditsOverridden ? creditsOverrideNote.trim() : "",
      lecture_classes_per_week: lNum,
      tutorial_classes_per_week: tNum,
      practice_classes_per_week: pNum,
      ...(course && { ask_csi_head: sentBackEdit ? true : askHead }),
    };
    try {
      if (course) await api.patch(`/courses/${course.id}/`, payload);
      else await api.post("/courses/", payload);
      onSaved();
      onClose();
    } catch (err) {
      if (err instanceof ApiError && err.fieldErrors) {
        const mapped: Record<string, string> = {};
        Object.entries(err.fieldErrors).forEach(([key, messages]) => {
          mapped[key] = messages.join(" ");
        });
        setFieldErrors(mapped);
      }
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal open={open} title={course ? "Edit course" : "New course"} onClose={onClose} wide>
      <div className="space-y-3">
        {sentBackEdit && (
          <div className="rounded-md bg-amber-50 px-3 py-2 text-xs text-amber-900">
            <span className="font-semibold">CSI Head requested changes:</span> {sentBackEdit.review_note}
            <div className="mt-0.5 text-amber-700">Pre-filled with your proposed values so you can update only what was asked.</div>
          </div>
        )}
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Code" required error={fieldErrors.code} hint="Saved in capitals without spaces, e.g. ds 202 becomes DS202.">
            <Input
              value={code}
              onChange={(event) => {
                setCode(event.target.value);
                setError(null);
              }}
              placeholder="e.g. DSA201"
              onBlur={validate}
            />
          </Field>
          <Field label="Title" required error={fieldErrors.title}>
            <Input
              value={title}
              onChange={(event) => {
                setTitle(event.target.value);
                setError(null);
              }}
              onBlur={validate}
            />
          </Field>
        </div>
        <Field label="Description">
          <TextArea value={description} onChange={(event) => setDescription(event.target.value)} />
        </Field>
        <div className="rounded-md border border-gray-200 bg-gray-50 p-3">
          <div className="mb-1 text-xs font-semibold uppercase tracking-wide text-gray-500">
            Default LTP (classes per week)
          </div>
          <p className="mb-2 text-xs text-gray-500">
            Credits = L + T + P/2 (pre-filled automatically; overridable with a note).
          </p>
          <div className="grid gap-3 sm:grid-cols-4">
            <Field label="Lecture (L)" error={fieldErrors.lecture}>
              <Input type="number" min={0} max={20} value={lecture} onChange={(event) => updateLtp("l", event.target.value)} />
            </Field>
            <Field label="Tutorial (T)">
              <Input type="number" min={0} max={20} value={tutorial} onChange={(event) => updateLtp("t", event.target.value)} />
            </Field>
            <Field label="Practice (P)">
              <Input type="number" min={0} max={20} value={practice} onChange={(event) => updateLtp("p", event.target.value)} />
            </Field>
            <Field label="Credits" error={fieldErrors.credits} hint={lNum + tNum + pNum > 0 ? `Formula: ${computedCr}` : undefined}>
              <Input
                type="number"
                min={0.5}
                max={20}
                step={0.5}
                placeholder={String(computedCr || 4)}
                value={credits}
                onChange={(event) => {
                  setCredits(event.target.value);
                  setCreditsTouched(true);
                  setError(null);
                }}
              />
            </Field>
          </div>
          {creditsOverridden && (
            <div className="mt-3">
              <Field
                label="Credits override note"
                required
                error={fieldErrors.credits_override_note}
                hint={`Required because ${parsedCredits} differs from L + T + P/2 (${computedCr}).`}
              >
                <Input
                  value={creditsOverrideNote}
                  onChange={(event) => {
                    setCreditsOverrideNote(event.target.value);
                    setError(null);
                  }}
                  placeholder="e.g. University BoS credit norm"
                />
              </Field>
            </div>
          )}
        </div>
        {course && (
          <AskHeadToggle
            checked={sentBackEdit ? true : askHead}
            locked={Boolean(sentBackEdit)}
            onChange={setAskHead}
            hint={
              sentBackEdit
                ? "Locked because the CSI Head requested changes — resubmission goes back to the Head."
                : "The course keeps its current details until the Head approves."
            }
          />
        )}
        <ErrorBanner message={error} />
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button busy={busy} onClick={save}>
            {sentBackEdit || askHead ? "Send for approval" : "Save"}
          </Button>
        </div>
      </div>
    </Modal>
  );
}
