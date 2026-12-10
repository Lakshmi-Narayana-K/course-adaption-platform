from django.db import models


class Role(models.TextChoices):
    CSI_COORDINATOR = "csi_coordinator", "CSI Coordinator"
    CSI_HEAD = "csi_head", "CSI Head"
    UNIVERSITY_USER = "university_user", "University"
    LEADERSHIP = "leadership", "Leadership"


INTERNAL_ROLES = frozenset({Role.CSI_COORDINATOR, Role.CSI_HEAD, Role.LEADERSHIP})
CSI_ROLES = frozenset({Role.CSI_COORDINATOR, Role.CSI_HEAD})


class ContactDesignation(models.TextChoices):
    DEAN = "dean", "Dean"
    DIRECTOR = "director", "Director"
    ACADEMIC_TEAM = "academic_team", "Academic Team"
    PM = "pm", "Program Manager"
    CO = "co", "Coordinator (CO)"
    OTHER = "other", "Other"


class RolloutStatus(models.TextChoices):
    PENDING_APPROVAL = "pending_approval", "Awaiting CSI Head"
    SENT_BACK = "sent_back", "Sent Back"
    SHARED = "shared", "Shared"
    IN_REVIEW = "in_review", "In Review"
    APPROVED = "approved", "Approved"
    LIVE = "live", "Live"


# Not yet released to the university: hidden from university users entirely.
UNRELEASED_ROLLOUT_STATUSES = frozenset({RolloutStatus.PENDING_APPROVAL, RolloutStatus.SENT_BACK})


class RequestType(models.TextChoices):
    SYLLABUS_ADDITION = "syllabus_addition", "Syllabus Addition"
    SYLLABUS_EDIT = "syllabus_edit", "Syllabus Edit"
    SYLLABUS_DELETION = "syllabus_deletion", "Syllabus Deletion"
    MODULE_SUBJECT_CHANGE = "module_subject_change", "Module / Subject Change"
    HOURS_CHANGE = "hours_change", "Hours / Slot Change"
    CLARIFICATION = "clarification", "Clarification"
    OTHER = "other", "Other"


class ChangeRequestStatus(models.TextChoices):
    OPEN = "open", "Open"
    PENDING_APPROVAL = "pending_approval", "Awaiting CSI Head"
    REJECTION_PENDING = "rejection_pending", "Rejection Awaiting CSI Head"
    SENT_FOR_REVIEW = "sent_for_review", "Sent For Review"
    RESOLVED = "resolved", "Resolved"
    REJECTED = "rejected", "Rejected"


TERMINAL_REQUEST_STATUSES = frozenset({ChangeRequestStatus.RESOLVED, ChangeRequestStatus.REJECTED})
# CSI-internal steps; universities keep seeing the request as Open until the Head decides.
AWAITING_HEAD_REQUEST_STATUSES = frozenset({
    ChangeRequestStatus.PENDING_APPROVAL, ChangeRequestStatus.REJECTION_PENDING,
})
SLA_PAUSED_REQUEST_STATUSES = frozenset({ChangeRequestStatus.SENT_FOR_REVIEW})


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


class AuditEntityType(models.TextChoices):
    ROLLOUT = "rollout", "Rollout"
    CHANGE_REQUEST = "change_request", "Change Request"
    COURSE_VERSION = "course_version", "Course Version"
    COMMUNICATION = "communication", "Communication"
