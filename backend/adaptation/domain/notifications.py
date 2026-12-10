"""Turns audit events into in-app notifications for the people who must act or should know.

Audiences:
- ``head``: every active CSI Head (things waiting for their approval, and every hand-back).
- ``coordinator``: the rollout's CSI coordinator.
- ``university``: the Academic Head and members of the rollout's university, once released.
- ``course_team``: CSI Heads plus coordinators of the course's rollouts (course discussion).
- ``content_team``: everyone on the content team (rollouts handed over to them).
- ``proposer``: the coordinator whose base version or course edit the CSI Head reviewed.
"""

from dataclasses import dataclass

from django.contrib.auth import get_user_model

from adaptation.constants.enums import (
    UNIVERSITY_ROLES,
    Role,
    RolloutStatus,
    Visibility,
)
from adaptation.models import AuditLog, Notification

HEAD = "head"
COORDINATOR = "coordinator"
UNIVERSITY = "university"
COURSE_TEAM = "course_team"
PROPOSER = "proposer"
CONTENT_TEAM = "content_team"


@dataclass(frozen=True)
class Rule:
    event_type: str
    audience: str
    title: str
    to_status: str | None = None


REVIEW = RolloutStatus.AWAITING_UNIVERSITY_REVIEW

RULES: tuple[Rule, ...] = (
    Rule("raised_for_approval", HEAD, "{rollout} is waiting for your approval"),
    Rule("sent_to_university", UNIVERSITY, "{course} is ready for your review"),
    Rule("status_changed:approve_and_send", COORDINATOR,
         "CSI Head approved {rollout} and sent it to the university"),
    Rule("status_changed:approve_and_send", UNIVERSITY, "{course} is ready for your review"),
    Rule("status_changed:request_changes", COORDINATOR, "CSI Head requested changes on {rollout}"),
    Rule("status_changed:submit_to_csi_head", HEAD, "{rollout} was resubmitted for your approval",
         to_status=RolloutStatus.AWAITING_CSI_HEAD),
    Rule("status_changed:submit_to_csi_head", COORDINATOR,
         "CSI Head sent the revised {rollout} to the university", to_status=REVIEW),
    Rule("status_changed:submit_to_csi_head", UNIVERSITY,
         "The revised {course} is ready for your review", to_status=REVIEW),
    Rule("status_changed:request_edits", COORDINATOR, "{university} requested edits on {course}"),
    Rule("status_changed:request_edits", HEAD, "{university} requested edits on {course}"),
    Rule("status_changed:approve", COORDINATOR, "{university} approved {course}"),
    Rule("status_changed:approve", HEAD, "{university} approved {course}, ready to go live"),
    Rule("status_changed:hand_over_to_content", CONTENT_TEAM,
         "{rollout} was handed over to you: prepare the content and load it"),
    Rule("status_changed:hand_over_to_content", HEAD,
         "{rollout} was handed over to the content team"),
    Rule("status_changed:go_live", COORDINATOR, "{rollout} is live"),
    Rule("status_changed:go_live", HEAD, "{rollout} is live"),
    Rule("status_changed:go_live", UNIVERSITY, "{course} is live"),
    Rule("base_version_uploaded", COURSE_TEAM, "New base version for {course}"),
    Rule("base_version_submitted", HEAD, "{version} of {course} is waiting for your approval"),
    Rule("base_version_approved", PROPOSER, "CSI Head approved {version} of {course}"),
    Rule("base_version_approved", COURSE_TEAM, "New base version for {course}"),
    Rule("base_version_changes_requested", PROPOSER,
         "CSI Head requested changes on {version} of {course}"),
    Rule("course_edit_proposed", HEAD, "Course details edit for {course} needs your approval"),
    Rule("course_edit_approved", PROPOSER, "CSI Head approved your edit to {course}"),
    Rule("course_edit_changes_requested", PROPOSER,
         "CSI Head requested changes to your edit of {course}"),
)

HEAD_DECISION_EVENTS = {"status_changed:approve_and_send", "status_changed:request_changes"}
HEAD_COURSE_DECISION_EVENTS = {
    "base_version_approved", "base_version_changes_requested",
    "course_edit_approved", "course_edit_changes_requested",
}
MESSAGE_EVENTS = {"comment_posted", "interaction_log_posted"}


def notify_for(log: AuditLog) -> None:
    rollout, course = log.rollout, log.course
    if course is None:
        return
    if rollout is not None and log.event_type in HEAD_DECISION_EVENTS:
        _settle_head_requests(log, rollout=rollout)
    if rollout is None and log.event_type in HEAD_COURSE_DECISION_EVENTS:
        _settle_head_requests(log, course=course, rollout__isnull=True)
    if log.after_data.get("reason_for"):
        return
    pending = (_message_recipients(log) if log.event_type in MESSAGE_EVENTS
               else _rule_recipients(log))
    notifications = {}
    for title, recipients in pending:
        for recipient in recipients:
            if recipient.pk != log.actor_id:
                notifications.setdefault(recipient.pk, title)
    Notification.objects.bulk_create([
        Notification(recipient_id=user_id, audit_log=log, title=title, rollout=rollout,
                     course=course)
        for user_id, title in notifications.items()
    ])


def _rule_recipients(log: AuditLog) -> list[tuple[str, list]]:
    pending = []
    for rule in RULES:
        if rule.event_type != log.event_type:
            continue
        if rule.to_status is not None and rule.to_status != log.to_status:
            continue
        title = rule.title.format(**_placeholders(log))
        pending.append((title, _audience(rule.audience, log)))
    return pending


def _message_recipients(log: AuditLog) -> list[tuple[str, list]]:
    """Discussions reach whoever is on the other side, and always the CSI Head."""
    author = log.actor.get_full_name() or log.actor.username
    names = _placeholders(log)
    if log.rollout is None:
        return [(f"{author} commented on the {names['course']} discussion",
                 _audience(COURSE_TEAM, log))]
    author_role = getattr(getattr(log.actor, "profile", None), "role", None)
    if author_role in UNIVERSITY_ROLES:
        title = f"{names['university']} commented on {names['course']}"
        return [(title, _audience(COORDINATOR, log)), (title, _audience(HEAD, log))]
    title = f"{author} commented on {names['rollout']}"
    pending = [(title, _audience(COORDINATOR, log)), (title, _audience(HEAD, log))]
    if log.after_data.get("visibility") == Visibility.EXTERNAL:
        pending.append((f"CSI commented on {names['course']}", _audience(UNIVERSITY, log)))
    return pending


def _settle_head_requests(log: AuditLog, **scope) -> None:
    """Once any Head decides, the other Heads' 'waiting for approval' items are done."""
    Notification.objects.filter(
        recipient__profile__role=Role.CSI_ADMIN, read_at__isnull=True, **scope,
    ).update(read_at=log.created_at)


def _placeholders(log: AuditLog) -> dict:
    course = log.course
    rollout = log.rollout
    return {
        "course": f"{course.code} {course.title}",
        "rollout": f"{course.code} for {rollout.university.code} ({rollout.term.code})"
        if rollout else course.code,
        "university": rollout.university.code if rollout else "",
        "version": f"Base {log.after_data.get('version', '')}",
    }


def _audience(audience: str, log: AuditLog) -> list:
    users = get_user_model().objects.filter(is_active=True)
    rollout = log.rollout
    if audience == HEAD:
        return list(users.filter(profile__role=Role.CSI_ADMIN))
    if audience == CONTENT_TEAM:
        return list(users.filter(profile__role=Role.CONTENT_TEAM))
    if audience == PROPOSER:
        return list(users.filter(pk=log.after_data.get("proposed_by")))
    if audience == COURSE_TEAM:
        coordinator_ids = log.course.rollouts.values("coordinator_id")
        return list(users.filter(profile__role=Role.CSI_ADMIN)
                    | users.filter(pk__in=coordinator_ids))
    if rollout is None:
        return []
    if audience == UNIVERSITY:
        if rollout.sent_to_university_at is None:
            return []
        return list(users.filter(profile__role__in=UNIVERSITY_ROLES,
                                 profile__university_id=rollout.university_id))
    coordinator = rollout.coordinator
    return [coordinator] if coordinator and coordinator.is_active else []
