"""Scoped querysets: the only way views read data.

Out-of-scope rows are filtered out, so lookups for another university's data
return 404 and never reveal that the record exists.
"""

from django.db.models import OuterRef, Q, QuerySet, Subquery

from adaptation.constants.enums import Visibility
from adaptation.domain.access_policy import Actor, can_view_internal
from adaptation.models import (
    AuditLog,
    ChangeRequest,
    CommunicationEntry,
    Course,
    CourseRollout,
    CourseVersion,
    Term,
    University,
    UniversityContact,
)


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


def terms(actor: Actor) -> QuerySet:
    queryset = Term.objects.select_related("program")
    if actor.is_university_scoped:
        return queryset.filter(rollouts__university_id=actor.university_id).distinct()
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
        return queryset.filter(university_id=actor.university_id)
    return _program_filter(actor, queryset, "course__program_id")


def courses(actor: Actor) -> QuerySet:
    queryset = Course.objects.select_related("program")
    if actor.is_university_scoped:
        return queryset.filter(rollouts__university_id=actor.university_id).distinct()
    return _program_filter(actor, queryset)


def course_versions(actor: Actor) -> QuerySet:
    queryset = CourseVersion.objects.select_related(
        "course", "rollout__university", "created_by"
    )
    if actor.is_university_scoped:
        shared_ids = CourseRollout.objects.filter(university_id=actor.university_id).values(
            "base_version_id"
        )
        return queryset.filter(
            Q(rollout__university_id=actor.university_id) | Q(id__in=shared_ids)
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
            Q(rollout__university_id=actor.university_id)
            | Q(change_request__university_id=actor.university_id)
        )
    return queryset
