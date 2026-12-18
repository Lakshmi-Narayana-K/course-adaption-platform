from django.db import models


class Role(models.TextChoices):
    """Every sector has an Admin and Members; the platform admin monitors everything."""

    CSI_ADMIN = "csi_admin", "CSI Head (Admin)"
    CSI_MEMBER = "csi_member", "CSI Coordinator (Member)"
    UNIVERSITY_ADMIN = "university_admin", "University Professional (Admin)"
    UNIVERSITY_MEMBER = "university_member", "University Professional"
    PLATFORM_ADMIN = "platform_admin", "Platform Admin"
    CONTENT_TEAM = "content_team", "Content Team"
    PROGRAM_OPS = "program_ops", "Program Ops"
    INSTRUCTOR_OPS = "instructor_ops", "Instructor Ops (Capability Manager)"


CSI_ROLES = frozenset({Role.CSI_ADMIN, Role.CSI_MEMBER})
UNIVERSITY_ROLES = frozenset({Role.UNIVERSITY_ADMIN, Role.UNIVERSITY_MEMBER})
INTERNAL_ROLES = CSI_ROLES | {
    Role.PLATFORM_ADMIN, Role.CONTENT_TEAM, Role.PROGRAM_OPS, Role.INSTRUCTOR_OPS,
}


class InitiatedBySide(models.TextChoices):
    """Who initiated the curriculum adaptation cycle for a university."""

    CSI = "csi", "CSI Team"
    UNIVERSITY = "university", "University"
    PROGRAM_OPS = "program_ops", "Program Ops"


class ContactDesignation(models.TextChoices):
    DEAN = "dean", "Dean"
    DIRECTOR = "director", "Director"
    ACADEMIC_TEAM = "academic_team", "Academic Team"
    PM = "pm", "Program Manager"
    CO = "co", "Coordinator (CO)"
    OTHER = "other", "Other"


class RolloutStatus(models.TextChoices):
    ADAPTATION_REQUESTED = "adaptation_requested", "Adaptation requested"
    ADAPTATION_DECLINED = "adaptation_declined", "Adaptation declined"
    PREPARING_FOR_UNIVERSITY = "preparing_for_university", "Preparing for university"
    AWAITING_CSI_HEAD = "awaiting_csi_head", "Awaiting CSI Head approval"
    CHANGES_REQUESTED_BY_CSI_HEAD = "csi_head_changes_requested", "Changes requested by CSI Head"
    AWAITING_UNIVERSITY_REVIEW = "awaiting_university_review", "Awaiting university review"
    EDITS_REQUESTED_BY_UNIVERSITY = "university_edits_requested", "Edits requested by university"
    APPROVED_BY_UNIVERSITY = "approved_by_university", "Approved by university"
    WITH_CONTENT_TEAM = "with_content_team", "With content team"
    CSI_SEQUENCE_REVIEW = "csi_sequence_review", "CSI sequence & slot review"
    WITH_PROGRAM_OPS = "with_program_ops", "With Program Ops (TeachOS)"
    LIVE = "live", "Live"
    COMPLETED = "completed", "Completed"


# CSI-internal review: universities never see these steps or what is being reviewed.
CSI_HEAD_REVIEW_STATUSES = frozenset({
    RolloutStatus.AWAITING_CSI_HEAD, RolloutStatus.CHANGES_REQUESTED_BY_CSI_HEAD,
})
# After the university's approval: internal content creation on learning.ccbp, CSI's Prod
# Sequence & slot check, and Program Ops loading into TeachOS. The university's role ends
# at document approval.
CONTENT_PHASE_STATUSES = frozenset({
    RolloutStatus.WITH_CONTENT_TEAM,
    RolloutStatus.CSI_SEQUENCE_REVIEW,
    RolloutStatus.WITH_PROGRAM_OPS,
})
# CSI may upload a new version while preparing or revising the course document.
CSI_EDITABLE_STATUSES = CSI_HEAD_REVIEW_STATUSES | {
    RolloutStatus.PREPARING_FOR_UNIVERSITY,
    RolloutStatus.EDITS_REQUESTED_BY_UNIVERSITY,
}


class WaitingOn(models.TextChoices):
    CSI_HEAD = "csi_head", "CSI Head"
    CSI_TEAM = "csi_team", "CSI Coordinator"
    UNIVERSITY = "university", "University"
    CONTENT_TEAM = "content_team", "Content team"
    PROGRAM_OPS = "program_ops", "Program Ops"
    NOBODY = "nobody", "Nobody"


WAITING_ON_BY_STATUS = {
    RolloutStatus.ADAPTATION_REQUESTED: WaitingOn.CSI_TEAM,
    RolloutStatus.ADAPTATION_DECLINED: WaitingOn.NOBODY,
    RolloutStatus.PREPARING_FOR_UNIVERSITY: WaitingOn.CSI_TEAM,
    RolloutStatus.AWAITING_CSI_HEAD: WaitingOn.CSI_HEAD,
    RolloutStatus.CHANGES_REQUESTED_BY_CSI_HEAD: WaitingOn.CSI_TEAM,
    RolloutStatus.AWAITING_UNIVERSITY_REVIEW: WaitingOn.UNIVERSITY,
    RolloutStatus.EDITS_REQUESTED_BY_UNIVERSITY: WaitingOn.CSI_TEAM,
    RolloutStatus.APPROVED_BY_UNIVERSITY: WaitingOn.CSI_TEAM,
    RolloutStatus.WITH_CONTENT_TEAM: WaitingOn.CONTENT_TEAM,
    RolloutStatus.CSI_SEQUENCE_REVIEW: WaitingOn.CSI_TEAM,
    RolloutStatus.WITH_PROGRAM_OPS: WaitingOn.PROGRAM_OPS,
    RolloutStatus.LIVE: WaitingOn.NOBODY,
    RolloutStatus.COMPLETED: WaitingOn.NOBODY,
}

# The university's role ends at document approval: CSI Head review stays masked as edits
# requested, and all post-approval internal steps stay masked as approved until Live.
STATUS_AS_SEEN_BY_UNIVERSITY = {
    RolloutStatus.AWAITING_CSI_HEAD: RolloutStatus.EDITS_REQUESTED_BY_UNIVERSITY,
    RolloutStatus.CHANGES_REQUESTED_BY_CSI_HEAD: RolloutStatus.EDITS_REQUESTED_BY_UNIVERSITY,
    **{status: RolloutStatus.APPROVED_BY_UNIVERSITY for status in CONTENT_PHASE_STATUSES},
}


class ContentStage(models.TextChoices):
    """What the content team is working on while a rollout is with them."""

    COURSE_CREATION = "course_creation", "Course creation"
    PORTAL_LOADING = "portal_loading", "Loading on learning.ccbp"
    PROD_SEQUENCE_PREP = "prod_sequence_prep", "Preparing Prod Sequence"
    FIXING_ISSUES = "fixing_issues", "Adjusting slots / content"


class ReviewStatus(models.TextChoices):
    """CSI Head review of a base version or a course edit made by a coordinator."""

    AWAITING_CSI_HEAD = "awaiting_csi_head", "Awaiting CSI Head approval"
    APPROVED = "approved", "Approved"
    CHANGES_REQUESTED = "changes_requested", "Changes requested by CSI Head"
    SUPERSEDED = "superseded", "Superseded by a newer upload"


class SlaStatus(models.TextChoices):
    ON_TRACK = "on_track", "On Track"
    AT_RISK = "at_risk", "At Risk"
    BREACHED = "breached", "Breached"
    MET = "met", "Met"


class SlotFeasibilityStatus(models.TextChoices):
    """Automated comparison of required course slots against semester calendar capacity."""

    FITS = "fits", "Fits within base slots"
    FITS_WITH_BUFFER = "fits_with_buffer", "Fits with buffer slots"
    OVERFLOW = "overflow", "Exceeds available slots"
    ESTIMATE_MISSING = "estimate_missing", "Slot estimate missing"
    UNCONFIGURED = "unconfigured", "Calendar or LTP not set"


class CommunicationEntryType(models.TextChoices):
    COMMENT = "comment", "Comment"
    INTERACTION_LOG = "interaction_log", "Interaction Log"


class CommunicationChannel(models.TextChoices):
    PLATFORM = "platform", "Platform"
    CALL = "call", "Call"
    EMAIL = "email", "Email"
    MEETING = "meeting", "Meeting"


class Visibility(models.TextChoices):
    INTERNAL = "internal", "CSI only"
    EXTERNAL = "external", "Shared with the university"


class AuditEntityType(models.TextChoices):
    ROLLOUT = "rollout", "Rollout"
    COURSE = "course", "Course"
    COURSE_VERSION = "course_version", "Course Version"
    COMMUNICATION = "communication", "Communication"
    TERM_CALENDAR = "term_calendar", "Term Calendar"
    BATCH = "batch", "Batch"


class UniversityRequirementCategory(models.TextChoices):
    CREDIT_HOURS = "credit_hours", "Credit / hours norms"
    ASSESSMENT = "assessment", "Assessment pattern"
    COMPLIANCE = "compliance", "Compliance / mandatory courses"
    OTHER = "other", "Other standing requirement"


class DeviationCategory(models.TextChoices):
    CONTENT = "content", "Content"
    SEQUENCE = "sequence", "Sequence"
    HOURS = "hours", "Hours / slots"
    ASSESSMENT = "assessment", "Assessment"


class DeliveryFeedbackChannel(models.TextChoices):
    IN_APP = "in_app", "In the portal"
    ZOHO = "zoho", "Zoho ticket"
    DIRECT = "direct", "Call / email / meeting"


class DeliveryFeedbackStatus(models.TextChoices):
    OPEN = "open", "Open"
    CSI_REVIEWING = "csi_reviewing", "CSI reviewing"
    RESOLVED = "resolved", "Resolved"
