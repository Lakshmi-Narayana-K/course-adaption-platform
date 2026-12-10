from django.db import IntegrityError, transaction
from django.db.models import Max

from adaptation.constants.enums import (
    CSI_EDITABLE_STATUSES,
    CSI_HEAD_REVIEW_STATUSES,
    AuditEntityType,
)
from adaptation.constants.permissions import Permission
from adaptation.domain import access_policy as policy
from adaptation.domain.access_policy import Actor
from adaptation.domain.audit import record_audit
from adaptation.exceptions import DomainError
from adaptation.models import Course, CourseRollout, CourseVersion, Program
from adaptation.storages.artifact_storage import ArtifactStorageService

COURSE_EDITABLE_FIELDS = ("code", "title", "description")


def normalize_course_code(code: str) -> str:
    """'ds 202' and 'DS202' are the same course; codes are stored uppercase without spaces."""
    return "".join(code.split()).upper()


def _normalized(data: dict) -> dict:
    if "code" not in data:
        return data
    return {**data, "code": normalize_course_code(data["code"])}


@transaction.atomic
def create_course(actor: Actor, *, program: Program, data: dict) -> Course:
    policy.require(actor, Permission.MANAGE_COURSES)
    data = _normalized(data)
    if Course.objects.filter(program=program, code=data["code"]).exists():
        raise DomainError(f"A course with code {data['code']} already exists.")
    return Course.objects.create(
        program=program, **{key: data[key] for key in COURSE_EDITABLE_FIELDS if key in data}
    )


@transaction.atomic
def update_course(actor: Actor, course: Course, data: dict) -> Course:
    policy.require(actor, Permission.MANAGE_COURSES)
    data = _normalized(data)
    for field in COURSE_EDITABLE_FIELDS:
        if field in data:
            setattr(course, field, data[field])
    try:
        course.save()
    except IntegrityError as error:
        raise DomainError("A course with this code already exists.") from error
    return course


def _create_version(actor: Actor, *, course: Course, rollout: CourseRollout | None, siblings,
                    artifact_url: str, artifact_file, notes: str) -> CourseVersion:
    ArtifactStorageService.ensure_link_or_file(artifact_url, artifact_file, "version")
    ArtifactStorageService.ensure_course_document(artifact_url, artifact_file)
    highest = siblings.aggregate(highest=Max("version_number"))["highest"]
    version = CourseVersion(
        course=course,
        rollout=rollout,
        version_number=(highest or 0) + 1,
        artifact_url=artifact_url,
        notes=notes,
        created_by=actor.user,
    )
    ArtifactStorageService.attach(version, file_field="artifact_file",
                                  uploaded_file=artifact_file,
                                  name_field="artifact_original_name")
    version.save()
    return version


@transaction.atomic
def upload_base_version(actor: Actor, course: Course, *, artifact_url: str = "",
                        artifact_file=None, notes: str = "") -> CourseVersion:
    """Add the next base version (v1, v2, …).

    Rollouts still in the CSI Head's first review that have no university-specific version
    move to the new base, so the Head reviews the updated document. Rollouts already with a
    university keep theirs and are flagged as behind.
    """
    policy.require(actor, Permission.MANAGE_COURSES)
    course = Course.objects.select_for_update().get(pk=course.pk)
    version = _create_version(
        actor, course=course, rollout=None,
        siblings=CourseVersion.objects.filter(course=course, rollout__isnull=True),
        artifact_url=artifact_url, artifact_file=artifact_file, notes=notes,
    )
    record_audit(
        entity_type=AuditEntityType.COURSE_VERSION,
        actor_user=actor.user,
        event_type="base_version_uploaded",
        course=course,
        after={"course": course.code, "version": version.label},
    )
    in_first_review = CourseRollout.objects.filter(
        course=course, status__in=CSI_HEAD_REVIEW_STATUSES, sent_to_university_at__isnull=True,
    ).exclude(versions__isnull=False)
    for rollout in in_first_review.select_for_update():
        previous = rollout.current_version.label
        rollout.base_version = version
        rollout.current_version = version
        rollout.save(update_fields=["base_version", "current_version", "updated_at"])
        record_audit(
            entity_type=AuditEntityType.COURSE_VERSION,
            actor_user=actor.user,
            event_type="base_version_applied",
            rollout=rollout,
            before={"current_version": previous},
            after={"current_version": version.label},
        )
    return version


@transaction.atomic
def upload_rollout_version(actor: Actor, rollout: CourseRollout, *, artifact_url: str = "",
                           artifact_file=None, notes: str = "") -> CourseVersion:
    """Add the university's next version; it reaches them only after the CSI Head approves."""
    policy.require(actor, Permission.MANAGE_COURSES)
    rollout = CourseRollout.objects.select_for_update().get(pk=rollout.pk)
    if rollout.status not in CSI_EDITABLE_STATUSES:
        raise DomainError(
            f"This rollout is '{rollout.get_status_display()}'. A new version can be uploaded "
            "only while it is with CSI (in the Head's review or after edits are requested).",
            code="rollout_not_editable",
        )
    version = _create_version(
        actor, course=rollout.course, rollout=rollout,
        siblings=CourseVersion.objects.filter(rollout=rollout),
        artifact_url=artifact_url, artifact_file=artifact_file, notes=notes,
    )
    previous_version = rollout.current_version
    rollout.current_version = version
    rollout.save(update_fields=["current_version", "updated_at"])
    record_audit(
        entity_type=AuditEntityType.COURSE_VERSION,
        actor_user=actor.user,
        event_type="version_uploaded",
        rollout=rollout,
        before={"current_version": previous_version.label},
        after={"current_version": version.label},
    )
    return version
