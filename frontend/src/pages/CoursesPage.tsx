import { Plus } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";

import { api } from "../api/client";
import type { Course } from "../api/types";
import { useCurrentUser } from "../auth/AuthContext";
import { Button, Card, EmptyState, ErrorBanner, Field, Input, Modal, PageHeader, Spinner, Table, Td, TextArea } from "../components/ui";
import { canManageCourses } from "../lib/format";
import { errorMessage, useApi } from "../lib/useApi";

export function CoursesPage() {
  const user = useCurrentUser();
  const [search, setSearch] = useState("");
  const { data, error, loading, reload } = useApi(() => api.get<Course[]>("/courses/", { search }), [search]);
  const [creating, setCreating] = useState(false);

  return (
    <div>
      <PageHeader
        title="Courses"
        subtitle={user.role === "university_user" ? "Courses shared with your university." : "Base curriculum and versions."}
        actions={
          canManageCourses(user.role) && (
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
          <Table headers={["Code", "Title", "Base hours", "Modules"]}>
            {data.map((course) => (
              <tr key={course.id} className="hover:bg-slate-50">
                <Td>
                  <Link to={`/courses/${course.id}`} className="font-medium text-indigo-600 hover:underline">
                    {course.code}
                  </Link>
                </Td>
                <Td>{course.title}</Td>
                <Td>{course.base_content_hours}</Td>
                <Td className="text-xs text-slate-500">{course.modules_json.map((module) => module.name).join(", ") || "—"}</Td>
              </tr>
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
  const [code, setCode] = useState(course?.code ?? "");
  const [title, setTitle] = useState(course?.title ?? "");
  const [hours, setHours] = useState(course?.base_content_hours ?? "0");
  const [description, setDescription] = useState(course?.description ?? "");
  const [modules, setModules] = useState(course?.modules_json.map((module) => module.name).join("\n") ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const save = async () => {
    setBusy(true);
    setError(null);
    const payload = {
      code,
      title,
      description,
      base_content_hours: hours,
      modules_json: modules
        .split("\n")
        .map((name) => name.trim())
        .filter(Boolean)
        .map((name) => ({ name })),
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
    <Modal open={open} title={course ? "Edit course" : "New course"} onClose={onClose}>
      <div className="space-y-3">
        <ErrorBanner message={error} />
        <div className="grid grid-cols-2 gap-3">
          <Field label="Code">
            <Input value={code} onChange={(event) => setCode(event.target.value)} />
          </Field>
          <Field label="Base content hours">
            <Input type="number" min="0" step="0.5" value={hours} onChange={(event) => setHours(event.target.value)} />
          </Field>
        </div>
        <Field label="Title">
          <Input value={title} onChange={(event) => setTitle(event.target.value)} />
        </Field>
        <Field label="Description">
          <TextArea value={description} onChange={(event) => setDescription(event.target.value)} />
        </Field>
        <Field label="Modules / topics" hint="One per line.">
          <TextArea rows={4} value={modules} onChange={(event) => setModules(event.target.value)} />
        </Field>
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button busy={busy} disabled={!code || !title} onClick={save}>
            Save
          </Button>
        </div>
      </div>
    </Modal>
  );
}
