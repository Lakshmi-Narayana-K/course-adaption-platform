"""Turns audit events into in-app notifications for the people who must act or should know.

Audiences:
- ``head``: every active CSI Head (things waiting for their approval).
- ``coordinator``: the request owner, else the rollout coordinator.
- ``university``: portal users of the rollout's university (only what is released to them).
"""

from dataclasses import dataclass

from django.contrib.auth import get_user_model

from adaptation.constants.enums import (
    UNRELEASED_ROLLOUT_STATUSES,
    ChangeRequestStatus,
    Role,
    RolloutStatus,
)
from adaptation.models import AuditLog, Notification

HEAD = "head"
COORDINATOR = "coordinator"
UNIVERSITY = "university"


@dataclass(frozen=True)
class Rule:
    event_type: str
    audience: str
    title: str
    to_status: str | None = None
    raised_by_university: bool | None = None


RULES: tuple[Rule, ...] = (
    Rule("share_requested", HEAD, "{rollout} is waiting for your approval to share"),
    Rule("shared", UNIVERSITY, "{course} has been shared with you"),
    Rule("status_changed:approve_share", COORDINATOR, "CSI Head approved sharing {rollout}"),
    Rule("status_changed:approve_share", UNIVERSITY, "{course} has been shared with you"),
    Rule("status_changed:send_back_share", COORDINATOR, "CSI Head sent back sharing {rollout}"),
    Rule("status_changed:resubmit_share", HEAD, "{rollout} was resubmitted for your approval",
         to_status=RolloutStatus.PENDING_APPROVAL),
    Rule("status_changed:resubmit_share", UNIVERSITY, "{course} has been shared with you",
         to_status=RolloutStatus.SHARED),
    Rule("status_changed:approve", COORDINATOR, "{university} approved {rollout}"),
    Rule("status_changed:approve", HEAD, "{university} approved {rollout}, ready to go live"),
    Rule("status_changed:go_live", COORDINATOR, "{rollout} is live"),
    Rule("status_changed:go_live", UNIVERSITY, "{course} is live"),
    Rule("created", COORDINATOR, "{university} raised {request}", raised_by_university=True),
    Rule("status_changed:send_for_review", HEAD, "{request} is waiting for your approval to send",
         to_status=ChangeRequestStatus.PENDING_APPROVAL),
    Rule("status_changed:send_for_review", UNIVERSITY, "{request} is ready for your review",
         to_status=ChangeRequestStatus.SENT_FOR_REVIEW),
    Rule("status_changed:approve_send", COORDINATOR, "CSI Head approved sending {request}"),
    Rule("status_changed:approve_send", UNIVERSITY, "{request} is ready for your review"),
    Rule("status_changed:reject", HEAD, "{request} is waiting for your approval to reject",
         to_status=ChangeRequestStatus.REJECTION_PENDING),
    Rule("status_changed:reject", UNIVERSITY, "{request} was rejected",
         to_status=ChangeRequestStatus.REJECTED),
    Rule("status_changed:approve_rejection", COORDINATOR, "CSI Head approved rejecting {request}"),
    Rule("status_changed:approve_rejection", UNIVERSITY, "{request} was rejected"),
    Rule("status_changed:send_back", COORDINATOR, "CSI Head sent back {request}"),
    Rule("status_changed:accept", COORDINATOR, "{university} accepted {request}"),
    Rule("status_changed:request_changes", COORDINATOR,
         "{university} requested more changes on {request}"),
)


HEAD_DECISION_EVENTS = {
    "status_changed:approve_share", "status_changed:send_back_share",
    "status_changed:approve_send", "status_changed:approve_rejection",
    "status_changed:send_back",
}


def notify_for(log: AuditLog) -> None:
    rollout = log.rollout or (log.change_request.rollout if log.change_request else None)
    if rollout is None:
        return
    if log.event_type in HEAD_DECISION_EVENTS:
        _settle_head_requests(rollout, log)
    raised_by_university = getattr(getattr(log.actor, "profile", None), "role", None) == (
        Role.UNIVERSITY_USER
    )
    notifications = {}
    for rule in RULES:
        if rule.event_type != log.event_type:
            continue
        if rule.to_status is not None and rule.to_status != log.to_status:
            continue
        if rule.raised_by_university not in (None, raised_by_university):
            continue
        title = rule.title.format(**_placeholders(rollout, log.change_request))
        for recipient in _audience(rule.audience, rollout, log.change_request):
            if recipient.pk != log.actor_id:
                notifications.setdefault(recipient.pk, title)
    Notification.objects.bulk_create([
        Notification(recipient_id=user_id, audit_log=log, title=title, rollout=rollout,
                     change_request=log.change_request)
        for user_id, title in notifications.items()
    ])


def _settle_head_requests(rollout, log: AuditLog) -> None:
    """Once any Head decides, the other Heads' 'waiting for approval' items are done."""
    Notification.objects.filter(
        recipient__profile__role=Role.CSI_HEAD, read_at__isnull=True,
        rollout=rollout, change_request=log.change_request,
    ).update(read_at=log.created_at)


def _placeholders(rollout, change_request) -> dict:
    return {
        "rollout": f"{rollout.course.code} for {rollout.university.code} ({rollout.term.code})",
        "course": f"{rollout.course.code} {rollout.course.title}",
        "university": rollout.university.code,
        "request": change_request.reference_code if change_request else "",
    }


def _audience(audience: str, rollout, change_request) -> list:
    users = get_user_model().objects.filter(is_active=True)
    if audience == HEAD:
        return list(users.filter(profile__role=Role.CSI_HEAD))
    if audience == UNIVERSITY:
        if rollout.status in UNRELEASED_ROLLOUT_STATUSES:
            return []
        return list(users.filter(profile__role=Role.UNIVERSITY_USER,
                                 profile__university_id=rollout.university_id))
    coordinator = (change_request.owner if change_request else None) or rollout.coordinator
    return [coordinator] if coordinator and coordinator.is_active else []
