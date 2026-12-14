"""University requirements, rollout deviations, and post-live delivery feedback."""

from django.db import transaction
from django.utils import timezone

from adaptation.constants.enums import AuditEntityType, Role, RolloutStatus
from adaptation.constants.permissions import Permission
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