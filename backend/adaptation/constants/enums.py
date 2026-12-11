from django.db import models


class Role(models.TextChoices):
    """Every sector has an Admin and Members; the platform admin monitors everything."""

    CSI_ADMIN = "csi_admin", "CSI Head (Admin)"
    CSI_MEMBER = "csi_member", "CSI Coordinator (Member)"
    UNIVERSITY_ADMIN = "university_admin", "Academic Head (University Admin)"
    UNIVERSITY_MEMBER = "university_member", "University Member"
    PLATFORM_ADMIN = "platform_admin", "Platform Admin"
    CONTENT_TEAM = "content_team", "Content Team"


CSI_ROLES = frozenset({Role.CSI_ADMIN, Role.CSI_MEMBER})
UNIVERSITY_ROLES = frozenset({Role.UNIVERSITY_ADMIN, Role.UNIVERSITY_MEMBER})
INTERNAL_ROLES = CSI_ROLES | {Role.PLATFORM_ADMIN, Role.CONTENT_TEAM}


class ContactDesignation(models.TextChoices):
    DEAN = "dean", "Dean"
    DIRECTOR = "director", "Director"
    ACADEMIC_TEAM = "academic_team", "Academic Team"
    PM = "pm", "Program Manager"
    CO = "co", "Coordinator (CO)"
    OTHER = "other", "Other"


class RolloutStatus(models.TextChoices):
    AWAITING_CSI_HEAD = "awaiting_csi_head", "Awaiting CSI Head approval"
    CHANGES_REQUESTED_BY_CSI_HEAD = "csi_head_changes_requested", "Changes requested by CSI Head"
    AWAITING_UNIVERSITY_REVIEW = "awaiting_university_review", "Awaiting university review"
    EDITS_REQUESTED_BY_UNIVERSITY = "university_edits_requested", "Edits requested by university"
    APPROVED_BY_UNIVERSITY = "approved_by_university", "Approved by university"
    WITH_CONTENT_TEAM = "with_content_team", "With content team"
    READY_FOR_CSI_TESTING = "ready_for_csi_testing", "Beta testing"
    UNIVERSITY_BETA_REVIEW = "university_beta_review", "University reviewing beta"
    BETA_CHANGES_REQUESTED = "beta_changes_requested", "Beta changes requested"
    BETA_APPROVED_BY_UNIVERSITY = "beta_approved_by_university", "Beta approved by university"
    PRODUCTION_CHECK = "production_check", "Production check"
    LIVE = "live", "Live"


# CSI-internal review: universities never see these steps or what is being reviewed.
CSI_HEAD_REVIEW_STATUSES = frozenset({
    RolloutStatus.AWAITING_CSI_HEAD, RolloutStatus.CHANGES_REQUESTED_BY_CSI_HEAD,
})
# After the university's approval: content preparation, beta testing (with the university's
# beta review) and CSI's check on production.
CONTENT_PHASE_STATUSES = frozenset({
    RolloutStatus.WITH_CONTENT_TEAM, RolloutStatus.READY_FOR_CSI_TESTING,
    RolloutStatus.UNIVERSITY_BETA_REVIEW, RolloutStatus.BETA_CHANGES_REQUESTED,
    RolloutStatus.BETA_APPROVED_BY_UNIVERSITY, RolloutStatus.PRODUCTION_CHECK,
})
# CSI may upload a new version only while the document is with CSI.
CSI_EDITABLE_STATUSES = CSI_HEAD_REVIEW_STATUSES | {RolloutStatus.EDITS_REQUESTED_BY_UNIVERSITY}


class WaitingOn(models.TextChoices):
    CSI_HEAD = "csi_head", "CSI Head"
    CSI_TEAM = "csi_team", "CSI Coordinator"
    UNIVERSITY = "university", "University"
    CONTENT_TEAM = "content_team", "Content team"
    NOBODY = "nobody", "Nobody"


WAITING_ON_BY_STATUS = {
    RolloutStatus.AWAITING_CSI_HEAD: WaitingOn.CSI_HEAD,
    RolloutStatus.CHANGES_REQUESTED_BY_CSI_HEAD: WaitingOn.CSI_TEAM,
    RolloutStatus.AWAITING_UNIVERSITY_REVIEW: WaitingOn.UNIVERSITY,
    RolloutStatus.EDITS_REQUESTED_BY_UNIVERSITY: WaitingOn.CSI_TEAM,
    RolloutStatus.APPROVED_BY_UNIVERSITY: WaitingOn.CSI_TEAM,
    RolloutStatus.WITH_CONTENT_TEAM: WaitingOn.CONTENT_TEAM,
    RolloutStatus.READY_FOR_CSI_TESTING: WaitingOn.CSI_TEAM,
    RolloutStatus.UNIVERSITY_BETA_REVIEW: WaitingOn.UNIVERSITY,
    RolloutStatus.BETA_CHANGES_REQUESTED: WaitingOn.CSI_TEAM,
    RolloutStatus.BETA_APPROVED_BY_UNIVERSITY: WaitingOn.CONTENT_TEAM,
    RolloutStatus.PRODUCTION_CHECK: WaitingOn.CSI_TEAM,
    RolloutStatus.LIVE: WaitingOn.NOBODY,
}

# Only the CSI Head's review is hidden: the university sees its edit request as still open.
# Every content-phase step is visible to it.
STATUS_AS_SEEN_BY_UNIVERSITY = {
    RolloutStatus.AWAITING_CSI_HEAD: RolloutStatus.EDITS_REQUESTED_BY_UNIVERSITY,
    RolloutStatus.CHANGES_REQUESTED_BY_CSI_HEAD: RolloutStatus.EDITS_REQUESTED_BY_UNIVERSITY,
}


class ContentStage(models.TextChoices):
    """What the content team is working on while a rollout is with them."""

    COURSE_CREATION = "course_creation", "Course creation"
    CONTENT_LOADING = "content_loading", "Content loading"
    FIXING_ISSUES = "fixing_issues", "Fixing issues from testing"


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
