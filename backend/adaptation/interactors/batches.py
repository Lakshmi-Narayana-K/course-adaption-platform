"""Intake batches, curriculum maps, semester close, and legacy rollout migration (#33–#41)."""

from django.db import transaction
from django.utils import timezone

from adaptation.constants.enums import AuditEntityType, RolloutStatus
from adaptation.constants.permissions import Permission
from adaptation.domain import access_policy as policy
from adaptation.domain.access_policy import Actor
from adaptation.domain.audit import record_audit
from adaptation.exceptions import DomainError
from adaptation.models import (
    Batch,
    BatchCurriculumCourse,
    Course,
    CourseRollout,
    Program,
    University,
)


@transaction.atomic
def create_batch(actor: Actor, *, program: Program, data: dict) -> Batch:
    policy.require(actor, Permission.MANAGE_BATCHES)
    name = (data.get("name") or "").strip()
    if not name:
        raise DomainError("Batch name is required.", code="name_required")
    if Batch.objects.filter(program=program, name__iexact=name).exists():
        raise DomainError(f"A batch named '{name}' already exists.", code="duplicate_batch")
    total_semesters = int(data.get("total_semesters") or 8)
    current_semester = int(data.get("current_semester_number") or 1)
    if current_semester < 1 or current_semester > total_semesters:
        raise DomainError("Current semester must be between 1 and total semesters.",
                          code="invalid_semester")
    batch = Batch.objects.create(
        program=program,
        name=name,
        intake_year=data.get("intake_year"),
        intake_label=(data.get("intake_label") or "").strip(),
        start_date=data["start_date"],
        total_semesters=total_semesters,
        current_semester_number=current_semester,
    )
    university_ids = data.get("university_ids") or []
    if university_ids:
        universities = list(University.objects.filter(program=program, pk__in=university_ids))
        batch.universities.set(universities)
    record_audit(
        entity_type=AuditEntityType.BATCH,
        actor_user=actor.user,
        event_type="batch_created",
        after={"batch": batch.display_name, "current_semester": batch.current_semester_number},
    )
    return batch


@transaction.atomic
def update_batch(actor: Actor, batch: Batch, data: dict) -> Batch:
    policy.require(actor, Permission.MANAGE_BATCHES)
    for field in ("name", "intake_year", "intake_label", "start_date",
                  "total_semesters", "current_semester_number", "is_active"):
        if field in data:
            setattr(batch, field, data[field])
    if batch.current_semester_number < 1 or batch.current_semester_number > batch.total_semesters:
        raise DomainError("Current semester must be between 1 and total semesters.",
                          code="invalid_semester")
    batch.save()
    if "university_ids" in data:
        universities = list(
            University.objects.filter(program=batch.program, pk__in=data["university_ids"])
        )
        batch.universities.set(universities)
    record_audit(
        entity_type=AuditEntityType.BATCH,
        actor_user=actor.user,
        event_type="batch_updated",
        after={"batch": batch.display_name, "current_semester": batch.current_semester_number},
    )
    return batch


@transaction.atomic
def set_batch_curriculum(
    actor: Actor, batch: Batch, *, semester_number: int, course_ids: list
) -> list[BatchCurriculumCourse]:
    """Replace the curriculum course list for one (batch, semester_number) (#38)."""
    policy.require(actor, Permission.MANAGE_BATCHES)
    if semester_number < 1 or semester_number > batch.total_semesters:
        raise DomainError("Semester number is out of range for this batch.",
                          code="invalid_semester")
    courses = list(
        Course.objects.filter(program=batch.program, pk__in=course_ids, archived_at__isnull=True)
    )
    BatchCurriculumCourse.objects.filter(batch=batch, semester_number=semester_number).delete()
    created = [
        BatchCurriculumCourse.objects.create(
            batch=batch, semester_number=semester_number, course=course,
        )
        for course in courses
    ]
    record_audit(
        entity_type=AuditEntityType.BATCH,
        actor_user=actor.user,
        event_type="batch_curriculum_updated",
        after={
            "batch": batch.display_name,
            "semester_number": semester_number,
            "courses": [c.code for c in courses],
        },
    )
    return created


@transaction.atomic
def close_batch_semester(actor: Actor, batch: Batch) -> dict:
    """Close the batch's current semester: mark live rollouts Completed and advance semester (#41)."""
    policy.require(actor, Permission.MANAGE_BATCHES)
    batch = Batch.objects.select_for_update().get(pk=batch.pk)
    closing_semester = batch.current_semester_number
    now = timezone.now()
    live_rollouts = list(
        CourseRollout.objects.select_for_update().filter(
            batch=batch,
            semester_number=closing_semester,
            status=RolloutStatus.LIVE,
            archived_at__isnull=True,
        )
    )
    for rollout in live_rollouts:
        rollout.status = RolloutStatus.COMPLETED
        rollout.completed_at = now
        rollout.status_changed_at = now
        rollout.save(update_fields=["status", "completed_at", "status_changed_at", "updated_at"])
        record_audit(
            entity_type=AuditEntityType.ROLLOUT,
            actor_user=actor.user,
            event_type="semester_completed",
            rollout=rollout,
            from_status=RolloutStatus.LIVE,
            to_status=RolloutStatus.COMPLETED,
            after={"batch": batch.display_name, "semester_number": closing_semester},
        )
    if batch.current_semester_number < batch.total_semesters:
        batch.current_semester_number += 1
        batch.save(update_fields=["current_semester_number", "updated_at"])
    record_audit(
        entity_type=AuditEntityType.BATCH,
        actor_user=actor.user,
        event_type="batch_semester_closed",
        after={
            "batch": batch.display_name,
            "closed_semester": closing_semester,
            "next_semester": batch.current_semester_number,
            "completed_rollouts": len(live_rollouts),
        },
    )
    return {
        "closed_semester": closing_semester,
        "current_semester_number": batch.current_semester_number,
        "completed_rollouts": len(live_rollouts),
    }


@transaction.atomic
def map_rollout_to_batch(
    actor: Actor, rollout: CourseRollout, *, batch: Batch, semester_number: int
) -> CourseRollout:
    """Assign a legacy term-scoped rollout to its batch and semester (#37)."""
    policy.require(actor, Permission.MANAGE_BATCHES)
    if semester_number < 1 or semester_number > batch.total_semesters:
        raise DomainError("Semester number is out of range for this batch.",
                          code="invalid_semester")
    if CourseRollout.objects.filter(
        university=rollout.university,
        batch=batch,
        semester_number=semester_number,
        course=rollout.course,
    ).exclude(pk=rollout.pk).exists():
        raise DomainError(
            f"{rollout.course.code} is already mapped for {rollout.university.code} in "
            f"{batch.name} · Sem {semester_number}.",
            code="duplicate_rollout",
        )
    rollout.batch = batch
    rollout.semester_number = semester_number
    rollout.save(update_fields=["batch", "semester_number", "updated_at"])
    record_audit(
        entity_type=AuditEntityType.ROLLOUT,
        actor_user=actor.user,
        event_type="rollout_batch_mapped",
        rollout=rollout,
        after={"batch": batch.display_name, "semester_number": semester_number},
    )
    return rollout
