from django.db import transaction
from django.utils import timezone

from adaptation.constants.enums import AuditEntityType, RolloutStatus
from adaptation.constants.permissions import Permission
from adaptation.domain import access_policy as policy
from adaptation.domain.access_policy import Actor
from adaptation.domain.audit import record_audit, snapshot
from adaptation.domain.state_machine import rollout_state_machine
from adaptation.exceptions import DomainError
from adaptation.interactors.common import edit_sla_snapshot, edits_due_at, seconds_since
from adaptation.interactors.communications import post_communication
from adaptation.interactors.courses import approved_base_versions
from adaptation.models import Course, CourseRollout, Term, University

APPROVAL_FIELDS = ("approved_by", "approved_at", "approval_note", "approval_on_behalf_of")

# A reason given with these actions is also posted to the rollout's timeline.
REASON_PREFIXES = {
    "request_changes": "CSI Head requested changes: ",
    "request_edits": "Requested edits: ",
}


@transaction.atomic
def raise_for_approval(
    actor: Actor,
    *,
    course: Course,
    term: Term,
    universities: list[University],
    coordinator=None,
) -> list[CourseRollout]:
    """Create one rollout per university from the course's latest approved base version.

    A coordinator's rollouts wait for the CSI Head; the Head's own go straight to the university.
    """
    policy.require(actor, Permission.MANAGE_COURSES)
    base_version = approved_base_versions(course).first()
    if base_version is None:
        raise DomainError("The course needs a base version approved by the CSI Head before it "
                          "can be shared.", code="no_approved_base")
    if term.program_id != course.program_id:
        raise DomainError("The semester belongs to a different program than the course.")
    if not universities:
        raise DomainError("Select at least one university.")

    now = timezone.now()
    sends_directly = actor.can(Permission.APPROVE_OUTGOING)
    status = (RolloutStatus.AWAITING_UNIVERSITY_REVIEW if sends_directly
              else RolloutStatus.AWAITING_CSI_HEAD)
    created: list[CourseRollout] = []
    for university in universities:
        if university.program_id != course.program_id:
            raise DomainError(f"{university.code} belongs to a different program.")
        if CourseRollout.objects.filter(university=university, course=course, term=term).exists():
            raise DomainError(
                f"{course.code} is already raised for {university.code} in {term.code}."
            )
        rollout = CourseRollout.objects.create(
            university=university, course=course, term=term,
            coordinator=coordinator or university.default_coordinator or actor.user,
            base_version=base_version, current_version=base_version,
            released_version=base_version if sends_directly else None,
            status=status, status_changed_at=now,
            raised_by=actor.user, raised_at=now,
            sent_to_university_at=now if sends_directly else None,
        )
        record_audit(
            entity_type=AuditEntityType.ROLLOUT,
            actor_user=actor.user,
            event_type="sent_to_university" if sends_directly else "raised_for_approval",
            rollout=rollout,
            to_status=status,
            after={"version": base_version.label, "term": term.code},
        )
        created.append(rollout)
    return created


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


def _release_to_university(rollout: CourseRollout, now) -> dict:
    """Bookkeeping when a version reaches the university; returns extra audit data."""
    extra = {"released_version": rollout.current_version.label}
    rollout.released_version = rollout.current_version
    rollout.sent_to_university_at = rollout.sent_to_university_at or now
    snapshot_ = edit_sla_snapshot(rollout)
    if snapshot_ is not None:
        extra["edit_sla_met"] = snapshot_.remaining_seconds >= 0
        rollout.edits_requested_at = None
        rollout.edits_due_at = None
    return extra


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
        entity=rollout, action=action, role=actor.role, reason=note
    )
    now = timezone.now()
    to_status = rollout_state_machine.target(transition, actor.role)
    extra = {"note": note} if note else {}
    if to_status == RolloutStatus.AWAITING_UNIVERSITY_REVIEW:
        extra.update(_release_to_university(rollout, now))
    if action in REASON_PREFIXES:
        reviewed = (rollout.released_version if action == "request_edits"
                    else rollout.current_version)
        extra["version"] = f"Base {reviewed.label}" if reviewed.is_base else reviewed.label
    if action == "request_edits":
        rollout.edits_requested_at = now
        rollout.edits_due_at = edits_due_at(now)
    if action == "approve":
        rollout.approved_by = actor.user
        rollout.approved_at = now
        rollout.approval_note = note
        rollout.approval_on_behalf_of = on_behalf_of
    if action == "hand_over_to_content":
        rollout.handed_to_content_at = now
    if action == "go_live":
        rollout.live_at = now
    rollout = _move(rollout, to_status=to_status, actor_user=actor.user,
                    event_type=f"status_changed:{action}", on_behalf_of=on_behalf_of,
                    extra_after=extra)
    if action in REASON_PREFIXES:
        post_communication(actor, rollout=rollout, body=f"{REASON_PREFIXES[action]}{note}",
                           on_behalf_of=on_behalf_of, reason_for=action)
    return rollout


@transaction.atomic
def bulk_transition(actor: Actor, rollouts: list[CourseRollout], *, action: str,
                    note: str = "") -> list[CourseRollout]:
    """The CSI Head approving or returning a whole course's rollouts in one go."""
    if not rollouts:
        raise DomainError("Select at least one rollout.")
    return [transition_rollout(actor, rollout, action=action, note=note) for rollout in rollouts]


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
