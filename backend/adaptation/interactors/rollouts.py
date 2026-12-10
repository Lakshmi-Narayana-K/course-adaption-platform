from django.db import transaction
from django.utils import timezone

from adaptation.constants.enums import TERMINAL_REQUEST_STATUSES, AuditEntityType, RolloutStatus
from adaptation.constants.permissions import Permission
from adaptation.constants.workflows import ROLLOUT_REOPENABLE_STATUSES
from adaptation.domain import access_policy as policy
from adaptation.domain.access_policy import Actor
from adaptation.domain.audit import record_audit, snapshot
from adaptation.domain.state_machine import rollout_state_machine
from adaptation.exceptions import DomainError, TransitionGuardError
from adaptation.interactors.common import seconds_since
from adaptation.models import Course, CourseRollout, Term, University

APPROVAL_FIELDS = ("approved_by", "approved_at", "approval_note", "approval_on_behalf_of")


def open_change_request_count(rollout: CourseRollout) -> int:
    return rollout.change_requests.exclude(status__in=TERMINAL_REQUEST_STATUSES).count()


def _guard_no_open_requests(rollout: CourseRollout) -> None:
    if open_change_request_count(rollout):
        raise TransitionGuardError(
            "Resolve or reject every open change request before approving."
        )


ROLLOUT_GUARDS = {"no_open_requests": _guard_no_open_requests}


@transaction.atomic
def share_course(
    actor: Actor,
    *,
    course: Course,
    term: Term,
    universities: list[University],
    coordinator=None,
) -> list[CourseRollout]:
    """Share the course's latest base version with each university for a term."""
    policy.require(actor, Permission.MANAGE_COURSES)
    base_version = (
        course.versions.filter(rollout__isnull=True).order_by("-version_number").first()
    )
    if base_version is None:
        raise DomainError("Upload a base version of the course before sharing it.")
    if term.program_id != course.program_id:
        raise DomainError("The term belongs to a different program than the course.")
    if not universities:
        raise DomainError("Select at least one university.")

    now = timezone.now()
    approved = actor.can(Permission.APPROVE_OUTGOING)
    status = RolloutStatus.SHARED if approved else RolloutStatus.PENDING_APPROVAL
    created: list[CourseRollout] = []
    for university in universities:
        if university.program_id != course.program_id:
            raise DomainError(f"{university.code} belongs to a different program.")
        rollout = _resubmittable_rollout(course=course, term=term, university=university)
        from_status = rollout.status if rollout else ""
        if rollout is None:
            rollout = CourseRollout(university=university, course=course, term=term,
                                    current_version=base_version)
        elif not rollout.versions.exists():
            rollout.current_version = base_version
        rollout.coordinator = coordinator or university.default_coordinator or actor.user
        rollout.base_version = base_version
        rollout.status = status
        rollout.status_changed_at = now
        rollout.shared_by = actor.user
        rollout.shared_at = now
        rollout.save()
        record_audit(
            entity_type=AuditEntityType.ROLLOUT,
            actor_user=actor.user,
            event_type="shared" if approved else "share_requested",
            rollout=rollout,
            from_status=from_status,
            to_status=status,
            after={"version": base_version.label, "term": term.code},
        )
        created.append(rollout)
    return created


def _resubmittable_rollout(*, course: Course, term: Term,
                           university: University) -> CourseRollout | None:
    """A share the CSI Head sent back may be submitted again; any other existing one blocks."""
    existing = CourseRollout.objects.filter(university=university, course=course,
                                            term=term).first()
    if existing is None or existing.status == RolloutStatus.SENT_BACK:
        return existing
    raise DomainError(f"{course.code} is already shared with {university.code} for {term.code}.")


def _move(rollout: CourseRollout, *, to_status: str, actor_user, event_type: str,
          on_behalf_of: str = "", extra_after: dict | None = None) -> CourseRollout:
    from_status = rollout.status
    duration = seconds_since(rollout.status_changed_at)
    before = snapshot(rollout, ["status", *APPROVAL_FIELDS])
    rollout.status = to_status
    rollout.status_changed_at = timezone.now()
    rollout.save()
    record_audit(
        entity_type=AuditEntityType.ROLLOUT,
        actor_user=actor_user,
        event_type=event_type,
        rollout=rollout,
        on_behalf_of=on_behalf_of,
        from_status=from_status,
        to_status=to_status,
        before=before,
        after={**snapshot(rollout, ["status", *APPROVAL_FIELDS]), **(extra_after or {})},
        duration_in_previous_status_sec=duration,
    )
    return rollout


@transaction.atomic
def transition_rollout(
    actor: Actor,
    rollout: CourseRollout,
    *,
    action: str,
    note: str = "",
    on_behalf_of: str = "",
) -> CourseRollout:
    rollout = CourseRollout.objects.select_for_update().get(pk=rollout.pk)
    policy.ensure_university_access(actor, rollout.university_id)
    policy.ensure_on_behalf_of_allowed(actor, on_behalf_of)
    transition = rollout_state_machine.validate(
        entity=rollout, action=action, role=actor.role, reason=note, guards=ROLLOUT_GUARDS
    )
    now = timezone.now()
    to_status = rollout_state_machine.target(transition, actor.role)
    if to_status == RolloutStatus.SHARED:
        rollout.shared_at = now
    if action == "approve":
        rollout.approved_by = actor.user
        rollout.approved_at = now
        rollout.approval_note = note
        rollout.approval_on_behalf_of = on_behalf_of
    if action == "go_live":
        rollout.live_at = now
    return _move(rollout, to_status=to_status, actor_user=actor.user,
                 event_type=f"status_changed:{action}", on_behalf_of=on_behalf_of,
                 extra_after={"note": note} if note else None)


def reopen_for_review(rollout: CourseRollout, actor_user, *, cause: str) -> CourseRollout:
    """System move back to In Review when a request is raised or an approved version is replaced."""
    rollout = CourseRollout.objects.select_for_update().get(pk=rollout.pk)
    if rollout.status == RolloutStatus.IN_REVIEW:
        return rollout
    if rollout.status not in ROLLOUT_REOPENABLE_STATUSES:
        raise DomainError(
            f"This rollout is '{rollout.get_status_display()}', so it can't be changed now.",
            code="rollout_live",
        )
    rollout.approved_by = None
    rollout.approved_at = None
    rollout.approval_note = ""
    rollout.approval_on_behalf_of = ""
    return _move(rollout, to_status=RolloutStatus.IN_REVIEW, actor_user=actor_user,
                 event_type="status_changed:reopened", extra_after={"cause": cause})


@transaction.atomic
def update_rollout(actor: Actor, rollout: CourseRollout, data: dict) -> CourseRollout:
    policy.require(actor, Permission.MANAGE_ROLLOUTS)
    if "coordinator" not in data:
        return rollout
    before = snapshot(rollout, ["coordinator"])
    rollout.coordinator = data["coordinator"]
    rollout.save()
    record_audit(
        entity_type=AuditEntityType.ROLLOUT,
        actor_user=actor.user,
        event_type="rollout_updated",
        rollout=rollout,
        before=before,
        after=snapshot(rollout, ["coordinator"]),
    )
    return rollout
