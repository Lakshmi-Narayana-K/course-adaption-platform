import calendar as _calendar
import uuid
from datetime import date

from django.conf import settings
from django.db import models
from django.db.models import Q

from adaptation.constants.enums import (
    AuditEntityType,
    CommunicationChannel,
    CommunicationEntryType,
    ContactDesignation,
    ContentStage,
    DeliveryFeedbackChannel,
    DeliveryFeedbackStatus,
    DeviationCategory,
    InitiatedBySide,
    ReviewStatus,
    Role,
    RolloutStatus,
    UniversityRequirementCategory,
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


class Batch(TimeStampedModel):
    """An intake cohort spanning partner universities (e.g. Batch 3, 2025 intake).

    Academic semester labels and date windows are derived from intake year and semester number.
    """

    program = models.ForeignKey(Program, on_delete=models.PROTECT, related_name="batches")
    name = models.CharField(max_length=120)
    intake_year = models.PositiveSmallIntegerField(null=True, blank=True)
    intake_label = models.CharField(max_length=60, blank=True)
    start_date = models.DateField()
    total_semesters = models.PositiveSmallIntegerField(default=8)
    current_semester_number = models.PositiveSmallIntegerField(default=1)
    universities = models.ManyToManyField(University, blank=True, related_name="batches")
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["-start_date", "name"]
        constraints = [
            models.UniqueConstraint(fields=["program", "name"], name="uniq_batch_name_per_program")
        ]

    def __str__(self) -> str:
        return self.display_name

    @property
    def intake_display(self) -> str:
        if self.intake_year:
            return f"{self.intake_year} intake"
        return self.intake_label or "Initial intake"

    @property
    def display_name(self) -> str:
        return f"{self.name} ({self.intake_display})"

    def semester_date_range(self, semester_number: int) -> tuple[date, date]:
        """Derive a 5-month teaching window from start_date and 1-based semester_number."""
        offset_months = (max(1, semester_number) - 1) * 6
        start_total = (self.start_date.year * 12 + (self.start_date.month - 1)) + offset_months
        s_year, s_month0 = divmod(start_total, 12)
        s_month = s_month0 + 1
        end_total = start_total + 4
        e_year, e_month0 = divmod(end_total, 12)
        e_month = e_month0 + 1
        last_day = _calendar.monthrange(e_year, e_month)[1]
        return date(s_year, s_month, 1), date(e_year, e_month, last_day)

    def semester_label(self, semester_number: int, *, include_dates: bool = False) -> str:
        base = f"{self.display_name} · Sem {semester_number}"
        if not include_dates:
            return base
        start, end = self.semester_date_range(semester_number)
        if start.year == end.year:
            window = f"{start.strftime('%b')}–{end.strftime('%b %Y')}"
        else:
            window = f"{start.strftime('%b %Y')}–{end.strftime('%b %Y')}"
        return f"{base} · {window}"


class UniversityTermCalendar(TimeStampedModel):
    """Per-university semester teaching calendar used for automated LTP slot feasibility."""

    university = models.ForeignKey(
        University, on_delete=models.CASCADE, related_name="term_calendars"
    )
    term = models.ForeignKey(
        Term, on_delete=models.CASCADE, null=True, blank=True, related_name="university_calendars"
    )
    batch = models.ForeignKey(
        Batch, on_delete=models.CASCADE, null=True, blank=True, related_name="university_calendars"
    )
    semester_number = models.PositiveSmallIntegerField(null=True, blank=True)
    start_date = models.DateField()
    end_date = models.DateField()
    teaching_days_per_week = models.PositiveSmallIntegerField(default=5)
    exam_prep_days = models.PositiveSmallIntegerField(default=0)
    excluded_days = models.PositiveSmallIntegerField(default=0)
    buffer_slots = models.PositiveSmallIntegerField(default=0)
    notes = models.TextField(blank=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="updated_term_calendars",
    )

    class Meta:
        ordering = ["-start_date", "university__code"]
        constraints = [
            models.UniqueConstraint(
                fields=["university", "term"],
                condition=Q(batch__isnull=True, term__isnull=False),
                name="uniq_calendar_per_university_term",
            ),
            models.UniqueConstraint(
                fields=["university", "batch", "semester_number"],
                condition=Q(batch__isnull=False),
                name="uniq_calendar_per_uni_batch_sem",
            ),
        ]

    def __str__(self) -> str:
        if self.batch_id and self.semester_number:
            return f"{self.university.code} · {self.batch.name} Sem {self.semester_number}"
        return f"{self.university.code} · {self.term.code if self.term_id else 'Unscoped'}"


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
    assigned_universities = models.ManyToManyField(
        University, blank=True, related_name="instructor_ops_assignees",
        help_text="Instructor Ops: universities this capability manager supports.",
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
    # Default weekly LTP (Lecture / Tutorial / Practice) & credits; overridable per rollout.
    credits = models.DecimalField(max_digits=4, decimal_places=1, null=True, blank=True)
    credits_override_note = models.CharField(max_length=255, blank=True)
    lecture_classes_per_week = models.PositiveSmallIntegerField(default=0)
    tutorial_classes_per_week = models.PositiveSmallIntegerField(default=0)
    practice_classes_per_week = models.PositiveSmallIntegerField(default=0)
    is_test_data = models.BooleanField(default=False)
    archived_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["code"]
        constraints = [
            models.UniqueConstraint(fields=["program", "code"], name="uniq_course_code_per_program")
        ]

    def __str__(self) -> str:
        return f"{self.code} - {self.title}"

    @property
    def weekly_ltp_classes(self) -> int:
        return (
            self.lecture_classes_per_week
            + self.tutorial_classes_per_week
            + self.practice_classes_per_week
        )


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
    review_status = models.CharField(
        max_length=30, choices=ReviewStatus.choices, default=ReviewStatus.APPROVED
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
        related_name="reviewed_versions",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_note = models.TextField(blank=True)

    REVIEW_FIELDS = frozenset({"review_status", "reviewed_by", "reviewed_at", "review_note",
                               "updated_at"})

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
        """The document is immutable; only the CSI Head's review of it can be recorded."""
        update_fields = kwargs.get("update_fields")
        if not self._state.adding and not (update_fields and
                                           set(update_fields) <= self.REVIEW_FIELDS):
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


class CourseEditProposal(TimeStampedModel):
    """A coordinator's change to a course's code, title or description, applied once the
    CSI Head approves it."""

    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="edit_proposals")
    proposed_data = models.JSONField()
    previous_data = models.JSONField()
    status = models.CharField(
        max_length=30, choices=ReviewStatus.choices, default=ReviewStatus.AWAITING_CSI_HEAD
    )
    proposed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="course_edit_proposals"
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
        related_name="reviewed_course_edits",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_note = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.course.code} edit ({self.status})"


class ContentTeam(TimeStampedModel):
    """A content team CSI hands approved rollouts to; only its members see and work on them."""

    program = models.ForeignKey(Program, on_delete=models.PROTECT, related_name="content_teams")
    name = models.CharField(max_length=120)
    members = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True,
                                     related_name="content_teams")
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(fields=["program", "name"], name="uniq_content_team_name")
        ]

    def __str__(self) -> str:
        return self.name


class BatchCurriculumCourse(TimeStampedModel):
    """Curriculum map: which courses a batch takes in each semester."""

    batch = models.ForeignKey(Batch, on_delete=models.CASCADE, related_name="curriculum_courses")
    semester_number = models.PositiveSmallIntegerField()
    course = models.ForeignKey(
        Course, on_delete=models.CASCADE, related_name="batch_curriculum_entries"
    )

    class Meta:
        ordering = ["batch__name", "semester_number", "course__code"]
        constraints = [
            models.UniqueConstraint(
                fields=["batch", "semester_number", "course"],
                name="uniq_curriculum_batch_sem_course",
            )
        ]

    def __str__(self) -> str:
        return f"{self.batch.name} Sem {self.semester_number}: {self.course.code}"


class CourseRollout(TimeStampedModel):
    university = models.ForeignKey(University, on_delete=models.PROTECT, related_name="rollouts")
    course = models.ForeignKey(Course, on_delete=models.PROTECT, related_name="rollouts")
    term = models.ForeignKey(
        Term, on_delete=models.PROTECT, null=True, blank=True, related_name="rollouts"
    )
    batch = models.ForeignKey(
        Batch, on_delete=models.PROTECT, null=True, blank=True, related_name="rollouts"
    )
    semester_number = models.PositiveSmallIntegerField(null=True, blank=True)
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
    # The version CSI last released to the university; drafts after it stay CSI-only.
    released_version = models.ForeignKey(
        CourseVersion, on_delete=models.PROTECT, null=True, blank=True,
        related_name="released_rollouts",
    )
    status = models.CharField(
        max_length=30, choices=RolloutStatus.choices, default=RolloutStatus.AWAITING_CSI_HEAD
    )
    status_changed_at = models.DateTimeField()
    # Edit SLA: runs from the university's edit request until the revision is back with them.
    edits_requested_at = models.DateTimeField(null=True, blank=True)
    edits_due_at = models.DateTimeField(null=True, blank=True)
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
    approval_reference_url = models.URLField(max_length=1000, blank=True)
    bos_meeting_date = models.DateField(null=True, blank=True)
    bos_resolution_reference = models.CharField(max_length=120, blank=True)
    bos_minutes_url = models.URLField(max_length=1000, blank=True)
    adaptation_request_note = models.TextField(blank=True)
    adaptation_decline_reason = models.TextField(blank=True)
    slot_overflow_override_reason = models.TextField(blank=True)
    handed_to_content_at = models.DateTimeField(null=True, blank=True)
    content_team = models.ForeignKey(
        ContentTeam, on_delete=models.PROTECT, null=True, blank=True, related_name="rollouts"
    )
    content_stage = models.CharField(max_length=30, choices=ContentStage.choices, blank=True)
    # Multi-semester / advance curriculum sharing may be flagged as tentative.
    is_tentative = models.BooleanField(default=False)
    initiated_by_side = models.CharField(
        max_length=20, choices=InitiatedBySide.choices, default=InitiatedBySide.CSI,
    )
    # Optional university-specific LTP override; falls back to Course default when null.
    lecture_classes_per_week = models.PositiveSmallIntegerField(null=True, blank=True)
    tutorial_classes_per_week = models.PositiveSmallIntegerField(null=True, blank=True)
    practice_classes_per_week = models.PositiveSmallIntegerField(null=True, blank=True)
    # Content Team loads course on learning.ccbp and delivers Prod Sequence (sheet link) + slots.
    learning_portal_url = models.URLField(max_length=1000, blank=True)
    prod_sequence_url = models.URLField(max_length=1000, blank=True)
    prod_sequence_submitted_at = models.DateTimeField(null=True, blank=True)
    estimated_slots_required = models.PositiveIntegerField(null=True, blank=True)
    available_slots_note = models.CharField(max_length=255, blank=True)
    # Program Ops loads the Prod Sequence via Campus Admin Portal into TeachOS -> Live.
    handed_to_program_ops_at = models.DateTimeField(null=True, blank=True)
    teachos_loaded_at = models.DateTimeField(null=True, blank=True)
    teachos_reference = models.CharField(max_length=255, blank=True)
    live_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    archived_at = models.DateTimeField(null=True, blank=True)
    raised_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="raised_rollouts"
    )
    raised_at = models.DateTimeField()
    sent_to_university_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-updated_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["university", "course", "term"],
                condition=Q(batch__isnull=True, term__isnull=False),
                name="uniq_rollout_univ_course_term",
            ),
            models.UniqueConstraint(
                fields=["university", "batch", "semester_number", "course"],
                condition=Q(batch__isnull=False),
                name="uniq_rollout_univ_batch_sem_course",
            ),
        ]

    @property
    def semester_label(self) -> str:
        if self.batch_id and self.semester_number:
            return self.batch.semester_label(self.semester_number, include_dates=True)
        return self.term.name if self.term_id else ""

    def __str__(self) -> str:
        scope = (
            f"{self.batch.name} Sem {self.semester_number}"
            if self.batch_id and self.semester_number
            else (self.term.code if self.term_id else "Unscoped")
        )
        return f"{self.university.code} / {self.course.code} / {scope}"


class UniversityRequirement(TimeStampedModel):
    """Standing requirements a university expects across adaptations (credit norms, etc.)."""

    university = models.ForeignKey(University, on_delete=models.CASCADE,
                                   related_name="requirements")
    category = models.CharField(max_length=30, choices=UniversityRequirementCategory.choices)
    title = models.CharField(max_length=200)
    body = models.TextField()
    is_active = models.BooleanField(default=True)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="recorded_requirements",
    )

    class Meta:
        ordering = ["-updated_at"]

    def __str__(self) -> str:
        return f"{self.university.code}: {self.title}"


class RolloutDeviation(TimeStampedModel):
    """Structured register of how an approved rollout differs from the NIAT base."""

    rollout = models.ForeignKey(CourseRollout, on_delete=models.CASCADE, related_name="deviations")
    category = models.CharField(max_length=20, choices=DeviationCategory.choices)
    summary = models.CharField(max_length=255)
    differs_from_base = models.TextField()
    bos_reason = models.TextField(blank=True)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="recorded_deviations",
    )

    class Meta:
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"{self.rollout_id}: {self.summary}"


class DeliveryFeedback(TimeStampedModel):
    """Post-live issues from Instructor Ops / capability managers (in-app or Zoho)."""

    rollout = models.ForeignKey(CourseRollout, on_delete=models.CASCADE,
                                related_name="delivery_feedback")
    channel = models.CharField(max_length=20, choices=DeliveryFeedbackChannel.choices)
    zoho_ticket_url = models.URLField(max_length=1000, blank=True)
    body = models.TextField()
    status = models.CharField(
        max_length=20,
        choices=DeliveryFeedbackStatus.choices,
        default=DeliveryFeedbackStatus.OPEN,
    )
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="owned_delivery_feedback",
    )
    reported_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="delivery_feedback",
    )

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"Delivery feedback on {self.rollout_id}"


# --------------------------------------------------------------------------- #
# Communication
# --------------------------------------------------------------------------- #


class CommunicationEntry(TimeStampedModel):
    """Comments and logged offline interactions on a rollout, or CSI-only course discussion."""

    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="communications")
    rollout = models.ForeignKey(
        CourseRollout, on_delete=models.CASCADE, null=True, blank=True,
        related_name="communications",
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


class RequestedEdit(TimeStampedModel):
    """One point a university asked to change, tracked until CSI marks it done."""

    rollout = models.ForeignKey(CourseRollout, on_delete=models.CASCADE,
                                related_name="requested_edits")
    request_log = models.ForeignKey("AuditLog", on_delete=models.PROTECT,
                                    related_name="requested_edits")
    description = models.TextField()
    added_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                 related_name="+")
    added_later = models.BooleanField(default=False)
    done_at = models.DateTimeField(null=True, blank=True)
    done_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                null=True, blank=True, related_name="+")
    addressed_in_version = models.ForeignKey(
        "CourseVersion",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="addressed_edits",
    )

    class Meta:
        ordering = ["created_at"]

    def __str__(self) -> str:
        return self.description[:60]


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
    course = models.ForeignKey(
        Course, on_delete=models.PROTECT, null=True, blank=True, related_name="audit_logs"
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
    # What changed: the reason, note, edited fields or version, shown under the title.
    detail = models.TextField(blank=True)
    rollout = models.ForeignKey(
        CourseRollout, on_delete=models.CASCADE, null=True, blank=True,
        related_name="notifications",
    )
    course = models.ForeignKey(
        Course, on_delete=models.CASCADE, null=True, blank=True, related_name="notifications"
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


class MediaBlob(models.Model):
    """Binary payload for uploaded artifacts on serverless hosts (demo / testing)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    file_name = models.CharField(max_length=255)
    data = models.BinaryField()
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return self.file_name
