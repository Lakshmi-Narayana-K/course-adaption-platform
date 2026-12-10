import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q

from adaptation.constants.enums import (
    AuditEntityType,
    ChangeRequestStatus,
    CommunicationChannel,
    CommunicationEntryType,
    ContactDesignation,
    Priority,
    RequestType,
    Role,
    RolloutStatus,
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
# Organisation
# --------------------------------------------------------------------------- #


class Program(TimeStampedModel):
    code = models.CharField(max_length=40, unique=True)
    name = models.CharField(max_length=255)
    is_active = models.BooleanField(default=True)

    def __str__(self) -> str:
        return self.code


class University(TimeStampedModel):
    program = models.ForeignKey(Program, on_delete=models.PROTECT, related_name="universities")
    name = models.CharField(max_length=255)
    code = models.CharField(max_length=40, unique=True)
    location = models.CharField(max_length=255, blank=True)
    portal_login_enabled = models.BooleanField(default=True)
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


class UniversityContact(TimeStampedModel):
    university = models.ForeignKey(University, on_delete=models.CASCADE, related_name="contacts")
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
    program = models.ForeignKey(Program, on_delete=models.SET_NULL, null=True, blank=True)
    university = models.ForeignKey(
        University, on_delete=models.SET_NULL, null=True, blank=True, related_name="users"
    )

    def __str__(self) -> str:
        return f"{self.user.username} ({self.role})"


# --------------------------------------------------------------------------- #
# Courses, versions and rollouts
# --------------------------------------------------------------------------- #


class Course(TimeStampedModel):
    program = models.ForeignKey(Program, on_delete=models.PROTECT, related_name="courses")
    code = models.CharField(max_length=40)
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)

    class Meta:
        ordering = ["code"]
        constraints = [
            models.UniqueConstraint(fields=["program", "code"], name="uniq_course_code_per_program")
        ]

    def __str__(self) -> str:
        return f"{self.code} - {self.title}"


class CourseVersion(TimeStampedModel):
    """An immutable course document. Base versions have no rollout.

    Numbering is per scope: the base track (v1, v2, …) and each rollout's own track.
    """

    course = models.ForeignKey(Course, on_delete=models.PROTECT, related_name="versions")
    rollout = models.ForeignKey(
        "CourseRollout", on_delete=models.PROTECT, null=True, blank=True, related_name="versions"
    )
    version_number = models.PositiveIntegerField()
    artifact_url = models.URLField(max_length=1000, blank=True)
    artifact_file = models.FileField(upload_to="artifacts/versions/%Y/%m/", blank=True)
    artifact_original_name = models.CharField(max_length=255, blank=True)
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_versions"
    )

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["course", "version_number"],
                condition=Q(rollout__isnull=True),
                name="uniq_base_version_number",
            ),
            models.UniqueConstraint(
                fields=["rollout", "version_number"],
                condition=Q(rollout__isnull=False),
                name="uniq_rollout_version_number",
            ),
        ]

    def __str__(self) -> str:
        scope = self.rollout.university.code if self.rollout_id else "BASE"
        return f"{self.course.code} {self.label} [{scope}]"

    def save(self, *args, **kwargs) -> None:
        if not self._state.adding:
            raise ImmutableRecordError("Course versions are immutable. Upload a new version.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ImmutableRecordError("Course versions cannot be deleted.")

    @property
    def label(self) -> str:
        return f"v{self.version_number}"

    @property
    def is_base(self) -> bool:
        return self.rollout_id is None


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
        CourseVersion, on_delete=models.PROTECT, related_name="shared_rollouts"
    )
    current_version = models.ForeignKey(
        CourseVersion, on_delete=models.PROTECT, related_name="current_rollouts"
    )
    status = models.CharField(
        max_length=30, choices=RolloutStatus.choices, default=RolloutStatus.SHARED
    )
    status_changed_at = models.DateTimeField()
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="approved_rollouts",
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    approval_note = models.TextField(blank=True)
    approval_on_behalf_of = models.CharField(max_length=255, blank=True)
    live_at = models.DateTimeField(null=True, blank=True)
    shared_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="shared_rollouts"
    )
    shared_at = models.DateTimeField()

    class Meta:
        ordering = ["-updated_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["university", "course", "term"], name="uniq_rollout_univ_course_term"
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
    priority = models.CharField(max_length=10, choices=Priority.choices, default=Priority.MEDIUM)
    status = models.CharField(
        max_length=30, choices=ChangeRequestStatus.choices, default=ChangeRequestStatus.OPEN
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
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_change_requests"
    )
    on_behalf_of = models.CharField(max_length=255, blank=True)
    sla_working_days = models.PositiveSmallIntegerField(default=2)
    sla_due_at = models.DateTimeField()
    sla_paused_at = models.DateTimeField(null=True, blank=True)
    sla_paused_total_sec = models.PositiveIntegerField(default=0)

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
    attachment_file = models.FileField(upload_to="artifacts/communications/%Y/%m/", blank=True)
    attachment_url = models.URLField(max_length=1000, blank=True)
    attachment_name = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["occurred_at", "created_at"]
        verbose_name_plural = "communication entries"

    def __str__(self) -> str:
        return f"{self.get_entry_type_display()} / {self.channel} by {self.author}"


# --------------------------------------------------------------------------- #
# Audit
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


# --------------------------------------------------------------------------- #
# Notifications
# --------------------------------------------------------------------------- #


class Notification(models.Model):
    """In-app inbox entry, created from audit events for the people who need to act or know."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications"
    )
    audit_log = models.ForeignKey(
        AuditLog, on_delete=models.PROTECT, related_name="notifications"
    )
    title = models.CharField(max_length=255)
    rollout = models.ForeignKey(
        CourseRollout, on_delete=models.CASCADE, null=True, blank=True,
        related_name="notifications",
    )
    change_request = models.ForeignKey(
        ChangeRequest, on_delete=models.CASCADE, null=True, blank=True,
        related_name="notifications",
    )
    read_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["recipient", "read_at"])]
        constraints = [
            models.UniqueConstraint(fields=["recipient", "audit_log"],
                                    name="uniq_notification_per_event")
        ]

    def __str__(self) -> str:
        return f"{self.recipient} · {self.title}"
