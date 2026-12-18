export type Role =
  | "csi_admin"
  | "csi_member"
  | "university_admin"
  | "university_member"
  | "platform_admin"
  | "content_team"
  | "program_ops"
  | "instructor_ops";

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
  | "view_internal"
  | "prepare_content"
  | "load_teachos"
  | "request_adaptation"
  | "manage_university_requirements"
  | "record_deviations"
  | "view_delivery"
  | "log_delivery_feedback"
  | "manage_platform"
  | "manage_calendars"
  | "manage_batches";

export type InitiatedBySide = "csi" | "university" | "program_ops";

export type RolloutStatus =
  | "adaptation_requested"
  | "adaptation_declined"
  | "preparing_for_university"
  | "awaiting_csi_head"
  | "csi_head_changes_requested"
  | "awaiting_university_review"
  | "university_edits_requested"
  | "approved_by_university"
  | "with_content_team"
  | "csi_sequence_review"
  | "with_program_ops"
  | "live"
  | "completed";
/** What the content team is working on while a rollout is with them. */
export type ContentStage = "course_creation" | "portal_loading" | "prod_sequence_prep" | "fixing_issues";
/** The CSI Head's review of a coordinator's base version or course edit. */
export type ReviewStatus = "awaiting_csi_head" | "approved" | "changes_requested" | "superseded";
export type WaitingOn = "csi_head" | "csi_team" | "university" | "content_team" | "program_ops" | "nobody";
export type SlaStatus = "on_track" | "at_risk" | "breached" | "met";
export type SlotFeasibilityStatus = "fits" | "fits_with_buffer" | "overflow" | "estimate_missing" | "unconfigured";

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
  role_display?: string | null;
  university_code?: string | null;
}

export interface BatchSemester {
  semester_number: number;
  label: string;
  label_with_dates: string;
  start_date: string;
  end_date: string;
  is_current: boolean;
  is_next: boolean;
}

export interface BatchCurriculumGroup {
  semester_number: number;
  courses: { course_id: string; course_code: string; course_title: string }[];
}

export interface Batch {
  id: string;
  program: string;
  name: string;
  intake_year: number | null;
  intake_label: string;
  intake_display: string;
  display_name: string;
  start_date: string;
  total_semesters: number;
  current_semester_number: number;
  universities: { id: string; code: string; name: string }[];
  semesters: BatchSemester[];
  curriculum: BatchCurriculumGroup[];
  is_active: boolean;
  created_at: string;
  updated_at: string;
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
  adaptation_calendar_ready?: boolean | null;
}

export interface UniversityTermCalendar {
  id: string;
  university: { id: string; code: string; name: string };
  term: { id: string; code: string; name: string } | null;
  batch?: { id: string; name: string; display_name: string } | null;
  semester_number?: number | null;
  scope_label?: string;
  start_date: string;
  end_date: string;
  teaching_days_per_week: number;
  exam_prep_days: number;
  excluded_days: number;
  buffer_slots: number;
  notes: string;
  updated_by: UserBrief | null;
  raw_working_days: number;
  net_teaching_days: number;
  teaching_weeks: number;
  updated_at: string;
}

export interface SlotSummary {
  status: SlotFeasibilityStatus;
  status_display: string;
  required_slots: number | null;
  total_available_slots: number | null;
  delta: number | null;
  ltp_label: string;
  ltp_source: "university_override" | "course_default";
  weekly_ltp_classes: number;
}

export interface SlotFeasibility {
  status: SlotFeasibilityStatus;
  status_display: string;
  missing: string[];
  raw_working_days: number | null;
  net_teaching_days: number | null;
  teaching_days_per_week: number | null;
  teaching_weeks: number | null;
  ltp: {
    credits: number | null;
    lecture: number;
    tutorial: number;
    practice: number;
    weekly_total: number;
    source: "university_override" | "course_default";
    course_default: {
      lecture: number;
      tutorial: number;
      practice: number;
    };
  };
  base_available_slots: number | null;
  buffer_slots: number;
  total_available_slots: number | null;
  required_slots: number | null;
  delta: number | null;
  calendar_id: string | null;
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
  portal_user?: { id: number; username: string; email: string } | null;
}

export interface VersionBrief {
  id: string;
  label: string;
  is_base: boolean;
  university_code?: string | null;
  review_status?: ReviewStatus;
  created_at: string;
}

export interface Course {
  id: string;
  program: string;
  code: string;
  title: string;
  description: string;
  credits: number | null;
  credits_override_note?: string;
  is_test_data?: boolean;
  lecture_classes_per_week: number;
  tutorial_classes_per_week: number;
  practice_classes_per_week: number;
  weekly_ltp_classes: number;
  /** The latest base version the CSI Head approved: what new rollouts start from. */
  latest_base_version: VersionBrief | null;
  /** A coordinator's base version waiting for the CSI Head, or the latest one sent back (CSI only). */
  pending_base_version: CourseVersion | null;
  /** A coordinator's edit to the course details waiting for the CSI Head, or sent back (CSI only). */
  pending_edit: CourseEditProposal | null;
}

export type CourseEditFields = Partial<
  Pick<
    Course,
    | "code"
    | "title"
    | "description"
    | "credits"
    | "credits_override_note"
    | "lecture_classes_per_week"
    | "tutorial_classes_per_week"
    | "practice_classes_per_week"
  >
>;

export interface CourseEditProposal {
  id: string;
  course: string;
  course_code: string;
  proposed_data: CourseEditFields;
  previous_data: CourseEditFields;
  status: ReviewStatus;
  proposed_by: UserBrief;
  reviewed_by: UserBrief | null;
  reviewed_at: string | null;
  review_note: string;
  created_at: string;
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
  review_status: ReviewStatus;
  review_status_display: string;
  reviewed_by: UserBrief | null;
  reviewed_at: string | null;
  review_note: string;
}

export interface AvailableAction {
  action: string;
  label: string;
  to_state: string;
  requires_reason: boolean;
}

/**
 * One round of changes someone asked for. A university round stays open until CSI sends a
 * revision ("with_csi_head" while the Head reviews it); a CSI Head round until the coordinator
 * resubmits; a CSI round to the content team until they hand back for testing.
 */
export interface RequestedEdit {
  id: string;
  description: string;
  added_later: boolean;
  /** Null for a university until the revision reaches it. */
  done: boolean | null;
  done_at: string | null;
  done_by: UserBrief | null;
  addressed_in_version: VersionBrief | null;
}

export interface RequestRound {
  id: string;
  requested_by: "university" | "csi_head" | "csi_team" | "program_ops";
  about: "document";
  requested_by_user: UserBrief;
  requested_at: string;
  reason: string;
  version: string | null;
  state: "open" | "with_csi_head" | "addressed";
  addressed_at: string | null;
  addressed_version: string | null;
  /** The separate points of a university's request (empty for older or internal rounds). */
  edits: RequestedEdit[];
}

export interface Rollout {
  id: string;
  university: { id: string; code: string; name: string };
  course: { id: string; code: string; title: string };
  term: { id: string; code: string; name: string } | null;
  batch?: { id: string; name: string; display_name: string; intake_year: number | null; intake_label: string } | null;
  semester_number?: number | null;
  semester_label?: string;
  completed_at?: string | null;
  coordinator: UserBrief | null;
  base_version: VersionBrief;
  current_version: VersionBrief;
  status: RolloutStatus;
  status_display: string;
  status_changed_at: string;
  waiting_on: WaitingOn;
  is_tentative: boolean;
  initiated_by_side: InitiatedBySide;
  initiated_by_side_display: string;
  adaptation_request_note?: string;
  adaptation_decline_reason?: string;
  slot_overflow_override_reason?: string;
  bos_meeting_date?: string | null;
  bos_resolution_reference?: string;
  bos_minutes_url?: string;
  /** Open university edit request: the clock runs until the revision is back with them. */
  edit_sla: EditSla | null;
  edits_requested_at: string | null;
  /** Set (internal roles only) when a newer NIAT base exists than this rollout has absorbed. */
  newer_base_version_number: number | null;
  raised_at: string;
  sent_to_university_at: string | null;
  approved_at: string | null;
  approval_reference_url: string;
  /** Post-approval internal delivery phase (null for universities). */
  handed_to_content_at: string | null;
  content_team: { id: string; name: string } | null;
  content_stage: ContentStage | "" | null;
  content_stage_display: string | null;
  learning_portal_url: string | null;
  prod_sequence_url: string | null;
  prod_sequence_submitted_at: string | null;
  lecture_classes_per_week: number | null;
  tutorial_classes_per_week: number | null;
  practice_classes_per_week: number | null;
  estimated_slots_required: number | null;
  available_slots_note: string | null;
  slot_summary: SlotSummary | null;
  handed_to_program_ops_at: string | null;
  teachos_loaded_at: string | null;
  teachos_reference: string | null;
  live_at: string | null;
  updated_at: string;
}

export interface ContentTeam {
  id: string;
  name: string;
  members: UserBrief[];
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
  /** Newest first. */
  requests: RequestRound[];
  /** The note explaining the current content stage (internal only). */
  content_stage_note: { note: string; by: UserBrief; at: string } | null;
  /** Automated LTP + university term calendar slot feasibility (internal only). */
  slot_feasibility: SlotFeasibility | null;
  deviations?: RolloutDeviation[];
}

export interface RolloutDeviation {
  id: string;
  category: string;
  category_display: string;
  summary: string;
  differs_from_base: string;
  bos_reason: string;
  recorded_by: UserBrief;
  created_at: string;
}

export interface UniversityRequirement {
  id: string;
  category: string;
  category_display: string;
  title: string;
  body: string;
  recorded_by: UserBrief;
  created_at: string;
  updated_at: string;
}

export interface DeliveryFeedback {
  id: string;
  rollout: {
    id: string;
    label: string;
    university: { id: string; code: string; name: string };
    course: { id: string; code: string; title: string };
    term: { id: string; code: string } | null;
    batch?: { id: string; name: string; display_name: string } | null;
    semester_number?: number | null;
    semester_label?: string;
  };
  channel: string;
  channel_display: string;
  body: string;
  zoho_ticket_url: string;
  status: string;
  status_display: string;
  owner: UserBrief | null;
  reported_by: UserBrief;
  created_at: string;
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
  university_code: string | null;
  course_code: string | null;
  term_code: string | null;
  batch_name?: string | null;
  semester_number?: number | null;
  semester_label?: string | null;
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

export interface SlotAttentionRow {
  rollout_id: string;
  university_code: string;
  course_code: string;
  term_code: string;
  status: RolloutStatus;
  slot_status: SlotFeasibilityStatus;
  slot_status_display: string;
  required_slots: number | null;
  total_available_slots: number | null;
  delta: number | null;
  ltp_label: string;
  ltp_source: "university_override" | "course_default";
  coordinator_name: string;
}

export interface DeliveryPipelineStage {
  status: RolloutStatus;
  label: string;
  count: number;
  oldest_since: string | null;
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

export interface BatchCurrentGroup {
  batch_id: string;
  batch_name: string;
  semester_number: number;
  semester_label: string;
  universities: { code: string; name: string }[];
  courses: { code: string; title: string }[];
  cells: {
    rollout_id: string;
    university_code: string;
    course_code: string;
    status: RolloutStatus;
    version_label: string;
  }[];
}

export interface BatchNextWarning {
  batch_id: string;
  batch_name: string;
  semester_number: number;
  semester_label: string;
  start_date: string;
  within_six_weeks: boolean;
  not_raised: {
    university_id: string;
    university_code: string;
    course_id: string;
    course_code: string;
    course_title: string;
  }[];
  not_approved_within_six_weeks: {
    rollout_id: string;
    university_code: string;
    course_code: string;
    status: RolloutStatus;
    status_display: string;
  }[];
}

export interface WaitingOnCsiBreakdown {
  edits_open: number;
  to_hand_over: number;
  sequence_reviews: number;
  head_changes_requested: number;
  preparing: number;
  adaptation_requests: number;
  course_edits_sent_back: number;
}

export interface Dashboard {
  rollouts_by_status: Partial<Record<RolloutStatus, number>>;
  waiting_on: Partial<Record<WaitingOn, number>>;
  waiting_on_csi_breakdown?: WaitingOnCsiBreakdown;
  open_edit_requests: number;
  edit_sla: Record<"on_track" | "at_risk" | "breached", number>;
  edit_sla_compliance: { completed: number; met: number; breached: number; compliance_pct: number | null };
  needs_attention: AttentionRow[];
  slot_feasibility: Record<SlotFeasibilityStatus, number>;
  slot_attention: SlotAttentionRow[];
  delivery_pipeline: DeliveryPipelineStage[];
  by_university: { university_code: string; total: number; by_status: Partial<Record<RolloutStatus, number>> }[];
  weekly_trend: { week_start: string; requested: number; returned: number; breached: number; compliance_pct: number | null }[];
  heatmap: Heatmap;
  batch_current?: BatchCurrentGroup[];
  batch_next?: BatchNextWarning[];
}

export interface Notification {
  id: string;
  title: string;
  /** What changed: reason, note, edited fields, version notes, team, stage or beta link. */
  detail: string;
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
