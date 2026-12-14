import { Plus } from "lucide-react";
import { motion } from "motion/react";
import { useState } from "react";
import { Link } from "react-router-dom";

import { api } from "../api/client";
import type { Course } from "../api/types";
import { useCan } from "../auth/AuthContext";
import { AskHeadToggle } from "../components/AskHeadToggle";
import { VersionBadge } from "../components/VersionTimeline";
import { Badge, Button, Card, EmptyState, ErrorBanner, Field, Input, Modal, PageHeader, Spinner, Table, Td, TextArea } from "../components/ui";
import { staggerIn } from "../lib/motion";
import { errorMessage, useApi } from "../lib/useApi";

export function CoursesPage() {
  const can = useCan();
  const [search, setSearch] = useState("");
  const { data, error, loading, reload } = useApi(() => api.get<Course[]>("/courses/", { search }), [search]);
  const [creating, setCreating] = useState(false);

  return (
    <div>
      <PageHeader
        title="Courses"
        subtitle={can("view_internal") ? "NIAT base courses and their document versions." : "Courses CSI has sent to your university."}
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
        {loading && !data ? (
          <Spinner />
        ) : data?.length ? (
          <Table headers={["Code", "Title", "LDP / Credits", "Latest base version", "Description"]}>
            {data.map((course, index) => (
              <motion.tr key={course.id} {...staggerIn(index)} className="hover:bg-gray-50">
                <Td>
                  <Link to={`/courses/${course.id}`} className="font-medium text-blue-600 hover:underline">
                    {course.code}
                  </Link>
                </Td>
                <Td>{course.title}</Td>
                <Td className="whitespace-nowrap text-xs text-gray-600">
                  {course.weekly_ldp_classes > 0 ? (
                    <span>
                      <strong className="text-gray-900">
                        {course.lecture_classes_per_week}-{course.theory_classes_per_week}-{course.practice_classes_per_week}
                      </strong>
                      {course.credits !== null && ` · ${course.credits} cr`}
                      {course.default_estimated_slots !== null && ` · ${course.default_estimated_slots} slots`}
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
              </motion.tr>
            ))}
          </Table>
        ) : (
          <EmptyState>No courses found.</EmptyState>
        )}
      </Card>
      <CourseFormModal open={creating} onClose={() => setCreating(false)} onSaved={() => void reload()} />
    </div>
  );
}

export function CourseFormModal({ open, onClose, onSaved, course }: { open: boolean; onClose: () => void; onSaved: () => void; course?: Course }) {
  const [askHead, setAskHead] = useState(false);
  const [code, setCode] = useState(course?.code ?? "");
  const [title, setTitle] = useState(course?.title ?? "");
  const [description, setDescription] = useState(course?.description ?? "");
  const [credits, setCredits] = useState(course?.credits !== null && course?.credits !== undefined ? String(course.credits) : "");
  const [lecture, setLecture] = useState(String(course?.lecture_classes_per_week ?? 0));
  const [theory, setTheory] = useState(String(course?.theory_classes_per_week ?? 0));
  const [practice, setPractice] = useState(String(course?.practice_classes_per_week ?? 0));
  const [defaultSlots, setDefaultSlots] = useState(
    course?.default_estimated_slots !== null && course?.default_estimated_slots !== undefined
      ? String(course.default_estimated_slots)
      : "",
  );
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const save = async () => {
    setBusy(true);
    setError(null);
    const payload = {
      code,
      title,
      description,
      credits: credits.trim() ? Number.parseInt(credits.trim(), 10) : null,
      lecture_classes_per_week: Math.max(0, Number.parseInt(lecture, 10) || 0),
      theory_classes_per_week: Math.max(0, Number.parseInt(theory, 10) || 0),
      practice_classes_per_week: Math.max(0, Number.parseInt(practice, 10) || 0),
      default_estimated_slots: defaultSlots.trim() ? Number.parseInt(defaultSlots.trim(), 10) : null,
      ...(course && { ask_csi_head: askHead }),
    };
    try {
      if (course) await api.patch(`/courses/${course.id}/`, payload);
      else await api.post("/courses/", payload);
      onSaved();
      onClose();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal open={open} title={course ? "Edit course" : "New course"} onClose={onClose} wide>
      <div className="space-y-3">
        <ErrorBanner message={error} />
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Code" hint="Saved in capitals without spaces, e.g. ds 202 becomes DS202.">
            <Input value={code} onChange={(event) => setCode(event.target.value)} placeholder="e.g. DSA201" />
          </Field>
          <Field label="Title">
            <Input value={title} onChange={(event) => setTitle(event.target.value)} />
          </Field>
        </div>
        <Field label="Description">
          <TextArea value={description} onChange={(event) => setDescription(event.target.value)} />
        </Field>
        <div className="rounded-md border border-gray-200 bg-gray-50 p-3">
          <div className="mb-2 text-xs font-semibold uppercase tracking-wide text-gray-500">
            LDP & slot planning (classes per week)
          </div>
          <div className="grid gap-3 sm:grid-cols-5">
            <Field label="Credits">
              <Input type="number" min={0} max={20} placeholder="4" value={credits} onChange={(event) => setCredits(event.target.value)} />
            </Field>
            <Field label="Lecture (L)">
              <Input type="number" min={0} max={20} value={lecture} onChange={(event) => setLecture(event.target.value)} />
            </Field>
            <Field label="Theory (T)">
              <Input type="number" min={0} max={20} value={theory} onChange={(event) => setTheory(event.target.value)} />
            </Field>
            <Field label="Practice (P)">
              <Input type="number" min={0} max={20} value={practice} onChange={(event) => setPractice(event.target.value)} />
            </Field>
            <Field label="Default slots">
              <Input type="number" min={1} max={500} placeholder="42" value={defaultSlots} onChange={(event) => setDefaultSlots(event.target.value)} />
            </Field>
          </div>
        </div>
        {course && <AskHeadToggle checked={askHead} onChange={setAskHead} hint="The course keeps its current details until the Head approves." />}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button busy={busy} disabled={!code || !title} onClick={save}>
            {askHead ? "Send for approval" : "Save"}
          </Button>
        </div>
      </div>
    </Modal>
  );
}
