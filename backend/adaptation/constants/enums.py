from django.db import models


class Role(models.TextChoices):
    CSI_COORDINATOR = "csi_coordinator", "CSI Coordinator"
    CONTENT = "content", "Content"
    TEAM_MEMBER = "team_member", "Team Member"
    INSTRUCTOR_VALIDATOR = "instructor_validator", "Instructor Validator"
    UNIVERSITY_USER = "university_user", "University User"
    LEADERSHIP = "leadership", "Leadership"


INTERNAL_ROLES = frozenset(
    {Role.CSI_COORDINATOR, Role.CONTENT, Role.TEAM_MEMBER, Role.LEADERSHIP}
)
UNIVERSITY_SCOPED_ROLES = frozenset({Role.UNIVERSITY_USER, Role.INSTRUCTOR_VALIDATOR})


class TeamCode(models.TextChoices):
    CSI_INFRA = "csi_infra", "CSI & Infra"
    CONTENT = "content", "Content"
    ACADEMIC_OPS = "academic_ops", "Academic Ops"
    PROGRAM_OPS = "program_ops", "Program Ops"
    PARTNERSHIP = "partnership", "Partnership"
    INSTRUCTORS = "instructors", "Instructors"


class ContactDesignation(models.TextChoices):
    DEAN = "dean", "Dean"
    DIRECTOR = "director", "Director"
    ACADEMIC_TEAM = "academic_team", "Academic Team"
    PM = "pm", "Program Manager"
    CO = "co", "Coordinator (CO)"
    OTHER = "other", "Other"


class PublishStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    PUBLISHED = "published", "Published"


class RolloutStatus(models.TextChoices):
    BASE_SHARED = "base_shared", "Base Shared"
    IN_REVIEW = "in_review", "In Review"
    ADOPTED_AS_IS = "adopted_as_is", "Adopted As-Is"
    UNIVERSITY_APPROVED = "university_approved", "University Approved"
    INSTRUCTOR_VALIDATION = "instructor_validation", "Instructor Validation"
    CHANGES_NEEDED = "changes_needed", "Changes Needed"
    CONFLICT_REVIEW = "conflict_review", "Conflict Review"
    VALIDATED = "validated", "Validated"
    CLOSED = "closed", "Closed"


class ApprovalType(models.TextChoices):
    UNIVERSITY_ACADEMIC = "university_academic", "University Academic Team"
    BOS = "bos", "Board of Studies (BOS)"
    DEAN_DIRECTOR = "dean_director", "Dean / Director"


class ApprovalDecision(models.TextChoices):
    APPROVED = "approved", "Approved"
    CHANGES_REQUESTED = "changes_requested", "Changes Requested"
    PENDING = "pending", "Pending"


class RequestType(models.TextChoices):
    SYLLABUS_ADDITION = "syllabus_addition", "Syllabus Addition"
    SYLLABUS_EDIT = "syllabus_edit", "Syllabus Edit"
    SYLLABUS_DELETION = "syllabus_deletion", "Syllabus Deletion"
    MODULE_SUBJECT_CHANGE = "module_subject_change", "Module / Subject Change"
    SLOT_FEASIBILITY = "slot_feasibility", "Slot Allocation & Feasibility"
    CURRICULUM_DEVIATION = "curriculum_deviation", "Curriculum Deviation"
    CLARIFICATION = "clarification", "Clarification"
    OTHER = "other", "Other"


class RequestSource(models.TextChoices):
    UNIVERSITY = "university", "University"
    INSTRUCTOR = "instructor", "Instructor"
    CSI = "csi", "CSI & Infra"
    PM_CO = "pm_co", "PM / CO"


class ChangeRequestStatus(models.TextChoices):
    LOGGED = "logged", "Logged"
    WITH_CONTENT = "with_content", "With Content"
    UPDATED_VERSION_READY = "updated_version_ready", "Updated Version Ready"
    SENT_TO_UNIVERSITY = "sent_to_university", "Sent To University"
    RESOLVED = "resolved", "Resolved"
    DECLINED = "declined", "Declined"
    WITHDRAWN = "withdrawn", "Withdrawn"
    ON_HOLD = "on_hold", "On Hold"


TERMINAL_REQUEST_STATUSES = frozenset(
    {ChangeRequestStatus.RESOLVED, ChangeRequestStatus.DECLINED, ChangeRequestStatus.WITHDRAWN}
)
SLA_PAUSED_REQUEST_STATUSES = frozenset(
    {ChangeRequestStatus.SENT_TO_UNIVERSITY, ChangeRequestStatus.ON_HOLD}
)


class Priority(models.TextChoices):
    LOW = "low", "Low"
    MEDIUM = "medium", "Medium"
    HIGH = "high", "High"
    URGENT = "urgent", "Urgent"


class SlaStatus(models.TextChoices):
    ON_TRACK = "on_track", "On Track"
    AT_RISK = "at_risk", "At Risk"
    BREACHED = "breached", "Breached"
    PAUSED = "paused", "Paused"
    MET = "met", "Met"


class CommunicationEntryType(models.TextChoices):
    COMMENT = "comment", "Comment"
    INTERACTION_LOG = "interaction_log", "Interaction Log"


class CommunicationChannel(models.TextChoices):
    PLATFORM = "platform", "Platform"
    CALL = "call", "Call"
    EMAIL = "email", "Email"
    MEETING = "meeting", "Meeting"


class Visibility(models.TextChoices):
    INTERNAL = "internal", "Internal"
    EXTERNAL = "external", "External"


class ValidationOutcome(models.TextChoices):
    APPROVED = "approved", "Approved"
    CHANGES_NEEDED = "changes_needed", "Changes Needed"
    CONFLICT_WITH_APPROVAL = "conflict_with_approval", "Conflicts With University Approval"


class AuditEntityType(models.TextChoices):
    ROLLOUT = "rollout", "Rollout"
    CHANGE_REQUEST = "change_request", "Change Request"
    COURSE_VERSION = "course_version", "Course Version"
    APPROVAL = "approval", "Approval"
    COMMUNICATION = "communication", "Communication"
    VALIDATION = "validation", "Validation"


class NotificationStatus(models.TextChoices):
    SENT = "sent", "Sent"
    FAILED = "failed", "Failed"
    SKIPPED = "skipped", "Skipped"
