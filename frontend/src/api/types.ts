export type Role = "csi_coordinator" | "csi_head" | "university_user" | "leadership";

export type Permission =
  | "manage_courses"
  | "manage_rollouts"
  | "approve_outgoing"
  | "approve_rollout"
  | "raise_request"
  | "work_request"
  | "review_request"
  | "comment_external"
  | "comment_internal"
  | "act_on_behalf"
  | "manage_contacts"
  | "view_dashboard"
  | "view_internal";

export type RolloutStatus = "pending_approval" | "sent_back" | "shared" | "in_review" | "approved" | "live";
export type ChangeRequestStatus = "open" | "pending_approval" | "sent_for_review" | "resolved" | "rejection_pending" | "rejected";
export type SlaStatus = "on_track" | "at_risk" | "breached" | "paused" | "met";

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
  terminal_request_statuses: string[];
  permissions: Choice[];
  role_permissions: Record<Role, Permission[]>;
  workflows: { rollout: WorkflowTransition[]; change_request: WorkflowTransition[] };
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
  /** True when a coordinator's action waits for the CSI Head before the university sees it. */
  needs_head_approval: boolean;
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
  open_request_count: number;
  /** Set (CSI/leadership only) when a newer NIAT base exists than this rollout has absorbed. */
  newer_base_version_number: number | null;
  shared_at: string;
  approved_at: string | null;
  live_at: string | null;
  updated_at: string;
}

export interface RolloutDetail extends Rollout {
  approved_by: UserBrief | null;
  approval_note: string;
  approval_on_behalf_of: string;
  shared_by: UserBrief;
  available_actions: AvailableAction[];
  /** Newest first, ending with the base version the rollout started from. */
  versions: CourseVersion[];
}

export interface Sla {
  status: SlaStatus;
  working_days: number;
  due_at: string;
  remaining_seconds: number;
  paused_seconds: number;
}

export interface ChangeRequest {
  id: string;
  reference_code: string;
  rollout: string;
  rollout_status: RolloutStatus;
  university: string;
  university_code: string;
  course: string;
  course_code: string;
  course_title: string;
  term: string;
  term_code: string;
  request_type: string;
  request_type_display: string;
  target_module_or_topic: string;
  description: string;
  priority: string;
  status: ChangeRequestStatus;
  status_display: string;
  status_changed_at: string;
  resolution_reason: string;
  owner: UserBrief | null;
  created_by: UserBrief;
  on_behalf_of: string;
  resolved_in_version: VersionBrief | null;
  sla: Sla;
  available_actions: AvailableAction[];
  created_at: string;
  updated_at: string;
}

export interface Communication {
  id: string;
  change_request: string | null;
  change_request_code: string | null;
  rollout: string;
  entry_type: "comment" | "interaction_log";
  channel: string;
  author: UserBrief;
  on_behalf_of: string;
  participants_text: string;
  contacts: Contact[];
  occurred_at: string;
  body: string;
  attachment_url: string;
  attachment_file_url: string;
  attachment_name: string;
}

export interface AuditLog {
  id: string;
  entity_type: string;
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

export interface RequestRow {
  id: string;
  reference_code: string;
  university_code: string;
  course_code: string;
  term_code: string;
  request_type: string;
  status: ChangeRequestStatus;
  priority: string;
  owner_name: string;
  sla_status: SlaStatus;
  sla_due_at: string;
  updated_at: string;
}

export interface HeatmapCell {
  rollout_id: string;
  university_code: string;
  course_code: string;
  status: RolloutStatus;
  open_requests: number;
  version_label: string;
}

export interface Heatmap {
  term: { id: string; code: string; name: string } | null;
  universities: { code: string; name: string }[];
  courses: { code: string; title: string }[];
  cells: HeatmapCell[];
}

export interface Dashboard {
  open_requests: number;
  waiting_on_university: number;
  rollouts_by_status: Partial<Record<RolloutStatus, number>>;
  sla_summary: Record<SlaStatus, number>;
  sla_compliance: { resolved: number; met: number; breached: number; compliance_pct: number | null };
  needs_attention: RequestRow[];
  open_by_university: { university_code: string; total: number; by_status: Partial<Record<ChangeRequestStatus, number>> }[];
  weekly_trend: { week_start: string; created: number; resolved: number; breached: number; compliance_pct: number | null }[];
  heatmap: Heatmap;
}

export interface Notification {
  id: string;
  title: string;
  actor: UserBrief;
  rollout: string | null;
  change_request: string | null;
  read_at: string | null;
  created_at: string;
}

export interface Inbox {
  unread_count: number;
  results: Notification[];
}
