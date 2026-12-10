"""Scoped querysets: the only way views read data.

Out-of-scope rows are filtered out, so lookups for another university's data
return 404 and never reveal that the record exists.
"""

from django.db.models import OuterRef, Q, QuerySet, Subquery

from adaptation.constants.enums import (
    AWAITING_HEAD_REQUEST_STATUSES,
    UNRELEASED_ROLLOUT_STATUSES,
    Visibility,
)
from adaptation.domain.access_policy import Actor, can_view_internal
from adaptation.models import (
    AuditLog,
    ChangeRequest,
    CommunicationEntry,
    Course,
    CourseRollout,
    CourseVersion,
    Notification,
    Term,
    University,
    UniversityContact,
)

CSI_INTERNAL_STATUSES = UNRELEASED_ROLLOUT_STATUSES | AWAITING_HEAD_REQUEST_STATUSES
SEND_BACK_EVENTS = ("status_changed:send_back", "status_changed:send_back_share")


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
    return CourseRollout.objects.filter(university_id=actor.university_id).exclude(
        status__in=UNRELEASED_ROLLOUT_STATUSES
    )


def terms(actor: Actor) -> QuerySet:
    queryset = Term.objects.select_related("program")
    if actor.is_university_scoped:
        return queryset.filter(rollouts__in=_released_rollouts(actor)).distinct()
    return _program_filter(actor, queryset)


def rollouts(actor: Actor) -> QuerySet:
    latest_base = CourseVersion.objects.filter(
        course_id=OuterRef("course_id"), rollout__isnull=True
    ).order_by("-version_number")
    queryset = CourseRollout.objects.select_related(
        "university", "course", "term", "coordinator", "base_version", "current_version",
        "shared_by", "approved_by",
    ).annotate(
        latest_base_version_number=Subquery(latest_base.values("version_number")[:1]),
        latest_base_created_at=Subquery(latest_base.values("created_at")[:1]),
    )
    if actor.is_university_scoped:
        return queryset.filter(university_id=actor.university_id).exclude(
            status__in=UNRELEASED_ROLLOUT_STATUSES
        )
    return _program_filter(actor, queryset, "course__program_id")


def courses(actor: Actor) -> QuerySet:
    queryset = Course.objects.select_related("program")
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
            Q(rollout__in=released) | Q(id__in=released.values("base_version_id"))
        )
    return _program_filter(actor, queryset, "course__program_id")


def change_requests(actor: Actor) -> QuerySet:
    queryset = ChangeRequest.objects.select_related(
        "rollout", "university", "course", "term", "owner", "created_by", "resolved_in_version",
    )
    if actor.is_university_scoped:
        return queryset.filter(university_id=actor.university_id)
    return _program_filter(actor, queryset, "course__program_id")


def communications(actor: Actor) -> QuerySet:
    queryset = (
        CommunicationEntry.objects.filter(rollout__in=rollouts(actor))
        .select_related("author", "change_request")
        .prefetch_related("contacts")
    )
    if not can_view_internal(actor):
        return queryset.filter(visibility=Visibility.EXTERNAL)
    return queryset


def audit_logs(actor: Actor) -> QuerySet:
    queryset = AuditLog.objects.select_related("actor")
    if actor.is_university_scoped:
        return queryset.filter(
            Q(rollout__in=_released_rollouts(actor))
            | Q(change_request__university_id=actor.university_id)
        ).exclude(
            Q(to_status__in=CSI_INTERNAL_STATUSES)
            | Q(from_status__in=CSI_INTERNAL_STATUSES, event_type__in=SEND_BACK_EVENTS)
        )
    return queryset


def notifications(actor: Actor) -> QuerySet:
    return Notification.objects.filter(recipient=actor.user).select_related(
        "audit_log__actor__profile", "rollout", "change_request"
    )
