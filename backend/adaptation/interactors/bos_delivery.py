"""University requirements, rollout deviations, and post-live delivery feedback."""

from django.db import transaction
from django.utils import timezone

from adaptation.constants.enums import AuditEntityType, Role, RolloutStatus
from adaptation.constants.permissions import Permission, has_permission
from adaptation.domain import access_policy as policy
from adaptation.domain.access_policy import Actor
from adaptation.domain.audit import record_audit, snapshot
from adaptation.exceptions import DomainError
from adaptation.models import CourseRollout, DeliveryFeedback, RolloutDeviation, University, UniversityRequirement


@transaction.atomic
def list_requirements(actor: Actor, university: University) -> list[UniversityRequirement]:
    policy.ensure_university_access(actor, university.id)
    return list(
        UniversityRequirement.objects.filter(university=university, is_active=True)
        .select_related("recorded_by")
    )


@transaction.atomic
def create_requirement(
    actor: Actor,
    university: University,
    *,
    category: str,
    title: str,
    body: str,
) -> UniversityRequirement:
    policy.ensure_university_access(actor, university.id)
    policy.require(actor, Permission.MANAGE_UNIVERSITY_REQUIREMENTS)
    req = UniversityRequirement.objects.create(
        university=university,
        category=category,
        title=title.strip(),
        body=body.strip(),
        recorded_by=actor.user,
    )
    record_audit(
        entity_type=AuditEntityType.ROLLOUT,
        actor_user=actor.user,
        event_type="university_requirement_created",
        after={"university": university.code, "title": title},
    )
    return req


@transaction.atomic
def add_deviation(
    actor: Actor,
    rollout: CourseRollout,
    *,
    category: str,
    summary: str,
    differs_from_base: str,
    bos_reason: str = "",
) -> RolloutDeviation:
    policy.require(actor, Permission.RECORD_DEVIATIONS)
    policy.ensure_university_access(actor, rollout.university_id)
    deviation = RolloutDeviation.objects.create(
        rollout=rollout,
        category=category,
        summary=summary.strip(),
        differs_from_base=differs_from_base.strip(),
        bos_reason=bos_reason.strip(),
        recorded_by=actor.user,
    )
    record_audit(
        entity_type=AuditEntityType.ROLLOUT,
        actor_user=actor.user,
        event_type="deviation_recorded",
        rollout=rollout,
        after={"category": category, "summary": summary},
    )
    return deviation


@transaction.atomic
def log_delivery_feedback(
    actor: Actor,
    rollout: CourseRollout,
    *,
    channel: str,
    body: str,
    zoho_ticket_url: str = "",
) -> DeliveryFeedback:
    policy.require(actor, Permission.LOG_DELIVERY_FEEDBACK)
    if actor.role == Role.INSTRUCTOR_OPS:
        assigned = actor.user.profile.assigned_universities.filter(pk=rollout.university_id).exists()
        if not assigned:
            raise DomainError("This rollout is outside your assigned universities.")
    if rollout.status != RolloutStatus.LIVE:
        raise DomainError("Delivery feedback applies to Live rollouts.")
    feedback = DeliveryFeedback.objects.create(
        rollout=rollout,
        channel=channel,
        body=body.strip(),
        zoho_ticket_url=zoho_ticket_url.strip(),
        reported_by=actor.user,
    )
    record_audit(
        entity_type=AuditEntityType.ROLLOUT,
        actor_user=actor.user,
        event_type="delivery_feedback_logged",
        rollout=rollout,
        after={"channel": channel},
    )
    return feedback


@transaction.atomic
def update_deviation(
    actor: Actor,
    deviation: RolloutDeviation,
    *,
    category: str | None = None,
    summary: str | None = None,
    differs_from_base: str | None = None,
    bos_reason: str | None = None,
) -> RolloutDeviation:
    policy.require(actor, Permission.RECORD_DEVIATIONS)
    rollout = deviation.rollout
    policy.ensure_university_access(actor, rollout.university_id)
    if deviation.recorded_by_id != actor.user.pk and not has_permission(actor.role, Permission.APPROVE_OUTGOING):
        raise DomainError("Only the person who recorded this deviation (or the CSI Head) can change it.")
    updates: dict = {}
    if category is not None:
        updates["category"] = category
    if summary is not None:
        updates["summary"] = summary.strip()
    if differs_from_base is not None:
        updates["differs_from_base"] = differs_from_base.strip()
    if bos_reason is not None:
        updates["bos_reason"] = bos_reason.strip()
    if updates:
        for key, value in updates.items():
            setattr(deviation, key, value)
        deviation.save(update_fields=[*updates.keys(), "updated_at"])
    record_audit(
        entity_type=AuditEntityType.ROLLOUT,
        actor_user=actor.user,
        event_type="deviation_updated",
        rollout=rollout,
        after={"summary": deviation.summary},
    )
    return deviation


@transaction.atomic
def delete_deviation(actor: Actor, deviation: RolloutDeviation) -> None:
    policy.require(actor, Permission.RECORD_DEVIATIONS)
    rollout = deviation.rollout
    policy.ensure_university_access(actor, rollout.university_id)
    if deviation.recorded_by_id != actor.user.pk and not has_permission(actor.role, Permission.APPROVE_OUTGOING):
        raise DomainError("Only the person who recorded this deviation (or the CSI Head) can delete it.")
    summary = deviation.summary
    deviation.delete()
    record_audit(
        entity_type=AuditEntityType.ROLLOUT,
        actor_user=actor.user,
        event_type="deviation_deleted",
        rollout=rollout,
        after={"summary": summary},
    )


@transaction.atomic
def update_delivery_feedback(
    actor: Actor,
    feedback: DeliveryFeedback,
    *,
    status: str | None = None,
    owner_id: int | None = None,
    clear_owner: bool = False,
) -> DeliveryFeedback:
    policy.require(actor, Permission.VIEW_INTERNAL)
    if actor.role == Role.INSTRUCTOR_OPS:
        raise DomainError("Instructor Ops cannot triage feedback from here.")
    updates: list[str] = []
    if status is not None:
        feedback.status = status
        updates.append("status")
    if clear_owner:
        feedback.owner = None
        updates.append("owner")
    elif owner_id is not None:
        from django.contrib.auth import get_user_model

        User = get_user_model()
        owner = User.objects.filter(pk=owner_id, is_active=True).first()
        if owner is None:
            raise DomainError("Choose an active portal user as owner.")
        feedback.owner = owner
        updates.append("owner")
    if updates:
        feedback.save(update_fields=[*updates, "updated_at"])
    feedback.refresh_from_db()
    record_audit(
        entity_type=AuditEntityType.ROLLOUT,
        actor_user=actor.user,
        event_type="delivery_feedback_updated",
        rollout=feedback.rollout,
        after={"status": feedback.status, "owner": feedback.owner_id},
    )
    return feedback