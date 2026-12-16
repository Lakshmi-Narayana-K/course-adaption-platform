import { useState } from "react";

import { api } from "../api/client";
import type { Role, University, UserBrief } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { Badge, Button, Card, ErrorBanner, Field, Input, PageHeader, Select, Spinner, Table, Td } from "../components/ui";
import { errorMessage, useApi } from "../lib/useApi";

type PortalUser = {
  id: number;
  username: string;
  full_name: string;
  role: Role;
  role_display: string;
  university_code: string | null;
};

export function PlatformAdminPage() {
  const { meta } = useAuth();
  const users = useApi(() => api.get<PortalUser[]>("/platform/users/"), []);
  const universities = useApi(() => api.get<University[]>("/universities/"), []);
  const csiUsers = useApi(() => api.get<UserBrief[]>("/users/"), []);
  const [courseId, setCourseId] = useState("");
  const [courseCode, setCourseCode] = useState("");
  const [rolloutId, setRolloutId] = useState("");
  const [univId, setUnivId] = useState("");
  const [coordinatorId, setCoordinatorId] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const roles = meta?.enums.Role ?? [];

  const setRole = async (userId: number, role: string) => {
    setBusy(String(userId));
    setError(null);
    try {
      await api.patch(`/platform/users/${userId}/`, { role });
      setMessage("Role updated.");
      await users.reload();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(null);
    }
  };

  const archive = async (kind: "course" | "rollout", id: string) => {
    if (!id.trim()) return;
    setBusy(kind);
    setError(null);
    try {
      await api.post(`/platform/${kind}s/${id.trim()}/archive/`);
      setMessage(`${kind === "course" ? "Course" : "Rollout"} archived.`);
      if (kind === "course") setCourseId("");
      else setRolloutId("");
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(null);
    }
  };

  const archiveByCode = async () => {
    if (!courseCode.trim()) return;
    setBusy("code");
    setError(null);
    try {
      await api.post("/platform/courses/archive-by-code/", { code: courseCode.trim() });
      setMessage(`Course ${courseCode.trim().toUpperCase()} archived.`);
      setCourseCode("");
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(null);
    }
  };

  const saveCoordinator = async () => {
    if (!univId || !coordinatorId) return;
    setBusy("coord");
    setError(null);
    try {
      await api.patch(`/platform/universities/${univId}/coordinator/`, {
        default_coordinator_id: coordinatorId,
      });
      setMessage("Default coordinator updated.");
      await universities.reload();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Platform administration"
        subtitle="Manage portal roles, university coordinators, and archive test courses or rollouts."
      />
      <ErrorBanner message={error} />
      {message && <p className="text-sm text-emerald-700">{message}</p>}
      <Card title="Portal users">
        {users.loading && !users.data ? (
          <Spinner />
        ) : (
          <Table headers={["User", "Role", "University", ""]}>
            {(users.data ?? []).map((row) => (
              <tr key={row.id}>
                <Td>
                  <span className="font-medium">{row.full_name}</span>
                  <span className="block text-xs text-gray-500">{row.username}</span>
                </Td>
                <Td>
                  <Select
                    aria-label={`Role for ${row.username}`}
                    value={row.role}
                    onChange={(event) => void setRole(row.id, event.target.value)}
                    disabled={busy === String(row.id)}
                    options={roles.map((choice) => ({ value: choice.value, label: choice.label }))}
                  />
                </Td>
                <Td>{row.university_code ?? <Badge tone="slate">NIAT</Badge>}</Td>
                <Td> </Td>
              </tr>
            ))}
          </Table>
        )}
      </Card>
      <Card title="University default coordinators">
        <div className="grid gap-3 md:grid-cols-3">
          <Field label="University">
            <Select
              aria-label="University"
              value={univId}
              onChange={(event) => setUnivId(event.target.value)}
              placeholder="Choose university"
              options={(universities.data ?? []).map((u) => ({ value: u.id, label: u.code }))}
            />
          </Field>
          <Field label="CSI coordinator">
            <Select
              aria-label="Coordinator"
              value={coordinatorId}
              onChange={(event) => setCoordinatorId(event.target.value)}
              placeholder="Choose coordinator"
              options={(csiUsers.data ?? [])
                .filter((u) => u.role === "csi_admin" || u.role === "csi_member")
                .map((u) => ({ value: String(u.id), label: u.full_name }))}
            />
          </Field>
          <div className="flex items-end">
            <Button busy={busy === "coord"} disabled={!univId || !coordinatorId} onClick={() => void saveCoordinator()}>
              Save coordinator
            </Button>
          </div>
        </div>
      </Card>
      <div className="grid gap-4 md:grid-cols-3">
        <Card title="Archive course (code)">
          <Field label="Course code" hint="e.g. E2E101">
            <Input value={courseCode} onChange={(event) => setCourseCode(event.target.value)} />
          </Field>
          <Button className="mt-3" busy={busy === "code"} onClick={() => void archiveByCode()}>
            Archive by code
          </Button>
        </Card>
        <Card title="Archive course (UUID)">
          <Field label="Course ID">
            <Input value={courseId} onChange={(event) => setCourseId(event.target.value)} />
          </Field>
          <Button className="mt-3" busy={busy === "course"} onClick={() => void archive("course", courseId)}>
            Archive course
          </Button>
        </Card>
        <Card title="Archive rollout">
          <Field label="Rollout ID">
            <Input value={rolloutId} onChange={(event) => setRolloutId(event.target.value)} />
          </Field>
          <Button className="mt-3" busy={busy === "rollout"} onClick={() => void archive("rollout", rolloutId)}>
            Archive rollout
          </Button>
        </Card>
      </div>
    </div>
  );
}