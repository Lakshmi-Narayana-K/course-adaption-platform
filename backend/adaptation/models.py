import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q

from adaptation.constants.enums import (
    ApprovalDecision,
    ApprovalType,
    AuditEntityType,
    ChangeRequestStatus,
    CommunicationChannel,
    CommunicationEntryType,
    ContactDesignation,
    NotificationStatus,
    Priority,
    PublishStatus,
    RequestSource,
    RequestType,
    Role,
    RolloutStatus,
    TeamCode,
    ValidationOutcome,
    Visibility,
)
from adaptation.exceptions import ImmutableRecordError


class TimeStampedModel(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


# --------------------------------------------------------------------------- #
# Organisation hierarchy
# --------------------------------------------------------------------------- #


class Program(TimeStampedModel):
    code = models.CharField(max_length=40, unique=True)
    name = models.CharField(max_length=255)
    is_active = models.BooleanField(default=True)

    def __str__(self) -> str:
        return self.code


class Team(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.CharField(max_length=40, unique=True, choices=TeamCode.choices)
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    def __str__(self) -> str:
        return self.name


class University(TimeStampedModel):
    program = models.ForeignKey(Program, on_delete=models.PROTECT, related_name="universities")
    name = models.CharField(max_length=255)
    code = models.CharField(max_length=40, unique=True)
    location = models.CharField(max_length=255, blank=True)
    portal_login_enabled = models.BooleanField(default=True)
    requires_bos_approval = models.BooleanField(default=False)
    default_coordinator = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="coordinated_universities",
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        verbose_name_plural = "universities"
        ordering = ["name"]

    def __str__(self) -> str:
        return f"{self.code} - {self.name}"


class Campus(TimeStampedModel):
    university = models.ForeignKey(University, on_delete=models.CASCADE, related_name="campuses")
    name = models.CharField(max_length=255)
    code = models.CharField(max_length=40)
    location = models.CharField(max_length=255, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        verbose_name_plural = "campuses"
        constraints = [
            models.UniqueConstraint(fields=["university", "code"], name="uniq_campus_code_per_univ")
        ]

    def __str__(self) -> str:
        return f"{self.university.code} / {self.name}"


class UniversityContact(TimeStampedModel):
    university = models.ForeignKey(University, on_delete=models.CASCADE, related_name="contacts")
    campus = models.ForeignKey(
        Campus, on_delete=models.SET_NULL, null=True, blank=True, related_name="contacts"
    )
    name = models.CharField(max_length=255)
    designation = models.CharField(max_length=30, choices=ContactDesignation.choices)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=40, blank=True)
    has_portal_login = models.BooleanField(default=False)
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="university_contact",
    )

    class Meta:
        ordering = ["university__name", "name"]

    def __str__(self) -> str:
        return f"{self.name} ({self.get_designation_display()})"


class Term(TimeStampedModel):
    program = models.ForeignKey(Program, on_delete=models.PROTECT, related_name="terms")
    code = models.CharField(max_length=40)
    name = models.CharField(max_length=255)
    start_date = models.DateField()
    end_date = models.DateField()
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["-start_date"]
        constraints = [
            models.UniqueConstraint(fields=["program", "code"], name="uniq_term_code_per_program")
        ]

    def __str__(self) -> str:
        return self.code


class WorkingDayHoliday(models.Model):
    date = models.DateField(unique=True)
    name = models.CharField(max_length=255)
    program = models.ForeignKey(Program, on_delete=models.CASCADE, null=True, blank=True)

    class Meta:
        ordering = ["date"]

    def __str__(self) -> str:
        return f"{self.date} - {self.name}"


class UserProfile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile"
    )
    role = models.CharField(max_length=30, choices=Role.choices)
    team = models.ForeignKey(Team, on_delete=models.SET_NULL, null=True, blank=True)
    program = models.ForeignKey(Program, on_delete=models.SET_NULL, null=True, blank=True)
    university = models.ForeignKey(
        University, on_delete=models.SET_NULL, null=True, blank=True, related_name="users"
    )
    campus = models.ForeignKey(Campus, on_delete=models.SET_NULL, null=True, blank=True)

    def __str__(self) -> str:
        return f"{self.user.username} ({self.role})"


# --------------------------------------------------------------------------- #
# Courses & versions
# --------------------------------------------------------------------------- #


class Course(TimeStampedModel):
    program = models.ForeignKey(Program, on_delete=models.PROTECT, related_name="courses")
    code = models.CharField(max_length=40)
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    base_content_hours = models.DecimalField(max_digits=7, decimal_places=2, default=0)
    modules_json = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ["code"]
        constraints = [
            models.UniqueConstraint(fields=["program", "code"], name="uniq_course_code_per_program")
        ]

    def __str__(self) -> str:
        return f"{self.code} - {self.title}"


class CourseVersion(TimeStampedModel):
    """A snapshot of a course. Base versions have no university/term.

    Once published a version is immutable: any change must be a new version.
    """

    course = models.ForeignKey(Course, on_delete=models.PROTECT, related_name="versions")
    university = models.ForeignKey(
        University, on_delete=models.PROTECT, null=True, blank=True, related_name="course_versions"
    )
    term = models.ForeignKey(
        Term, on_delete=models.PROTECT, null=True, blank=True, related_name="course_versions"
    )
    version_label = models.CharField(max_length=40)
    publish_status = models.CharField(
        max_length=20, choices=PublishStatus.choices, default=PublishStatus.DRAFT
    )
    parent_version = models.ForeignKey(
        "self", on_delete=models.PROTECT, null=True, blank=True, related_name="child_versions"
    )
    is_deviation_from_base = models.BooleanField(default=False)
    deviation_summary = models.TextField(blank=True)
    artifact_url = models.URLField(max_length=1000, blank=True)
    artifact_file = models.FileField(upload_to="artifacts/versions/%Y/%m/", blank=True)
    artifact_original_name = models.CharField(max_length=255, blank=True)
    content_hours = models.DecimalField(max_digits=7, decimal_places=2, default=0)
    self_learning_hours = models.DecimalField(max_digits=7, decimal_places=2, default=0)
    changelog = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_versions"
    )

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["course", "version_label"],
                condition=Q(university__isnull=True),
                name="uniq_base_version_label",
            ),
            models.UniqueConstraint(
                fields=["course", "university", "term", "version_label"],
                condition=Q(university__isnull=False),
                name="uniq_adapted_version_label",
            ),
        ]

    def __str__(self) -> str:
        scope = self.university.code if self.university_id else "BASE"
        return f"{self.course.code} {self.version_label} [{scope}]"

    def save(self, *args, **kwargs) -> None:
        if not self._state.adding:
            original_status = (
                CourseVersion.objects.filter(pk=self.pk)
                .values_list("publish_status", flat=True)
                .first()
            )
            if original_status == PublishStatus.PUBLISHED:
                raise ImmutableRecordError(
                    "Published course versions are immutable. Create a new version instead."
                )
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        if self.publish_status == PublishStatus.PUBLISHED:
            raise ImmutableRecordError("Published course versions cannot be deleted.")
        return super().delete(*args, **kwargs)

    @property
    def is_base(self) -> bool:
        return self.university_id is None


# --------------------------------------------------------------------------- #
# Rollouts, approvals, slots
# --------------------------------------------------------------------------- #


class CourseRollout(TimeStampedModel):
    university = models.ForeignKey(University, on_delete=models.PROTECT, related_name="rollouts")
    course = models.ForeignKey(Course, on_delete=models.PROTECT, related_name="rollouts")
    term = models.ForeignKey(Term, on_delete=models.PROTECT, related_name="rollouts")
    coordinator = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="coordinated_rollouts",
    )
    base_version = models.ForeignKey(
        CourseVersion, on_delete=models.PROTECT, related_name="pinned_rollouts"
    )
    active_version = models.ForeignKey(
        CourseVersion, on_delete=models.PROTECT, related_name="active_rollouts"
    )
    status = models.CharField(
        max_length=30, choices=RolloutStatus.choices, default=RolloutStatus.BASE_SHARED
    )
    status_changed_at = models.DateTimeField()
    skip_instructor_validation = models.BooleanField(default=False)
    skip_validation_reason = models.TextField(blank=True)
    conflict_resolution_notes = models.TextField(blank=True)
    checklist_syllabus_aligned = models.BooleanField(default=False)
    checklist_changes_implemented = models.BooleanField(default=False)
    checklist_approvals_received = models.BooleanField(default=False)
    checklist_course_links_available = models.BooleanField(default=False)
    course_links_json = models.JSONField(default=list, blank=True)
    shared_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="shared_rollouts"
    )
    shared_at = models.DateTimeField()
    closed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-updated_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["university", "course", "term"], name="uniq_rollout_univ_course_term"
            )
        ]

    def __str__(self) -> str:
        return f"{self.university.code} / {self.course.code} / {self.term.code}"


class Approval(TimeStampedModel):
    rollout = models.ForeignKey(CourseRollout, on_delete=models.CASCADE, related_name="approvals")
    course_version = models.ForeignKey(
        CourseVersion, on_delete=models.PROTECT, related_name="approvals"
    )
    approval_type = models.CharField(max_length=30, choices=ApprovalType.choices)
    approver_contact = models.ForeignKey(
        UniversityContact, on_delete=models.SET_NULL, null=True, blank=True
    )
    approver_name = models.CharField(max_length=255, blank=True)
    decision = models.CharField(
        max_length=30, choices=ApprovalDecision.choices, default=ApprovalDecision.PENDING
    )
    decided_at = models.DateTimeField()
    evidence_url = models.URLField(max_length=1000, blank=True)
    evidence_file = models.FileField(upload_to="artifacts/approvals/%Y/%m/", blank=True)
    notes = models.TextField(blank=True)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="recorded_approvals"
    )
    on_behalf_of = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-decided_at"]

    def __str__(self) -> str:
        return f"{self.get_approval_type_display()} - {self.decision}"


class SlotInfo(TimeStampedModel):
    university = models.ForeignKey(University, on_delete=models.CASCADE, related_name="slot_infos")
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="slot_infos")
    term = models.ForeignKey(Term, on_delete=models.CASCADE, related_name="slot_infos")
    allotted_hours = models.DecimalField(max_digits=7, decimal_places=2)
    content_hours = models.DecimalField(max_digits=7, decimal_places=2, default=0)
    self_learning_hours = models.DecimalField(max_digits=7, decimal_places=2, default=0)
    notes = models.TextField(blank=True)

    class Meta:
        verbose_name_plural = "slot infos"
        constraints = [
            models.UniqueConstraint(
                fields=["university", "course", "term"], name="uniq_slot_univ_course_term"
            )
        ]

    def __str__(self) -> str:
        return f"{self.university.code} / {self.course.code} / {self.term.code}"


# --------------------------------------------------------------------------- #
# Change requests & communication
# --------------------------------------------------------------------------- #


class ChangeRequest(TimeStampedModel):
    reference_code = models.CharField(max_length=20, unique=True)
    rollout = models.ForeignKey(
        CourseRollout, on_delete=models.PROTECT, related_name="change_requests"
    )
    university = models.ForeignKey(
        University, on_delete=models.PROTECT, related_name="change_requests"
    )
    course = models.ForeignKey(Course, on_delete=models.PROTECT, related_name="change_requests")
    term = models.ForeignKey(Term, on_delete=models.PROTECT, related_name="change_requests")
    resolved_in_version = models.ForeignKey(
        CourseVersion,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="resolved_change_requests",
    )
    request_type = models.CharField(max_length=40, choices=RequestType.choices)
    target_module_or_topic = models.CharField(max_length=255, blank=True)
    description = models.TextField()
    current_hours = models.DecimalField(max_digits=7, decimal_places=2, null=True, blank=True)
    proposed_hours = models.DecimalField(max_digits=7, decimal_places=2, null=True, blank=True)
    proposed_classroom_hours = models.DecimalField(
        max_digits=7, decimal_places=2, null=True, blank=True
    )
    proposed_self_learning_hours = models.DecimalField(
        max_digits=7, decimal_places=2, null=True, blank=True
    )
    source = models.CharField(max_length=20, choices=RequestSource.choices)
    status = models.CharField(
        max_length=30, choices=ChangeRequestStatus.choices, default=ChangeRequestStatus.LOGGED
    )
    status_changed_at = models.DateTimeField()
    resolution_reason = models.TextField(blank=True)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="owned_change_requests",
    )
    assigned_content = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="content_change_requests",
    )
    involved_teams = models.ManyToManyField(Team, blank=True, related_name="change_requests")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_change_requests"
    )
    on_behalf_of = models.CharField(max_length=255, blank=True)
    priority = models.CharField(max_length=10, choices=Priority.choices, default=Priority.MEDIUM)
    sla_working_days = models.PositiveSmallIntegerField(default=2)
    sla_due_at = models.DateTimeField()
    sla_paused_at = models.DateTimeField(null=True, blank=True)
    sla_paused_total_sec = models.PositiveIntegerField(default=0)
    due_date = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status"]),
            models.Index(fields=["university", "status"]),
        ]

    def __str__(self) -> str:
        return self.reference_code


class CommunicationEntry(TimeStampedModel):
    """Unified timeline of platform comments and logged offline interactions."""

    change_request = models.ForeignKey(
        ChangeRequest,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="communications",
    )
    rollout = models.ForeignKey(
        CourseRollout, on_delete=models.CASCADE, related_name="communications"
    )
    entry_type = models.CharField(
        max_length=20,
        choices=CommunicationEntryType.choices,
        default=CommunicationEntryType.COMMENT,
    )
    channel = models.CharField(
        max_length=20, choices=CommunicationChannel.choices, default=CommunicationChannel.PLATFORM
    )
    visibility = models.CharField(
        max_length=10, choices=Visibility.choices, default=Visibility.INTERNAL
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="communications"
    )
    on_behalf_of = models.CharField(max_length=255, blank=True)
    participants_text = models.TextField(blank=True)
    contacts = models.ManyToManyField(UniversityContact, blank=True, related_name="communications")
    occurred_at = models.DateTimeField()
    body = models.TextField()
    external_id = models.CharField(max_length=255, null=True, blank=True)
    attachment_file = models.FileField(upload_to="artifacts/communications/%Y/%m/", blank=True)
    attachment_url = models.URLField(max_length=1000, blank=True)
    attachment_name = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["occurred_at", "created_at"]
        verbose_name_plural = "communication entries"

    def __str__(self) -> str:
        return f"{self.get_entry_type_display()} / {self.channel} by {self.author}"


class ValidationFeedback(TimeStampedModel):
    rollout = models.ForeignKey(
        CourseRollout, on_delete=models.CASCADE, related_name="validation_feedbacks"
    )
    campus = models.ForeignKey(Campus, on_delete=models.SET_NULL, null=True, blank=True)
    course_version = models.ForeignKey(
        CourseVersion, on_delete=models.PROTECT, related_name="validation_feedbacks"
    )
    validator = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="validation_feedbacks"
    )
    outcome = models.CharField(max_length=30, choices=ValidationOutcome.choices)
    is_non_syllabus_fix = models.BooleanField(default=False)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.rollout} - {self.outcome}"


# --------------------------------------------------------------------------- #
# Audit & notifications
# --------------------------------------------------------------------------- #


class AppendOnlyQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise ImmutableRecordError("Audit logs are append-only and cannot be updated.")

    def delete(self):
        raise ImmutableRecordError("Audit logs are append-only and cannot be deleted.")


class AuditLog(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    entity_type = models.CharField(max_length=30, choices=AuditEntityType.choices)
    rollout = models.ForeignKey(
        CourseRollout,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="audit_logs",
    )
    change_request = models.ForeignKey(
        ChangeRequest,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="audit_logs",
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="audit_logs"
    )
    on_behalf_of = models.CharField(max_length=255, blank=True)
    event_type = models.CharField(max_length=60)
    from_status = models.CharField(max_length=30, blank=True)
    to_status = models.CharField(max_length=30, blank=True)
    before_data = models.JSONField(default=dict, blank=True)
    after_data = models.JSONField(default=dict, blank=True)
    duration_in_previous_status_sec = models.PositiveIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = AppendOnlyQuerySet.as_manager()

    class Meta:
        ordering = ["created_at"]
        indexes = [models.Index(fields=["entity_type", "created_at"])]

    def __str__(self) -> str:
        return f"{self.event_type} by {self.actor} at {self.created_at}"

    def save(self, *args, **kwargs) -> None:
        if not self._state.adding:
            raise ImmutableRecordError("Audit logs are append-only and cannot be updated.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ImmutableRecordError("Audit logs are append-only and cannot be deleted.")


class NotificationLog(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    channel = models.CharField(max_length=20, default="email")
    recipient_email = models.EmailField()
    subject = models.CharField(max_length=255)
    body = models.TextField()
    event_type = models.CharField(max_length=60)
    rollout = models.ForeignKey(
        CourseRollout, on_delete=models.SET_NULL, null=True, blank=True
    )
    change_request = models.ForeignKey(
        ChangeRequest, on_delete=models.SET_NULL, null=True, blank=True
    )
    status = models.CharField(max_length=10, choices=NotificationStatus.choices)
    error_message = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.event_type} -> {self.recipient_email} ({self.status})"
