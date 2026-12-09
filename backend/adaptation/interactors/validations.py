from django.db import transaction

from adaptation.constants.enums import AuditEntityType, Role, RolloutStatus, ValidationOutcome
from adaptation.domain import access_policy as policy
from adaptation.domain.access_policy import Actor
from adaptation.domain.audit import record_audit
from adaptation.exceptions import DomainError
from adaptation.interactors.rollouts import transition_rollout
from adaptation.models import Campus, CourseRollout, ValidationFeedback

OUTCOME_ACTIONS = {
    ValidationOutcome.APPROVED: "validator_approve",
    ValidationOutcome.CHANGES_NEEDED: "validator_changes_needed",
    ValidationOutcome.CONFLICT_WITH_APPROVAL: "validator_conflict",
}


@transaction.atomic
def submit_validation(
    actor: Actor,
    rollout: CourseRollout,
    *,
    outcome: str,
    notes: str = "",
    is_non_syllabus_fix: bool = False,
    campus: Campus | None = None,
) -> ValidationFeedback:
    policy.ensure_can_submit_validation(actor)
    policy.ensure_university_access(actor, rollout.university_id)
    rollout = CourseRollout.objects.select_for_update().get(pk=rollout.pk)
    if rollout.status != RolloutStatus.INSTRUCTOR_VALIDATION:
        raise DomainError("This rollout is not awaiting instructor validation.")
    if outcome != ValidationOutcome.APPROVED and not notes.strip():
        raise DomainError("Explain what needs to change or what conflicts with the approval.",
                          code="reason_required")
    if actor.role == Role.INSTRUCTOR_VALIDATOR and actor.campus_id:
        campus = Campus.objects.get(pk=actor.campus_id)
    if campus is not None and campus.university_id != rollout.university_id:
        raise DomainError("The campus belongs to a different university.")

    feedback = ValidationFeedback.objects.create(
        rollout=rollout,
        campus=campus,
        course_version=rollout.active_version,
        validator=actor.user,
        outcome=outcome,
        is_non_syllabus_fix=is_non_syllabus_fix,
        notes=notes,
    )
    record_audit(
        entity_type=AuditEntityType.VALIDATION,
        actor_user=actor.user,
        event_type="validation_submitted",
        rollout=rollout,
        after={
            "outcome": outcome,
            "campus": campus.code if campus else "",
            "course_version": rollout.active_version.version_label,
            "is_non_syllabus_fix": is_non_syllabus_fix,
        },
    )
    transition_rollout(
        actor,
        rollout,
        action=OUTCOME_ACTIONS[outcome],
        reason=notes,
        context={"feedback": feedback},
    )
    return feedback
