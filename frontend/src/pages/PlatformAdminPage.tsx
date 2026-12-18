import { useState } from "react";

import { api } from "../api/client";
import type { Role, University, UserBrief } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { useToast } from "../components/Toast";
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
  const toast = useToast();
  const users = useApi(() => api.get<PortalUser[]>("/platform/users/"), []);
  const universities = useApi(() => api.get<University[]>("/universities/"), []);
  const csiUsers = useApi(() => api.get<UserBrief[]>("/users/"), []);
  const [courseId, setCourseId] = useState("");
  const [courseCode, setCourseCode] = useState("");
  const [rolloutId, setRolloutId] = useState("");
  const [univId, setUnivId] = useState("");
  const [coordinatorId, setCoordinatorId] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [errors, setErrors] = useState<Record<string, string | null>>({});

  const roles = meta?.enums.Role ?? [];

  const setCardError = (key: string, msg: string | null) =>
    setErrors((prev) => ({ ...prev, [key]: msg }));

  const setRole = async (userId: number, role: string) => {
    setBusy(String(userId));
    setCardError("users", null);
    try {
      await api.patch(`/platform/users/${userId}/`, { role });
      toast("Role updated.");
      await users.reload();
    } catch (err) {
      setCardError("users", errorMessage(err));
    } finally {
      setBusy(null);
    }
  };

  const archive = async (kind: "course" | "rollout", id: string) => {
    const trimmed = id.trim();
    if (!trimmed) return;
    if (!window.confirm(`Archive this ${kind} (${trimmed})? It will be hidden from active lists.`)) return;
    setBusy(kind);
    setCardError(kind, null);
    try {
      await api.post(`/platform/${kind}s/${trimmed}/archive/`);
      toast(`${kind === "course" ? "Course" : "Rollout"} archived.`);
      if (kind === "course") setCourseId("");
      else setRolloutId("");
    } catch (err) {
      setCardError(kind, errorMessage(err));
    } finally {
      setBusy(null);
    }
  };

  const archiveByCode = async () => {
    const trimmed = courseCode.trim().toUpperCase();
    if (!trimmed) return;
    if (!window.confirm(`Archive course ${trimmed} and its rollouts?`)) return;
    setBusy("code");
    setCardError("code", null);
    try {
      await api.post("/platform/courses/archive-by-code/", { code: trimmed });
      toast(`Course ${trimmed} archived.`);
      setCourseCode("");
    } catch (err) {
      setCardError("code", errorMessage(err));
    } finally {
      setBusy(null);
    }
  };

  const onSelectUniversity = (id: string) => {
    setUnivId(id);
    setCardError("coord", null);
    const uni = (universities.data ?? []).find((u) => u.id === id);
    setCoordinatorId(uni?.default_coordinator ? String(uni.default_coordinator.id) : "");
  };

  const saveCoordinator = async () => {
    if (!univId || !coordinatorId) return;
    setBusy("coord");
    setCardError("coord", null);
    try {
      await api.patch(`/platform/universities/${univId}/coordinator/`, {
        default_coordinator_id: coordinatorId,
      });
      toast("Default coordinator updated.");
      await universities.reload();
    } catch (err) {
      setCardError("coord", errorMessage(err));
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
      <Card title="Portal users">
        <ErrorBanner message={errors.users ?? null} />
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
              onChange={(event) => onSelectUniversity(event.target.value)}
              placeholder="Choose university"
              options={(universities.data ?? []).map((u) => ({
                value: u.id,
                label: u.default_coordinator ? `${u.code} (${u.default_coordinator.full_name})` : u.code,
              }))}
            />
          </Field>
          <Field label="CSI coordinator">
            <Select
              aria-label="Coordinator"
              value={coordinatorId}
              onChange={(event) => {
                setCoordinatorId(event.target.value);
                setCardError("coord", null);
              }}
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
        {errors.coord && <div className="mt-3"><ErrorBanner message={errors.coord} /></div>}
      </Card>
      <div className="grid gap-4 md:grid-cols-3">
        <Card title="Archive course (code)">
          <Field label="Course code" hint="e.g. E2E101">
            <Input
              value={courseCode}
              onChange={(event) => {
                setCourseCode(event.target.value);
                setCardError("code", null);
              }}
            />
          </Field>
          {errors.code && <div className="mt-2"><ErrorBanner message={errors.code} /></div>}
          <Button className="mt-3" busy={busy === "code"} disabled={!courseCode.trim()} onClick={() => void archiveByCode()}>
            Archive by code
          </Button>
        </Card>
        <Card title="Archive course (UUID)">
          <Field label="Course ID">
            <Input
              value={courseId}
              onChange={(event) => {
                setCourseId(event.target.value);
                setCardError("course", null);
              }}
            />
          </Field>
          {errors.course && <div className="mt-2"><ErrorBanner message={errors.course} /></div>}
          <Button className="mt-3" busy={busy === "course"} disabled={!courseId.trim()} onClick={() => void archive("course", courseId)}>
            Archive course
          </Button>
        </Card>
        <Card title="Archive rollout">
          <Field label="Rollout ID">
            <Input
              value={rolloutId}
              onChange={(event) => {
                setRolloutId(event.target.value);
                setCardError("rollout", null);
              }}
            />
          </Field>
          {errors.rollout && <div className="mt-2"><ErrorBanner message={errors.rollout} /></div>}
          <Button className="mt-3" busy={busy === "rollout"} disabled={!rolloutId.trim()} onClick={() => void archive("rollout", rolloutId)}>
            Archive rollout
          </Button>
        </Card>
      </div>
    </div>
  );
}