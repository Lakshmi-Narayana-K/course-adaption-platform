"""Scoped querysets: the only way views read data.

Out-of-scope rows are filtered out, so lookups for another university's data
return 404 and never reveal that the record exists. Universities see a rollout only
once the CSI Head has sent it to them, and only the versions the Head released.
"""

from django.db.models import F, OuterRef, Q, QuerySet, Subquery
from django.db.models.functions import Coalesce

from adaptation.constants.enums import (
    ReviewStatus,
    Role,
    RolloutStatus,
    Visibility,
)
from adaptation.domain.access_policy import Actor, can_view_internal
from adaptation.models import (
    AuditLog,
    Batch,
    CommunicationEntry,
    ContentTeam,
    Course,
    CourseRollout,
    CourseVersion,
    Notification,
    Term,
    University,
    UniversityContact,
    UniversityTermCalendar,
)

HEAD_SEND_BACK_EVENTS = ("status_changed:request_changes",)
CONTENT_PHASE_EVENTS = ("content_stage_updated",)
# CSI ticking off edits while revising; the university sees the result with the revision.
REVISION_PROGRESS_EVENTS = ("requested_edit_marked",)


def _program_filter(actor: Actor, queryset: QuerySet, path: str = "program_id") -> QuerySet:
    if actor.program_id:
        return queryset.filter(**{path: actor.program_id})
    return queryset


def universities(actor: Actor) -> QuerySet:
    queryset = University.objects.select_related("program", "default_coordinator")
    if actor.is_university_scoped:
        return queryset.filter(id=actor.university_id)
    return _program_filter(actor, queryset)


def contacts(actor: Actor) -> QuerySet:
    return UniversityContact.objects.filter(
        university__in=universities(actor)
    ).select_related("university")


def _released_rollouts(actor: Actor) -> QuerySet:
    return CourseRollout.objects.filter(university_id=actor.university_id,
                                        sent_to_university_at__isnull=False)


def terms(actor: Actor) -> QuerySet:
    queryset = Term.objects.select_related("program").filter(is_active=True)
    if actor.is_university_scoped:
        if actor.program_id:
            return queryset.filter(program_id=actor.program_id)
        if actor.university_id:
            program_id = University.objects.filter(pk=actor.university_id).values_list(
                "program_id", flat=True,
            ).first()
            if program_id:
                return queryset.filter(program_id=program_id)
        return queryset.filter(rollouts__in=_released_rollouts(actor)).distinct()
    return _program_filter(actor, queryset)


def batches(actor: Actor) -> QuerySet:
    queryset = Batch.objects.select_related("program").prefetch_related(
        "universities", "curriculum_courses__course"
    ).filter(is_active=True)
    if actor.is_university_scoped and actor.university_id:
        return queryset.filter(universities__id=actor.university_id).distinct()
    return _program_filter(actor, queryset)


def term_calendars(actor: Actor) -> QuerySet:
    if actor.is_university_scoped:
        return UniversityTermCalendar.objects.none()
    queryset = UniversityTermCalendar.objects.select_related(
        "university", "term", "batch", "updated_by"
    )
    if actor.program_id:
        return queryset.filter(
            Q(term__program_id=actor.program_id) | Q(batch__program_id=actor.program_id)
        )
    return queryset


def content_teams(actor: Actor) -> QuerySet:
    if actor.is_university_scoped:
        return ContentTeam.objects.none()
    queryset = ContentTeam.objects.filter(is_active=True).prefetch_related("members")
    return _program_filter(actor, queryset)


def rollouts(actor: Actor, *, include_archived: bool = False) -> QuerySet:
    latest_base = CourseVersion.objects.filter(
        course_id=OuterRef("course_id"), rollout__isnull=True,
        review_status=ReviewStatus.APPROVED,
    ).order_by("-version_number")
    queryset = CourseRollout.objects.select_related(
        "university", "course", "term", "batch", "coordinator", "base_version", "current_version",
        "released_version", "raised_by", "approved_by", "content_team",
    ).annotate(
        latest_base_version_number=Subquery(latest_base.values("version_number")[:1]),
        latest_base_created_at=Subquery(
            latest_base.annotate(available_at=Coalesce("reviewed_at", "created_at"))
            .values("available_at")[:1]
        ),
    )
    if not include_archived:
        queryset = queryset.filter(archived_at__isnull=True, course__archived_at__isnull=True)
    if actor.is_university_scoped:
        return queryset.filter(university_id=actor.university_id).filter(
            Q(sent_to_university_at__isnull=False)
            | Q(status__in=(
                RolloutStatus.ADAPTATION_REQUESTED,
                RolloutStatus.ADAPTATION_DECLINED,
            )),
        )
    if actor.role == Role.INSTRUCTOR_OPS:
        uni_ids = actor.user.profile.assigned_universities.values_list("id", flat=True)
        return queryset.filter(
            university_id__in=uni_ids,
            status__in=(
                RolloutStatus.LIVE,
                RolloutStatus.WITH_PROGRAM_OPS,
                RolloutStatus.COMPLETED,
            ),
        )
    if actor.role == Role.CONTENT_TEAM:
        queryset = queryset.filter(content_team__members=actor.user)
    queryset = _program_filter(actor, queryset, "course__program_id")
    return queryset


def courses(actor: Actor, *, catalog: bool = False, include_archived: bool = False) -> QuerySet:
    queryset = Course.objects.select_related("program")
    if not include_archived:
        queryset = queryset.filter(archived_at__isnull=True)
    if actor.is_university_scoped and catalog:
        return _program_filter(actor, queryset).filter(
            is_test_data=False,
            versions__rollout__isnull=True,
            versions__review_status=ReviewStatus.APPROVED,
        ).distinct()
    if actor.is_university_scoped:
        return queryset.filter(rollouts__in=_released_rollouts(actor)).distinct()
    return _program_filter(actor, queryset)


def course_versions(actor: Actor) -> QuerySet:
    queryset = CourseVersion.objects.select_related(
        "course", "rollout__university", "created_by"
    )
    if actor.is_university_scoped:
        released = _released_rollouts(actor)
        return queryset.filter(
            Q(id__in=released.values("base_version_id"))
            | Q(id__in=released.values("released_version_id"))
            | Q(rollout__in=released, rollout__released_version__rollout=F("rollout"),
                version_number__lte=F("rollout__released_version__version_number"))
        )
    return _program_filter(actor, queryset, "course__program_id")


def communications(actor: Actor) -> QuerySet:
    queryset = CommunicationEntry.objects.select_related("author").prefetch_related("contacts")
    if not can_view_internal(actor):
        return queryset.filter(rollout__in=rollouts(actor), visibility=Visibility.EXTERNAL)
    return queryset.filter(
        Q(rollout__in=rollouts(actor)) | Q(rollout__isnull=True, course__in=courses(actor))
    )


UNIVERSITY_VISIBLE_TO_STATUSES = (
    "",
    RolloutStatus.ADAPTATION_REQUESTED,
    RolloutStatus.ADAPTATION_DECLINED,
    RolloutStatus.AWAITING_UNIVERSITY_REVIEW,
    RolloutStatus.EDITS_REQUESTED_BY_UNIVERSITY,
    RolloutStatus.APPROVED_BY_UNIVERSITY,
    RolloutStatus.LIVE,
)


def audit_logs(actor: Actor) -> QuerySet:
    """Universities only see external-boundary status transitions and external events."""
    queryset = AuditLog.objects.select_related(
        "actor", "rollout__university", "rollout__course", "rollout__term", "course",
    )
    if actor.is_university_scoped:
        return queryset.filter(
            rollout__in=rollouts(actor),
        ).filter(
            Q(to_status__in=UNIVERSITY_VISIBLE_TO_STATUSES)
            | Q(event_type__in=("adaptation_requested", "adaptation_declined")),
        ).exclude(
            Q(event_type__in=CONTENT_PHASE_EVENTS)
            | Q(event_type__in=HEAD_SEND_BACK_EVENTS)
            | Q(event_type__in=REVISION_PROGRESS_EVENTS)
            | Q(event_type="slot_planning_updated")
            | Q(event_type="comment_posted", after_data__visibility=Visibility.INTERNAL)
            | Q(event_type="version_uploaded")
            | Q(event_type="base_version_applied")
        )
    if actor.role == Role.CONTENT_TEAM:
        return queryset.filter(
            Q(rollout__in=rollouts(actor)) | Q(rollout__isnull=True, course__in=courses(actor))
        )
    return queryset


def notifications(actor: Actor) -> QuerySet:
    return Notification.objects.filter(recipient=actor.user).select_related(
        "audit_log__actor__profile", "rollout", "course"
    )
