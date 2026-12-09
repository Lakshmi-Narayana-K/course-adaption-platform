export type Role =
  | "csi_coordinator"
  | "content"
  | "team_member"
  | "instructor_validator"
  | "university_user"
  | "leadership";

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
  allowed_roles: string[];
  requires_reason: boolean;
  guard: string | null;
}

export interface Meta {
  enums: Record<string, Choice[]>;
  terminal_request_statuses: string[];
  workflows: { rollout: WorkflowTransition[]; change_request: WorkflowTransition[] };
}

export interface UserBrief {
  id: number;
  username: string;
  full_name: string;
  email: string;
  role: Role | null;
}

export interface Team {
  id: string;
  code: string;
  name: string;
  description?: string;
}

export interface Program {
  id: string;
  code: string;
  name: string;
}

export interface AuthUser extends UserBrief {
  role: Role;
  role_display: string;
  team: Team | null;
  program: Program | null;
  university: { id: string; code: string; name: string } | null;
  campus: { id: string; name: string } | null;
  is_read_only: boolean;
}

export interface Term {
  id: string;
  program: string;
  code: string;
  name: string;
  start_date: string;
  end_date: string;
}

export interface Campus {
  id: string;
  university: string;
  name: string;
  code: string;
}

export interface University {
  id: string;
  program: string;
  name: string;
  code: string;
  location: string;
  portal_login_enabled: boolean;
  requires_bos_approval: boolean;
  default_coordinator: UserBrief | null;
  campuses: Campus[];
}

export interface Contact {
  id: string;
  university: string;
  university_code: string;
  campus: string | null;
  campus_name: string | null;
  name: string;
  designation: string;
  designation_display: string;
  email: string;
  phone: string;
  has_portal_login: boolean;
}

export interface Course {
  id: string;
  program: string;
  code: string;
  title: string;
  description: string;
  base_content_hours: string;
  modules_json: { name: string }[];
}

export interface CourseVersion {
  id: string;
  course: string;
  course_code: string;
  university: string | null;
  university_code: string | null;
  term: string | null;
  term_code: string | null;
  version_label: string;
  publish_status: "draft" | "published";
  is_base: boolean;
  parent_version: string | null;
  parent_version_label: string | null;
  is_deviation_from_base: boolean;
  deviation_summary: string;
  artifact_url: string;
  artifact_file_url: string;
  artifact_original_name: string;
  content_hours: string;
  self_learning_hours: string;
  changelog: string;
  created_by: UserBrief;
  created_at: string;
}

export interface VersionBrief {
  id: string;
  version_label: string;
  is_base: boolean;
  is_deviation_from_base: boolean;
}

export interface AvailableAction {
  action: string;
  label: string;
  to_state: string;
  requires_reason: boolean;
}

export interface Rollout {
  id: string;
  university: { id: string; code: string; name: string };
  course: { id: string; code: string; title: string };
  term: { id: string; code: string; name: string };
  coordinator: UserBrief | null;
  base_version: VersionBrief;
  active_version: VersionBrief;
  status: string;
  status_display: string;
  status_changed_at: string;
  open_request_count: number;
  shared_at: string;
  closed_at: string | null;
  updated_at: string;
}

export interface CourseLink {
  label: string;
  url: string;
}

export interface RolloutDetail extends Rollout {
  skip_instructor_validation: boolean;
  skip_validation_reason: string;
  conflict_resolution_notes: string;
  checklist_syllabus_aligned: boolean;
  checklist_changes_implemented: boolean;
  checklist_approvals_received: boolean;
  checklist_course_links_available: boolean;
  course_links_json: CourseLink[];
  requires_bos_approval: boolean;
  shared_by: UserBrief;
  available_actions: AvailableAction[];
  completion_blockers: string[];
  signoff: { university_signoff: boolean; bos: boolean };
}

export interface Approval {
  id: string;
  course_version: string;
  version_label: string;
  approval_type: string;
  approval_type_display: string;
  approver_name: string;
  decision: string;
  decided_at: string;
  evidence_url: string;
  evidence_file_url: string;
  notes: string;
  recorded_by: UserBrief;
  on_behalf_of: string;
}

export interface ValidationFeedback {
  id: string;
  campus_name: string | null;
  version_label: string;
  validator: UserBrief;
  outcome: string;
  is_non_syllabus_fix: boolean;
  notes: string;
  created_at: string;
}

export interface SlotInfo {
  id: string;
  university: string;
  university_code: string;
  course: string;
  course_code: string;
  term: string;
  term_code: string;
  allotted_hours: string;
  content_hours: string;
  self_learning_hours: string;
  notes: string;
  fit_status: "fits" | "over" | "unknown";
}

export interface SlotFitRow {
  university_id: string;
  university_code: string;
  university_name: string;
  slot_id: string | null;
  allotted_hours: string | null;
  content_hours: string;
  self_learning_hours: string | null;
  fit_status: "fits" | "over" | "unknown";
  rollout_id: string | null;
  rollout_status: string | null;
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
  rollout_status: string;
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
  current_hours: string | null;
  proposed_hours: string | null;
  proposed_classroom_hours: string | null;
  proposed_self_learning_hours: string | null;
  source: string;
  status: string;
  status_display: string;
  status_changed_at: string;
  resolution_reason: string;
  owner: UserBrief | null;
  assigned_content: UserBrief | null;
  involved_teams: Team[];
  created_by: UserBrief;
  on_behalf_of: string;
  priority: string;
  due_date: string | null;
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
  visibility: "internal" | "external";
  author: UserBrief;
  on_behalf_of: string;
  participants_text: string;
  contacts: Contact[];
  occurred_at: string;
  body: string;
  external_id: string | null;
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
  status: string;
  priority: string;
  owner_name: string;
  sla_status: SlaStatus;
  sla_due_at: string;
  updated_at: string;
}

export interface CsiDashboard {
  my_open_items: RequestRow[];
  pending_triage: RequestRow[];
  overdue: RequestRow[];
  at_risk: RequestRow[];
  sla_summary: Record<SlaStatus, number>;
  open_by_university: { university_code: string; total: number; by_status: Record<string, number> }[];
  rollouts_by_status: Record<string, number>;
  awaiting_validation: number;
  in_conflict_review: number;
}

export interface ContentDashboard {
  queue_by_course: { course_code: string; count: number; requests: RequestRow[] }[];
  assigned_to_me: RequestRow[];
  ready_for_csi: number;
}

export interface HeatmapCell {
  rollout_id: string;
  university_code: string;
  course_code: string;
  status: string;
  open_requests: number;
  is_deviation: boolean;
}

export interface LeadershipDashboard {
  pending_by_status: Record<string, number>;
  sla_summary: Record<SlaStatus, number>;
  sla_compliance: { resolved: number; met: number; breached: number; compliance_pct: number | null };
  avg_turnaround_by_university: { university_code: string; resolved_count: number; avg_turnaround_hours: number }[];
  weekly_trend: { week_start: string; created: number; resolved: number; breached: number; compliance_pct: number | null }[];
  stuck_days: number;
  stuck_requests: RequestRow[];
  heatmap: {
    term: { id: string; code: string; name: string } | null;
    universities: { code: string; name: string }[];
    courses: { code: string; title: string }[];
    cells: HeatmapCell[];
  };
  deviations: {
    version_id: string;
    course_code: string;
    university_code: string;
    term_code: string;
    version_label: string;
    deviation_summary: string;
  }[];
}
