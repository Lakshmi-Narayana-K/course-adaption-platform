from decimal import Decimal

from django.conf import settings
from django.db import transaction
from django.db.models import IntegerField, Max
from django.db.models.functions import Cast, Substr
from django.utils import timezone

from adaptation.constants.enums import (
    TERMINAL_REQUEST_STATUSES,
    AuditEntityType,
    ChangeRequestStatus,
    Priority,
    PublishStatus,
    RequestSource,
    RequestType,
    Role,
    TeamCode,
)
from adaptation.domain import access_policy as policy
from adaptation.domain.access_policy import Actor
from adaptation.domain.audit import record_audit, snapshot
from adaptation.domain.sla import add_working_days, apply_pause_bookkeeping
from adaptation.domain.state_machine import change_request_state_machine
from adaptation.exceptions import DomainError, PermissionDeniedError, TransitionGuardError
from adaptation.interactors.common import holidays, seconds_since
from adaptation.interactors.rollouts import ensure_rollout_in_review
from adaptation.models import ChangeRequest, CourseRollout, CourseVersion, Team
from adaptation.notifications import recipients
from adaptation.notifications.dispatcher import notify

REFERENCE_PREFIX = "CR-"
HOURS_TOLERANCE = Decimal("0.01")
DEFAULT_INVOLVED_TEAMS = (TeamCode.CSI_INFRA, TeamCode.CONTENT)
ASSIGNMENT_FIELDS = ("owner", "assigned_content", "priority", "due_date",
                     "target_module_or_topic")


def _next_reference_code() -> str:
    highest = ChangeRequest.objects.aggregate(
        highest=Max(Cast(Substr("reference_code", len(REFERENCE_PREFIX) + 1),
                         output_field=IntegerField()))
    )["highest"]
    return f"{REFERENCE_PREFIX}{(highest or 0) + 1:04d}"


def validate_slot_fields(
    *, request_type: str, current_hours, proposed_hours, proposed_classroom_hours,
    proposed_self_learning_hours,
) -> None:
    if request_type != RequestType.SLOT_FEASIBILITY:
        return
    if current_hours is None or proposed_hours is None:
        raise DomainError(
            "Slot feasibility requests need current hours and proposed hours.",
            code="slot_hours_required",
        )
    for value in (current_hours, proposed_hours, proposed_classroom_hours,
                  proposed_self_learning_hours):
        if value is not None and Decimal(value) < 0:
            raise DomainError("Hours cannot be negative.", code="invalid_hours")
    if proposed_classroom_hours is not None and proposed_self_learning_hours is not None:
        split_total = Decimal(proposed_classroom_hours) + Decimal(proposed_self_learning_hours)
        if abs(split_total - Decimal(proposed_hours)) > HOURS_TOLERANCE:
            raise DomainError(
                "Classroom hours plus self-learning hours must equal the proposed hours.",
                code="slot_split_mismatch",
            )


@transaction.atomic
def create_change_request(
    actor: Actor,
    *,
    rollout: CourseRollout,
    request_type: str,
    description: str,
    target_module_or_topic: str = "",
    source: str | None = None,
    priority: str = Priority.MEDIUM,
    current_hours=None,
    proposed_hours=None,
    proposed_classroom_hours=None,
    proposed_self_learning_hours=None,
    owner=None,
    assigned_content=None,
    involved_teams: list[Team] | None = None,
    due_date=None,
    on_behalf_of: str = "",
) -> ChangeRequest:
    policy.ensure_can_create_change_request(actor)
    policy.ensure_university_access(actor, rollout.university_id)
    policy.ensure_on_behalf_of_allowed(actor, on_behalf_of)
    if not (description or "").strip():
        raise DomainError("Describe the requested change.", code="description_required")
    validate_slot_fields(
        request_type=request_type,
        current_hours=current_hours,
        proposed_hours=proposed_hours,
        proposed_classroom_hours=proposed_classroom_hours,
        proposed_self_learning_hours=proposed_self_learning_hours,
    )
    if actor.role == Role.UNIVERSITY_USER:
        source = RequestSource.UNIVERSITY
        owner = assigned_content = None
        involved_teams = None
    source = source or RequestSource.CSI

    ensure_rollout_in_review(rollout, actor.user)
    rollout.refresh_from_db()

    now = timezone.now()
    working_days = settings.SLA_DEFAULT_WORKING_DAYS
    change_request = ChangeRequest.objects.create(
        reference_code=_next_reference_code(),
        rollout=rollout,
        university=rollout.university,
        course=rollout.course,
        term=rollout.term,
        request_type=request_type,
        target_module_or_topic=target_module_or_topic,
        description=description,
        current_hours=current_hours,
        proposed_hours=proposed_hours,
        proposed_classroom_hours=proposed_classroom_hours,
        proposed_self_learning_hours=proposed_self_learning_hours,
        source=source,
        status=ChangeRequestStatus.LOGGED,
        status_changed_at=now,
        owner=owner or rollout.coordinator or rollout.university.default_coordinator,
        assigned_content=assigned_content,
        created_by=actor.user,
        on_behalf_of=on_behalf_of,
        priority=priority,
        sla_working_days=working_days,
        sla_due_at=add_working_days(now, working_days, holidays()),
        due_date=due_date,
    )
    teams = involved_teams or list(Team.objects.filter(code__in=DEFAULT_INVOLVED_TEAMS))
    change_request.involved_teams.set(teams)

    record_audit(
        entity_type=AuditEntityType.CHANGE_REQUEST,
        actor_user=actor.user,
        event_type="created",
        rollout=rollout,
        change_request=change_request,
        on_behalf_of=on_behalf_of,
        to_status=ChangeRequestStatus.LOGGED,
        after={
            **snapshot(change_request, ["request_type", "target_module_or_topic", "source",
                                        "priority", "owner", "assigned_content"]),
            "involved_teams": [team.code for team in teams],
        },
    )
    notify(
        event_type="change_request_created",
        recipients=recipients.change_request_internal_recipients(change_request),
        subject=f"{change_request.reference_code} logged for {rollout}",
        body=(
            f"A new {change_request.get_request_type_display()} request was logged for "
            f"{rollout}.\n\n{description}"
        ),
        rollout=rollout,
        change_request=change_request,
        exclude_user=actor.user,
    )
    return change_request


@transaction.atomic
def update_change_request(actor: Actor, change_request: ChangeRequest,
                          data: dict) -> ChangeRequest:
    policy.ensure_can_coordinate(actor)
    if change_request.status in TERMINAL_REQUEST_STATUSES:
        raise DomainError("Closed requests cannot be reassigned.")
    fields = [field for field in ASSIGNMENT_FIELDS if field in data]
    before = snapshot(change_request, fields)
    before_teams = sorted(team.code for team in change_request.involved_teams.all())
    for field in fields:
        setattr(change_request, field, data[field])
    change_request.save()

    after = snapshot(change_request, fields)
    if "involved_teams" in data:
        change_request.involved_teams.set(data["involved_teams"])
        before["involved_teams"] = before_teams
        after["involved_teams"] = sorted(team.code for team in data["involved_teams"])

    if before != after:
        record_audit(
            entity_type=AuditEntityType.CHANGE_REQUEST,
            actor_user=actor.user,
            event_type="assigned",
            rollout=change_request.rollout,
            change_request=change_request,
            before=before,
            after=after,
        )
        newly_assigned = [
            data[field] for field in ("owner", "assigned_content")
            if field in data and data[field] is not None and before.get(field) != after.get(field)
        ]
        notify(
            event_type="change_request_assigned",
            recipients=newly_assigned,
            subject=f"{change_request.reference_code} assigned to you",
            body=(
                f"You are now assigned to {change_request.reference_code} "
                f"({change_request.get_request_type_display()}) for {change_request.rollout}."
            ),
            rollout=change_request.rollout,
            change_request=change_request,
            exclude_user=actor.user,
        )
    return change_request


def _guard_resolved_version_attached(change_request: ChangeRequest, context: dict) -> None:
    if change_request.resolved_in_version_id is None:
        raise TransitionGuardError(
            "Attach the updated course version that resolves this request first."
        )


CHANGE_REQUEST_GUARDS = {"resolved_version_attached": _guard_resolved_version_attached}


def _validate_resolving_version(change_request: ChangeRequest, version: CourseVersion) -> None:
    if (
        version.course_id != change_request.course_id
        or version.university_id != change_request.university_id
        or version.term_id != change_request.term_id
        or version.publish_status != PublishStatus.PUBLISHED
    ):
        raise DomainError(
            "The resolving version must be a published version for the same university, "
            "course and term."
        )


@transaction.atomic
def transition_change_request(
    actor: Actor,
    change_request: ChangeRequest,
    *,
    action: str,
    reason: str = "",
    resolved_in_version: CourseVersion | None = None,
    on_behalf_of: str = "",
) -> ChangeRequest:
    change_request = ChangeRequest.objects.select_for_update().get(pk=change_request.pk)
    policy.ensure_university_access(actor, change_request.university_id)
    policy.ensure_on_behalf_of_allowed(actor, on_behalf_of)
    if actor.is_read_only:
        raise PermissionDeniedError("Leadership has read-only access.")

    if resolved_in_version is not None:
        _validate_resolving_version(change_request, resolved_in_version)
        change_request.resolved_in_version = resolved_in_version

    transition = change_request_state_machine.validate(
        entity=change_request,
        action=action,
        role=actor.role,
        reason=reason,
        guards=CHANGE_REQUEST_GUARDS,
    )
    now = timezone.now()
    from_status = change_request.status
    duration = seconds_since(change_request.status_changed_at)

    paused_total, paused_at = apply_pause_bookkeeping(
        old_status=from_status,
        new_status=transition.to_state,
        paused_total_sec=change_request.sla_paused_total_sec,
        paused_at=change_request.sla_paused_at,
        now=now,
    )
    change_request.sla_paused_total_sec = paused_total
    change_request.sla_paused_at = paused_at
    change_request.status = transition.to_state
    change_request.status_changed_at = now
    if transition.to_state in TERMINAL_REQUEST_STATUSES or action == "hold":
        change_request.resolution_reason = reason
    change_request.save()

    after = {"status": change_request.status}
    if reason:
        after["reason"] = reason
    if change_request.resolved_in_version_id:
        after["resolved_in_version"] = str(change_request.resolved_in_version_id)
    record_audit(
        entity_type=AuditEntityType.CHANGE_REQUEST,
        actor_user=actor.user,
        event_type=f"status_changed:{action}",
        rollout=change_request.rollout,
        change_request=change_request,
        on_behalf_of=on_behalf_of,
        from_status=from_status,
        to_status=change_request.status,
        before={"status": from_status},
        after=after,
        duration_in_previous_status_sec=duration,
    )

    notify_users = recipients.change_request_internal_recipients(change_request)
    if change_request.status == ChangeRequestStatus.SENT_TO_UNIVERSITY:
        notify_users += recipients.university_portal_users(change_request.university)
    notify(
        event_type="change_request_status_changed",
        recipients=notify_users,
        subject=f"{change_request.reference_code}: {transition.label}",
        body=(
            f"{change_request.reference_code} moved from {from_status} to "
            f"{change_request.status}." + (f"\nReason: {reason}" if reason else "")
        ),
        rollout=change_request.rollout,
        change_request=change_request,
        exclude_user=actor.user,
    )
    return change_request
