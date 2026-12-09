"""Scoped querysets: the only way views read data.

Out-of-scope rows are filtered out, so lookups for another university's data
return 404 and never reveal that the record exists.
"""

from django.db.models import Q, QuerySet

from adaptation.constants.enums import PublishStatus, Role, Visibility
from adaptation.domain.access_policy import Actor
from adaptation.models import (
    Approval,
    AuditLog,
    Campus,
    ChangeRequest,
    CommunicationEntry,
    Course,
    CourseRollout,
    CourseVersion,
    SlotInfo,
    Term,
    University,
    UniversityContact,
    ValidationFeedback,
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


def campuses(actor: Actor) -> QuerySet:
    return Campus.objects.filter(university__in=universities(actor)).select_related("university")


def contacts(actor: Actor) -> QuerySet:
    return UniversityContact.objects.filter(university__in=universities(actor)).select_related(
        "university", "campus"
    )


def terms(actor: Actor) -> QuerySet:
    queryset = Term.objects.select_related("program")
    if actor.is_university_scoped:
        return queryset.filter(rollouts__university_id=actor.university_id).distinct()
    return _program_filter(actor, queryset)


def rollouts(actor: Actor) -> QuerySet:
    queryset = CourseRollout.objects.select_related(
        "university",
        "course",
        "term",
        "coordinator",
        "base_version",
        "active_version",
        "shared_by",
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
        "course", "university", "term", "created_by", "parent_version"
    )
    if actor.is_university_scoped:
        pinned_ids = CourseRollout.objects.filter(university_id=actor.university_id).values(
            "base_version_id"
        )
        return queryset.filter(publish_status=PublishStatus.PUBLISHED).filter(
            Q(university_id=actor.university_id) | Q(id__in=pinned_ids)
        )
    return _program_filter(actor, queryset, "course__program_id")


def change_requests(actor: Actor) -> QuerySet:
    queryset = ChangeRequest.objects.select_related(
        "rollout",
        "university",
        "course",
        "term",
        "owner",
        "assigned_content",
        "created_by",
        "resolved_in_version",
    ).prefetch_related("involved_teams")
    if actor.is_university_scoped:
        return queryset.filter(university_id=actor.university_id)
    return _program_filter(actor, queryset, "course__program_id")


def communications(actor: Actor) -> QuerySet:
    queryset = (
        CommunicationEntry.objects.filter(rollout__in=rollouts(actor))
        .select_related("author", "change_request")
        .prefetch_related("contacts")
    )
    if actor.role == Role.UNIVERSITY_USER:
        return queryset.filter(visibility=Visibility.EXTERNAL)
    return queryset


def approvals(actor: Actor) -> QuerySet:
    return Approval.objects.filter(rollout__in=rollouts(actor)).select_related(
        "course_version", "approver_contact", "recorded_by"
    )


def validation_feedbacks(actor: Actor) -> QuerySet:
    return ValidationFeedback.objects.filter(rollout__in=rollouts(actor)).select_related(
        "validator", "campus", "course_version"
    )


def slot_infos(actor: Actor) -> QuerySet:
    queryset = SlotInfo.objects.select_related("university", "course", "term")
    if actor.is_university_scoped:
        return queryset.filter(university_id=actor.university_id)
    return _program_filter(actor, queryset, "course__program_id")


def audit_logs(actor: Actor) -> QuerySet:
    queryset = AuditLog.objects.select_related("actor")
    if actor.is_university_scoped:
        return queryset.filter(
            Q(rollout__university_id=actor.university_id)
            | Q(change_request__university_id=actor.university_id)
        )
    return queryset
