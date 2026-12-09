from django.db import IntegrityError, transaction

from adaptation.constants.enums import (
    AuditEntityType,
    ChangeRequestStatus,
    PublishStatus,
    RolloutStatus,
)
from adaptation.domain import access_policy as policy
from adaptation.domain.access_policy import Actor
from adaptation.domain.audit import record_audit
from adaptation.exceptions import DomainError
from adaptation.models import ChangeRequest, Course, CourseRollout, CourseVersion, Program
from adaptation.notifications import recipients
from adaptation.notifications.dispatcher import notify
from adaptation.storages.artifact_storage import ArtifactStorageService

COURSE_EDITABLE_FIELDS = ("code", "title", "description", "base_content_hours", "modules_json")
ADAPTED_VERSION_OPEN_REQUEST_STATUSES = (
    ChangeRequestStatus.LOGGED,
    ChangeRequestStatus.WITH_CONTENT,
    ChangeRequestStatus.UPDATED_VERSION_READY,
)


@transaction.atomic
def create_course(actor: Actor, *, program: Program, data: dict) -> Course:
    policy.ensure_can_manage_courses(actor)
    if Course.objects.filter(program=program, code=data["code"]).exists():
        raise DomainError(f"A course with code {data['code']} already exists.")
    return Course.objects.create(
        program=program, **{key: data[key] for key in COURSE_EDITABLE_FIELDS if key in data}
    )


@transaction.atomic
def update_course(actor: Actor, course: Course, data: dict) -> Course:
    policy.ensure_can_manage_courses(actor)
    for field in COURSE_EDITABLE_FIELDS:
        if field in data:
            setattr(course, field, data[field])
    try:
        course.save()
    except IntegrityError as error:
        raise DomainError("A course with this code already exists.") from error
    return course


def _save_version(version: CourseVersion) -> None:
    try:
        with transaction.atomic():
            version.save()
    except IntegrityError as error:
        raise DomainError(
            f"Version label {version.version_label} already exists for this scope.",
            code="duplicate_version_label",
        ) from error


@transaction.atomic
def create_base_version(
    actor: Actor,
    course: Course,
    *,
    version_label: str,
    publish: bool,
    artifact_url: str = "",
    artifact_file=None,
    content_hours=0,
    self_learning_hours=0,
    changelog: str = "",
    parent_version: CourseVersion | None = None,
) -> CourseVersion:
    policy.ensure_can_manage_courses(actor)
    ArtifactStorageService.ensure_link_or_file(artifact_url, artifact_file, "base version")
    if parent_version is not None and (
        parent_version.course_id != course.pk or not parent_version.is_base
    ):
        raise DomainError("The parent version must be a base version of the same course.")
    version = CourseVersion(
        course=course,
        version_label=version_label,
        publish_status=PublishStatus.PUBLISHED if publish else PublishStatus.DRAFT,
        parent_version=parent_version,
        artifact_url=artifact_url,
        content_hours=content_hours,
        self_learning_hours=self_learning_hours,
        changelog=changelog,
        created_by=actor.user,
    )
    ArtifactStorageService.attach(version, file_field="artifact_file",
                                  uploaded_file=artifact_file,
                                  name_field="artifact_original_name")
    _save_version(version)
    return version


@transaction.atomic
def publish_version(actor: Actor, version: CourseVersion) -> CourseVersion:
    policy.ensure_can_manage_courses(actor)
    if version.publish_status == PublishStatus.PUBLISHED:
        raise DomainError("This version is already published.")
    version.publish_status = PublishStatus.PUBLISHED
    version.save()
    return version


@transaction.atomic
def create_adapted_version(
    actor: Actor,
    rollout: CourseRollout,
    *,
    version_label: str,
    artifact_url: str = "",
    artifact_file=None,
    content_hours=0,
    self_learning_hours=0,
    changelog: str = "",
    is_deviation_from_base: bool = False,
    deviation_summary: str = "",
    resolves_change_requests: list[ChangeRequest] | None = None,
) -> CourseVersion:
    """Publish an immutable university/term version and make it the rollout's active version."""
    policy.ensure_can_upload_adapted_version(actor)
    ArtifactStorageService.ensure_link_or_file(artifact_url, artifact_file, "adapted version")
    if rollout.status != RolloutStatus.IN_REVIEW:
        raise DomainError("Adapted versions can only be attached while the rollout is in review.")
    if is_deviation_from_base and not deviation_summary.strip():
        raise DomainError("Summarise how this version deviates from the base curriculum.",
                          code="deviation_summary_required")
    resolves_change_requests = resolves_change_requests or []
    for change_request in resolves_change_requests:
        if change_request.rollout_id != rollout.pk:
            raise DomainError(f"{change_request.reference_code} belongs to another rollout.")
        if change_request.status not in ADAPTED_VERSION_OPEN_REQUEST_STATUSES:
            raise DomainError(
                f"{change_request.reference_code} is '{change_request.get_status_display()}' "
                "and cannot be linked to a new version."
            )

    previous_version = rollout.active_version
    version = CourseVersion(
        course=rollout.course,
        university=rollout.university,
        term=rollout.term,
        version_label=version_label,
        publish_status=PublishStatus.PUBLISHED,
        parent_version=previous_version,
        is_deviation_from_base=is_deviation_from_base,
        deviation_summary=deviation_summary,
        artifact_url=artifact_url,
        content_hours=content_hours,
        self_learning_hours=self_learning_hours,
        changelog=changelog,
        created_by=actor.user,
    )
    ArtifactStorageService.attach(version, file_field="artifact_file",
                                  uploaded_file=artifact_file,
                                  name_field="artifact_original_name")
    _save_version(version)

    rollout.active_version = version
    rollout.save(update_fields=["active_version", "updated_at"])
    ChangeRequest.objects.filter(pk__in=[cr.pk for cr in resolves_change_requests]).update(
        resolved_in_version=version
    )

    record_audit(
        entity_type=AuditEntityType.COURSE_VERSION,
        actor_user=actor.user,
        event_type="adapted_version_published",
        rollout=rollout,
        before={"active_version": previous_version.version_label},
        after={
            "active_version": version.version_label,
            "is_deviation_from_base": is_deviation_from_base,
            "resolves": [cr.reference_code for cr in resolves_change_requests],
        },
    )
    notify(
        event_type="adapted_version_published",
        recipients=recipients.rollout_internal_recipients(rollout),
        subject=f"{rollout}: version {version_label} published",
        body=(
            f"Version {version_label} is now the active version for {rollout}."
            + (f"\nDeviation from base: {deviation_summary}" if is_deviation_from_base else "")
        ),
        rollout=rollout,
        exclude_user=actor.user,
    )
    return version
