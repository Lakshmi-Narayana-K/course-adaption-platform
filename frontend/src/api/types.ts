export type Role = "csi_admin" | "csi_member" | "university_admin" | "university_member" | "platform_admin";

export type Permission =
  | "manage_courses"
  | "manage_rollouts"
  | "approve_outgoing"
  | "review_rollout"
  | "comment"
  | "log_interaction"
  | "act_on_behalf"
  | "manage_contacts"
  | "view_dashboard"
  | "view_internal";

export type RolloutStatus =
  | "awaiting_csi_head"
  | "csi_head_changes_requested"
  | "awaiting_university_review"
  | "university_edits_requested"
  | "approved_by_university"
  | "live";
export type WaitingOn = "csi_head" | "csi_team" | "university" | "nobody";
export type SlaStatus = "on_track" | "at_risk" | "breached" | "met";

export interface Choice {
  value: string;
  label: string;
}

export interface WorkflowTransition {
  action: string;
  label: string;
  from_states: string[];
  to_state: string;
  permission: Permission;
  requires_reason: boolean;
}

export interface Meta {
  enums: Record<string, Choice[]>;
  csi_head_review_statuses: RolloutStatus[];
  permissions: Choice[];
  role_permissions: Record<Role, Permission[]>;
  workflows: { rollout: WorkflowTransition[] };
}

export interface UserBrief {
  id: number;
  username: string;
  full_name: string;
  email: string;
  role: Role | null;
}

export interface Program {
  id: string;
  code: string;
  name: string;
}

export interface AuthUser extends UserBrief {
  role: Role;
  role_display: string;
  program: Program | null;
  university: { id: string; code: string; name: string } | null;
  permissions: Permission[];
}

export interface Term {
  id: string;
  program: string;
  code: string;
  name: string;
  start_date: string;
  end_date: string;
}

export interface University {
  id: string;
  program: string;
  name: string;
  code: string;
  location: string;
  portal_login_enabled: boolean;
  default_coordinator: UserBrief | null;
}

export interface Contact {
  id: string;
  university: string;
  university_code: string;
  name: string;
  designation: string;
  designation_display: string;
  email: string;
  phone: string;
  has_portal_login: boolean;
}

export interface VersionBrief {
  id: string;
  label: string;
  is_base: boolean;
  university_code?: string | null;
  created_at: string;
}

export interface Course {
  id: string;
  program: string;
  code: string;
  title: string;
  description: string;
  latest_base_version: VersionBrief | null;
}

export interface CourseVersion {
  id: string;
  course: string;
  course_code: string;
  rollout: string | null;
  university_code: string | null;
  version_number: number;
  label: string;
  is_base: boolean;
  artifact_url: string;
  artifact_file_url: string;
  artifact_original_name: string;
  notes: string;
  created_by: UserBrief;
  created_at: string;
}

export interface AvailableAction {
  action: string;
  label: string;
  to_state: string;
  requires_reason: boolean;
  /** True when CSI records a university decision and must name the contact it is for. */
  needs_on_behalf_of: boolean;
}

export interface Rollout {
  id: string;
  university: { id: string; code: string; name: string };
  course: { id: string; code: string; title: string };
  term: { id: string; code: string; name: string };
  coordinator: UserBrief | null;
  base_version: VersionBrief;
  current_version: VersionBrief;
  status: RolloutStatus;
  status_display: string;
  status_changed_at: string;
  waiting_on: WaitingOn;
  /** Open university edit request: the clock runs until the revision is back with them. */
  edit_sla: EditSla | null;
  edits_requested_at: string | null;
  /** Set (internal roles only) when a newer NIAT base exists than this rollout has absorbed. */
  newer_base_version_number: number | null;
  raised_at: string;
  sent_to_university_at: string | null;
  approved_at: string | null;
  live_at: string | null;
  updated_at: string;
}

export interface RolloutDetail extends Rollout {
  approved_by: UserBrief | null;
  approval_note: string;
  approval_on_behalf_of: string;
  raised_by: UserBrief;
  released_version: VersionBrief | null;
  available_actions: AvailableAction[];
  /** Newest first, ending with the base version the rollout started from. */
  versions: CourseVersion[];
}

export interface EditSla {
  status: SlaStatus;
  due_at: string;
  remaining_seconds: number;
}

export interface Communication {
  id: string;
  course: string;
  rollout: string | null;
  entry_type: "comment" | "interaction_log";
  channel: string;
  visibility: "internal" | "external";
  author: UserBrief;
  on_behalf_of: string;
  participants_text: string;
  contacts: Contact[];
  occurred_at: string;
  body: string;
  attachment_url: string;
  attachment_file_url: string;
  attachment_name: string;
  created_at: string;
}

export interface AuditLog {
  id: string;
  entity_type: string;
  rollout: string | null;
  course: string | null;
  actor: UserBrief;
  on_behalf_of: string;
  event_type: string;
  from_status: string;
  to_status: string;
  before_data: Record<string, unknown>;
  after_data: Record<string, unknown>;
  duration_in_previous_status_sec: number | null;
  created_at: string;
}

export interface AttentionRow {
  rollout_id: string;
  university_code: string;
  course_code: string;
  term_code: string;
  status: RolloutStatus;
  coordinator_name: string;
  sla_status: SlaStatus;
  sla_due_at: string;
}

export interface HeatmapCell {
  rollout_id: string;
  university_code: string;
  course_code: string;
  status: RolloutStatus;
  edit_rounds: number;
  version_label: string;
}

export interface Heatmap {
  term: { id: string; code: string; name: string } | null;
  universities: { code: string; name: string }[];
  courses: { code: string; title: string }[];
  cells: HeatmapCell[];
}

export interface Dashboard {
  rollouts_by_status: Partial<Record<RolloutStatus, number>>;
  waiting_on: Partial<Record<WaitingOn, number>>;
  open_edit_requests: number;
  edit_sla: Record<"on_track" | "at_risk" | "breached", number>;
  edit_sla_compliance: { completed: number; met: number; breached: number; compliance_pct: number | null };
  needs_attention: AttentionRow[];
  by_university: { university_code: string; total: number; by_status: Partial<Record<RolloutStatus, number>> }[];
  weekly_trend: { week_start: string; requested: number; returned: number; breached: number; compliance_pct: number | null }[];
  heatmap: Heatmap;
}

export interface Notification {
  id: string;
  title: string;
  actor: UserBrief;
  rollout: string | null;
  course: string | null;
  read_at: string | null;
  created_at: string;
}

export interface Inbox {
  unread_count: number;
  results: Notification[];
}
