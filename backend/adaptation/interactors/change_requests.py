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
)
from adaptation.constants.permissions import Permission
from adaptation.domain import access_policy as policy
from adaptation.domain.access_policy import Actor
from adaptation.domain.audit import record_audit, snapshot
from adaptation.domain.sla import add_working_days, apply_pause_bookkeeping
from adaptation.domain.state_machine import change_request_state_machine
from adaptation.exceptions import DomainError, TransitionGuardError
from adaptation.interactors.common import holidays, seconds_since
from adaptation.interactors.communications import post_communication
from adaptation.interactors.rollouts import reopen_for_review
from adaptation.models import ChangeRequest, CourseRollout, CourseVersion

REFERENCE_PREFIX = "CR-"
CHANGES_REQUESTED_PREFIX = "Requested more changes: "
ASSIGNMENT_FIELDS = ("owner", "priority", "target_module_or_topic")


def _next_reference_code() -> str:
    highest = ChangeRequest.objects.aggregate(
        highest=Max(Cast(Substr("reference_code", len(REFERENCE_PREFIX) + 1),
                         output_field=IntegerField()))
    )["highest"]
    return f"{REFERENCE_PREFIX}{(highest or 0) + 1:04d}"


@transaction.atomic
def create_change_request(
    actor: Actor,
    *,
    rollout: CourseRollout,
    request_type: str,
    description: str,
    target_module_or_topic: str = "",
    priority: str = Priority.MEDIUM,
    owner=None,
    on_behalf_of: str = "",
) -> ChangeRequest:
    policy.require(actor, Permission.RAISE_REQUEST)
    policy.ensure_university_access(actor, rollout.university_id)
    policy.ensure_on_behalf_of_allowed(actor, on_behalf_of)
    if not (description or "").strip():
        raise DomainError("Describe the requested change.", code="description_required")
    if actor.is_university_scoped:
        owner = None

    rollout = reopen_for_review(rollout, actor.user, cause="Change request raised")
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
        priority=priority,
        status=ChangeRequestStatus.OPEN,
        status_changed_at=now,
        owner=owner or rollout.coordinator or rollout.university.default_coordinator,
        created_by=actor.user,
        on_behalf_of=on_behalf_of,
        sla_working_days=working_days,
        sla_due_at=add_working_days(now, working_days, holidays()),
    )
    record_audit(
        entity_type=AuditEntityType.CHANGE_REQUEST,
        actor_user=actor.user,
        event_type="created",
        rollout=rollout,
        change_request=change_request,
        on_behalf_of=on_behalf_of,
        to_status=ChangeRequestStatus.OPEN,
        after=snapshot(change_request, ["request_type", "target_module_or_topic", "priority",
                                        "owner"]),
    )
    return change_request


@transaction.atomic
def update_change_request(actor: Actor, change_request: ChangeRequest,
                          data: dict) -> ChangeRequest:
    policy.require(actor, Permission.WORK_REQUEST)
    if change_request.status in TERMINAL_REQUEST_STATUSES:
        raise DomainError("Closed requests cannot be edited.")
    fields = [field for field in ASSIGNMENT_FIELDS if field in data]
    before = snapshot(change_request, fields)
    for field in fields:
        setattr(change_request, field, data[field])
    change_request.save()
    after = snapshot(change_request, fields)
    if before != after:
        record_audit(
            entity_type=AuditEntityType.CHANGE_REQUEST,
            actor_user=actor.user,
            event_type="updated",
            rollout=change_request.rollout,
            change_request=change_request,
            before=before,
            after=after,
        )
    return change_request


def _guard_version_attached(change_request: ChangeRequest) -> None:
    if change_request.resolved_in_version_id is None:
        raise TransitionGuardError("Attach the updated version that addresses this request.")


CHANGE_REQUEST_GUARDS = {"version_attached": _guard_version_attached}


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
    if resolved_in_version is not None:
        if resolved_in_version.rollout_id != change_request.rollout_id:
            raise DomainError("Attach a version uploaded for this university's rollout.")
        change_request.resolved_in_version = resolved_in_version

    transition = change_request_state_machine.validate(
        entity=change_request,
        action=action,
        role=actor.role,
        reason=reason,
        guards=CHANGE_REQUEST_GUARDS,
    )
    to_status = change_request_state_machine.target(transition, actor.role)
    now = timezone.now()
    from_status = change_request.status
    duration = seconds_since(change_request.status_changed_at)
    change_request.sla_paused_total_sec, change_request.sla_paused_at = apply_pause_bookkeeping(
        old_status=from_status,
        new_status=to_status,
        paused_total_sec=change_request.sla_paused_total_sec,
        paused_at=change_request.sla_paused_at,
        now=now,
    )
    change_request.status = to_status
    change_request.status_changed_at = now
    if action in ("reject", "accept"):
        change_request.resolution_reason = reason
    if action in ("request_changes", "send_back"):
        change_request.resolved_in_version = None
        change_request.resolution_reason = ""
    change_request.save()

    after = {"status": change_request.status}
    if reason:
        after["reason"] = reason
    if change_request.resolved_in_version_id:
        after["resolved_in_version"] = change_request.resolved_in_version.label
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
    if action == "request_changes":
        post_communication(actor, change_request=change_request,
                           body=f"{CHANGES_REQUESTED_PREFIX}{reason}", on_behalf_of=on_behalf_of)
    return change_request
