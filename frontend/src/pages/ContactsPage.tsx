import { Plus } from "lucide-react";
import { useState } from "react";

import { api } from "../api/client";
import type { Contact, University } from "../api/types";
import { useAuth, useCurrentUser } from "../auth/AuthContext";
import { Badge, Button, Card, EmptyState, ErrorBanner, Field, Input, Modal, PageHeader, Select, Spinner, Table, Td } from "../components/ui";
import { isCsi } from "../lib/format";
import { errorMessage, useApi } from "../lib/useApi";

export function ContactsPage() {
  const user = useCurrentUser();
  const [university, setUniversity] = useState("");
  const universities = useApi(() => api.get<University[]>("/universities/"), []);
  const contacts = useApi(() => api.get<Contact[]>("/contacts/", { university }), [university]);
  const [editing, setEditing] = useState<Contact | "new" | null>(null);

  return (
    <div>
      <PageHeader
        title="University Contacts"
        subtitle="Deans, directors, academic teams, PMs and COs that CSI coordinates with."
        actions={
          isCsi(user.role) && (
            <Button onClick={() => setEditing("new")}>
              <Plus className="h-4 w-4" /> Add contact
            </Button>
          )
        }
      />
      <div className="mb-6 grid gap-3 md:grid-cols-2 lg:grid-cols-4">
        {(universities.data ?? []).map((item) => (
          <Card key={item.id}>
            <div className="text-sm font-semibold text-slate-800">
              {item.code} · {item.name}
            </div>
            <div className="mt-1 text-xs text-slate-500">{item.location}</div>
            <div className="mt-2 flex flex-wrap gap-1">
              <Badge tone={item.portal_login_enabled ? "emerald" : "slate"}>{item.portal_login_enabled ? "Portal enabled" : "No portal (CSI acts on behalf)"}</Badge>
              {item.requires_bos_approval && <Badge tone="amber">BOS required</Badge>}
            </div>
            <div className="mt-2 text-xs text-slate-500">Default coordinator: {item.default_coordinator?.full_name ?? "—"}</div>
          </Card>
        ))}
      </div>
      <Card>
        <div className="mb-3 w-56">
          <Select aria-label="University" value={university} onChange={(event) => setUniversity(event.target.value)} placeholder="All universities" options={(universities.data ?? []).map((item) => ({ value: item.id, label: item.code }))} />
        </div>
        <ErrorBanner message={contacts.error} />
        {contacts.loading && !contacts.data ? (
          <Spinner />
        ) : contacts.data?.length ? (
          <Table headers={["Name", "Designation", "University", "Campus", "Email", "Phone", "Portal", ""]}>
            {contacts.data.map((contact) => (
              <tr key={contact.id}>
                <Td className="font-medium">{contact.name}</Td>
                <Td>{contact.designation_display}</Td>
                <Td>{contact.university_code}</Td>
                <Td>{contact.campus_name ?? "—"}</Td>
                <Td>{contact.email || "—"}</Td>
                <Td>{contact.phone || "—"}</Td>
                <Td>{contact.has_portal_login ? <Badge tone="emerald">Login</Badge> : "—"}</Td>
                <Td>
                  {isCsi(user.role) && (
                    <Button variant="ghost" onClick={() => setEditing(contact)}>
                      Edit
                    </Button>
                  )}
                </Td>
              </tr>
            ))}
          </Table>
        ) : (
          <EmptyState>No contacts.</EmptyState>
        )}
      </Card>
      {editing && <ContactModal contact={editing === "new" ? null : editing} universities={universities.data ?? []} onClose={() => setEditing(null)} onSaved={() => void contacts.reload()} />}
    </div>
  );
}

function ContactModal({ contact, universities, onClose, onSaved }: { contact: Contact | null; universities: University[]; onClose: () => void; onSaved: () => void }) {
  const { meta } = useAuth();
  const [universityId, setUniversityId] = useState(contact?.university ?? universities[0]?.id ?? "");
  const [campusId, setCampusId] = useState(contact?.campus ?? "");
  const [name, setName] = useState(contact?.name ?? "");
  const [designation, setDesignation] = useState(contact?.designation ?? "dean");
  const [email, setEmail] = useState(contact?.email ?? "");
  const [phone, setPhone] = useState(contact?.phone ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const campuses = universities.find((item) => item.id === universityId)?.campuses ?? [];

  const save = async () => {
    setBusy(true);
    setError(null);
    const payload = { name, designation, email, phone, campus_id: campusId || null };
    try {
      if (contact) await api.patch(`/contacts/${contact.id}/`, payload);
      else await api.post("/contacts/", { ...payload, university_id: universityId });
      onSaved();
      onClose();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal open title={contact ? "Edit contact" : "Add contact"} onClose={onClose}>
      <div className="space-y-3">
        <ErrorBanner message={error} />
        <div className="grid grid-cols-2 gap-3">
          <Field label="University">
            <Select value={universityId} disabled={Boolean(contact)} onChange={(event) => setUniversityId(event.target.value)} options={universities.map((item) => ({ value: item.id, label: item.code }))} />
          </Field>
          <Field label="Campus">
            <Select value={campusId} onChange={(event) => setCampusId(event.target.value)} placeholder="University-wide" options={campuses.map((item) => ({ value: item.id, label: item.name }))} />
          </Field>
        </div>
        <Field label="Name">
          <Input value={name} onChange={(event) => setName(event.target.value)} />
        </Field>
        <Field label="Designation">
          <Select value={designation} onChange={(event) => setDesignation(event.target.value)} options={meta?.enums.ContactDesignation ?? []} />
        </Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Email">
            <Input type="email" value={email} onChange={(event) => setEmail(event.target.value)} />
          </Field>
          <Field label="Phone">
            <Input value={phone} onChange={(event) => setPhone(event.target.value)} />
          </Field>
        </div>
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button busy={busy} disabled={!name || !universityId} onClick={save}>
            Save
          </Button>
        </div>
      </div>
    </Modal>
  );
}
