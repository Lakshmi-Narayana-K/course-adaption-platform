from decimal import Decimal

from django.db import IntegrityError, transaction
from django.db.models import Max
from django.utils import timezone

from adaptation.constants.enums import (
    CSI_EDITABLE_STATUSES,
    CSI_HEAD_REVIEW_STATUSES,
    AuditEntityType,
    ReviewStatus,
)
from adaptation.constants.permissions import Permission
from adaptation.domain import access_policy as policy
from adaptation.domain.access_policy import Actor
from adaptation.domain.audit import record_audit
from adaptation.exceptions import DomainError
from adaptation.interactors.communications import post_communication
from adaptation.models import Course, CourseEditProposal, CourseRollout, CourseVersion, Program
from adaptation.storages.artifact_storage import ArtifactStorageService

COURSE_EDITABLE_FIELDS = (
    "code",
    "title",
    "description",
    "credits",
    "credits_override_note",
    "lecture_classes_per_week",
    "tutorial_classes_per_week",
    "practice_classes_per_week",
    "is_test_data",
)
REVIEW_ACTIONS = ("approve", "request_changes")


def approved_base_versions(course: Course):
    """Approved base versions (uploaded directly or approved by the CSI Head), newest first;
    only these reach rollouts."""
    return CourseVersion.objects.filter(
        course=course, rollout__isnull=True, review_status=ReviewStatus.APPROVED
    ).order_by("-version_number")


def normalize_course_code(code: str) -> str:
    """'ds 202' and 'DS202' are the same course; codes are stored uppercase without spaces."""
    return "".join(code.split()).upper()


def _normalized(data: dict) -> dict:
    if "code" not in data:
        return data
    return {**data, "code": normalize_course_code(data["code"])}


def computed_credits(lecture: int, tutorial: int, practice: int) -> Decimal:
    """Credits = L + T + P/2 (1 per lecture/tutorial hour, 0.5 per practical hour) (#14)."""
    return Decimal(lecture) + Decimal(tutorial) + (Decimal(practice) / Decimal(2))


def _validate_course_ldp(data: dict) -> None:
    lecture = int(data.get("lecture_classes_per_week", 0) or 0)
    tutorial = int(data.get("tutorial_classes_per_week", 0) or 0)
    practice = int(data.get("practice_classes_per_week", 0) or 0)
    if lecture + tutorial + practice < 1:
        raise DomainError(
            "Set at least one of Lecture, Tutorial, or Practice above 0.",
            code="invalid_ltp",
        )
    expected = computed_credits(lecture, tutorial, practice)
    credits = data.get("credits")
    if credits is None:
        data["credits"] = expected
        return
    credits_dec = Decimal(str(credits))
    if credits_dec < Decimal("0.5"):
        raise DomainError("Credits must be at least 0.5.", code="invalid_credits")
    if credits_dec != expected and not (data.get("credits_override_note") or "").strip():
        raise DomainError(
            f"Credits ({credits_dec:g}) differ from L + T + P/2 ({expected:g}). "
            "Add a credits override note to explain the difference.",
            code="credits_override_note_required",
        )


@transaction.atomic
def create_course(actor: Actor, *, program: Program, data: dict) -> Course:
    policy.require(actor, Permission.MANAGE_COURSES)
    data = _normalized(data)
    ltp_keys = ("lecture_classes_per_week", "tutorial_classes_per_week", "practice_classes_per_week")
    if "credits" in data or any(key in data for key in ltp_keys):
        merged = {field: data.get(field, 0 if field.endswith("_per_week") else None)
                  for field in COURSE_EDITABLE_FIELDS}
        _validate_course_ldp(merged)
        if "credits" not in data and merged.get("credits") is not None:
            data["credits"] = merged["credits"]
    if Course.objects.filter(program=program, code=data["code"], archived_at__isnull=True).exists():
        raise DomainError(f"A course with code {data['code']} already exists.")
    return Course.objects.create(
        program=program, **{key: data[key] for key in COURSE_EDITABLE_FIELDS if key in data}
    )


def _apply_course_edit(course: Course, data: dict) -> None:
    for field, value in data.items():
        if field == "credits" and value is not None:
            value = Decimal(str(value))
        setattr(course, field, value)
    try:
        with transaction.atomic():
            course.save()
    except IntegrityError as error:
        raise DomainError("A course with this code already exists.") from error


def _ensure_reviewable(actor: Actor, *, status: str, action: str, note: str) -> None:
    policy.require(actor, Permission.APPROVE_OUTGOING)
    if action not in REVIEW_ACTIONS:
        raise DomainError(f"Unknown action '{action}'.")
    if status != ReviewStatus.AWAITING_CSI_HEAD:
        raise DomainError("This is no longer waiting for approval.", code="not_awaiting_review")
    if action == "request_changes" and not note.strip():
        raise DomainError("Say what should change.", code="reason_required")


@transaction.atomic
def update_course(actor: Actor, course: Course, data: dict, *,
                  ask_csi_head: bool = False) -> Course:
    """Edits apply at once, unless a coordinator asks the CSI Head to approve them first.

    If the CSI Head previously requested changes on an edit proposal, resubmission by a
    coordinator must go back to the Head (#7).
    """
    policy.require(actor, Permission.MANAGE_COURSES)
    data = _normalized(data)
    ltp_keys = ("lecture_classes_per_week", "tutorial_classes_per_week", "practice_classes_per_week")
    if "credits" in data or any(key in data for key in ltp_keys):
        merged = {field: data.get(field, getattr(course, field)) for field in COURSE_EDITABLE_FIELDS}
        if any(key in data for key in ltp_keys) and "credits" not in data:
            expected = computed_credits(
                merged.get("lecture_classes_per_week"),
                merged.get("tutorial_classes_per_week"),
                merged.get("practice_classes_per_week"),
            )
            if expected is not None:
                data["credits"] = expected
                merged["credits"] = expected
        _validate_course_ldp(merged)
    latest_proposal = course.edit_proposals.first()
    if (
        latest_proposal is not None
        and latest_proposal.status == ReviewStatus.CHANGES_REQUESTED
        and not actor.can(Permission.APPROVE_OUTGOING)
    ):
        ask_csi_head = True
    changes = {field: data[field] for field in COURSE_EDITABLE_FIELDS
               if field in data and data[field] != getattr(course, field)}
    if not changes:
        return course
    previous = {field: getattr(course, field) for field in changes}
    serialized_changes = {
        k: (str(v) if isinstance(v, Decimal) else v) for k, v in changes.items()
    }
    serialized_previous = {
        k: (str(v) if isinstance(v, Decimal) else v) for k, v in previous.items()
    }
    if actor.can(Permission.APPROVE_OUTGOING) or not ask_csi_head:
        _apply_course_edit(course, changes)
        record_audit(
            entity_type=AuditEntityType.COURSE,
            actor_user=actor.user,
            event_type="course_updated",
            course=course,
            before=serialized_previous,
            after={"changes": serialized_changes},
        )
        return course
    if "code" in changes and Course.objects.filter(
            program=course.program, code=changes["code"]).exclude(pk=course.pk).exists():
        raise DomainError(f"A course with code {changes['code']} already exists.")
    course.edit_proposals.filter(status=ReviewStatus.AWAITING_CSI_HEAD).update(
        status=ReviewStatus.SUPERSEDED)
    proposal = CourseEditProposal.objects.create(
        course=course,
        proposed_data=serialized_changes,
        proposed_by=actor.user,
        previous_data=serialized_previous,
    )
    record_audit(
        entity_type=AuditEntityType.COURSE,
        actor_user=actor.user,
        event_type="course_edit_proposed",
        course=course,
        before=serialized_previous,
        after={"proposal": str(proposal.pk), "changes": serialized_changes,
               "proposed_by": actor.user.pk},
    )
    return course


@transaction.atomic
def review_course_edit(actor: Actor, proposal: CourseEditProposal, *, action: str,
                       note: str = "") -> CourseEditProposal:
    proposal = CourseEditProposal.objects.select_for_update().get(pk=proposal.pk)
    _ensure_reviewable(actor, status=proposal.status, action=action, note=note)
    course = proposal.course
    if action == "approve":
        _apply_course_edit(course, proposal.proposed_data)
    proposal.status = (ReviewStatus.APPROVED if action == "approve"
                       else ReviewStatus.CHANGES_REQUESTED)
    proposal.reviewed_by = actor.user
    proposal.reviewed_at = timezone.now()
    proposal.review_note = note
    proposal.save()
    record_audit(
        entity_type=AuditEntityType.COURSE,
        actor_user=actor.user,
        event_type="course_edit_approved" if action == "approve"
        else "course_edit_changes_requested",
        course=course,
        before=proposal.previous_data,
        after={"proposal": str(proposal.pk), "changes": proposal.proposed_data,
               "proposed_by": proposal.proposed_by_id, **({"note": note} if note else {})},
    )
    if action == "request_changes":
        post_communication(actor, course=course, reason_for="course_edit_changes_requested",
                           body=f"CSI Head requested changes to the course details: {note}")
    return proposal


def _create_version(actor: Actor, *, course: Course, rollout: CourseRollout | None, siblings,
                    artifact_url: str, artifact_file, notes: str,
                    review_status: str = ReviewStatus.APPROVED) -> CourseVersion:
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
        review_status=review_status,
    )
    ArtifactStorageService.attach(version, file_field="artifact_file",
                                  uploaded_file=artifact_file,
                                  name_field="artifact_original_name")
    version.save()
    return version


def _apply_base_to_first_reviews(actor: Actor, version: CourseVersion) -> None:
    """#9 & #42: Rollouts already raised keep their pinned version when a new base is approved.

    Coordinators see a 'Base vN available — switch?' prompt and opt in via
    switch_rollout_to_latest_base.
    """
    return None


@transaction.atomic
def switch_rollout_to_latest_base(actor: Actor, rollout: CourseRollout) -> CourseRollout:
    """Explicitly switch an in-progress rollout to the course's latest approved base (#9, #42)."""
    policy.require(actor, Permission.MANAGE_COURSES)
    rollout = CourseRollout.objects.select_for_update().get(pk=rollout.pk)
    if rollout.status not in CSI_EDITABLE_STATUSES:
        raise DomainError(
            "You can switch to a newer base version only while the rollout is with CSI.",
            code="rollout_not_editable",
        )
    latest = approved_base_versions(rollout.course).first()
    if latest is None or latest.pk == rollout.base_version_id:
        raise DomainError("This rollout is already on the latest approved base version.",
                          code="already_latest_base")
    previous = rollout.current_version.label
    rollout.base_version = latest
    rollout.current_version = latest
    rollout.save(update_fields=["base_version", "current_version", "updated_at"])
    record_audit(
        entity_type=AuditEntityType.COURSE_VERSION,
        actor_user=actor.user,
        event_type="base_version_applied",
        rollout=rollout,
        before={"current_version": previous},
        after={"current_version": latest.label},
    )
    return rollout


@transaction.atomic
def upload_base_version(actor: Actor, course: Course, *, artifact_url: str = "",
                        artifact_file=None, notes: str = "",
                        ask_csi_head: bool = False) -> CourseVersion:
    """Add the next base version (v1, v2, …).

    It becomes the course's current base at once, unless a coordinator asks the CSI Head to
    approve it first.
    """
    policy.require(actor, Permission.MANAGE_COURSES)
    course = Course.objects.select_for_update().get(pk=course.pk)
    approved = actor.can(Permission.APPROVE_OUTGOING) or not ask_csi_head
    pending = CourseVersion.objects.filter(course=course, rollout__isnull=True,
                                           review_status=ReviewStatus.AWAITING_CSI_HEAD)
    for older in pending:
        older.review_status = ReviewStatus.SUPERSEDED
        older.save(update_fields=["review_status", "updated_at"])
    version = _create_version(
        actor, course=course, rollout=None,
        siblings=CourseVersion.objects.filter(course=course, rollout__isnull=True),
        artifact_url=artifact_url, artifact_file=artifact_file, notes=notes,
        review_status=ReviewStatus.APPROVED if approved else ReviewStatus.AWAITING_CSI_HEAD,
    )
    record_audit(
        entity_type=AuditEntityType.COURSE_VERSION,
        actor_user=actor.user,
        event_type="base_version_uploaded" if approved else "base_version_submitted",
        course=course,
        after={"course": course.code, "version": version.label, "notes": notes,
               "review_status": version.review_status, "proposed_by": actor.user.pk},
    )
    if approved:
        _apply_base_to_first_reviews(actor, version)
    return version


@transaction.atomic
def review_base_version(actor: Actor, version: CourseVersion, *, action: str,
                        note: str = "") -> CourseVersion:
    version = CourseVersion.objects.select_for_update().get(pk=version.pk)
    if not version.is_base:
        raise DomainError("Only base versions are reviewed here.")
    _ensure_reviewable(actor, status=version.review_status, action=action, note=note)
    version.review_status = (ReviewStatus.APPROVED if action == "approve"
                             else ReviewStatus.CHANGES_REQUESTED)
    version.reviewed_by = actor.user
    version.reviewed_at = timezone.now()
    version.review_note = note
    version.save(update_fields=["review_status", "reviewed_by", "reviewed_at", "review_note",
                                "updated_at"])
    record_audit(
        entity_type=AuditEntityType.COURSE_VERSION,
        actor_user=actor.user,
        event_type="base_version_approved" if action == "approve"
        else "base_version_changes_requested",
        course=version.course,
        after={"version": version.label, "notes": version.notes,
               "proposed_by": version.created_by_id, **({"note": note} if note else {})},
    )
    if action == "approve":
        _apply_base_to_first_reviews(actor, version)
    else:
        post_communication(
            actor, course=version.course, reason_for="base_version_changes_requested",
            body=f"CSI Head requested changes on Base {version.label}: {note}",
        )
    return version


@transaction.atomic
def upload_rollout_version(actor: Actor, rollout: CourseRollout, *, artifact_url: str = "",
                           artifact_file=None, notes: str = "") -> CourseVersion:
    """Add the university's next version; it reaches them when CSI sends the revision."""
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
        after={"current_version": version.label, "notes": notes},
    )
    return version
