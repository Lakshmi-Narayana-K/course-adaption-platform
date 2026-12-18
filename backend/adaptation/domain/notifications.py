"""Turns audit events into in-app notifications for the people who must act or should know.

Audiences:
- ``head``: every active CSI Head (what a coordinator asked them to approve, and every step
  they monitor).
- ``coordinator``: the rollout's CSI coordinator.
- ``university``: the Academic Head and members of the rollout's university, once released.
- ``course_team``: CSI Heads plus coordinators of the course's rollouts (course discussion).
- ``content_team``: members of the content team the rollout was handed to.
- ``proposer``: the coordinator whose base version or course edit the CSI Head reviewed.

Each notification carries a ``detail`` saying what changed (reason, note, edited fields,
version notes, team, stage, beta or production link). Universities only get details meant for them.
"""

from dataclasses import dataclass

from django.contrib.auth import get_user_model

from adaptation.constants.enums import (
    UNIVERSITY_ROLES,
    Role,
    Visibility,
)
from adaptation.models import AuditLog, CommunicationEntry, Notification

HEAD = "head"
COORDINATOR = "coordinator"
UNIVERSITY = "university"
COURSE_TEAM = "course_team"
PROPOSER = "proposer"
CONTENT_TEAM = "content_team"
PROGRAM_OPS = "program_ops"


@dataclass(frozen=True)
class Rule:
    event_type: str
    audience: str
    title: str


RULES: tuple[Rule, ...] = (
    Rule("adaptation_requested", COORDINATOR, "{university} requested adaptation for {course}"),
    Rule("adaptation_requested", HEAD, "{university} requested adaptation for {course}"),
    Rule("status_changed:accept_adaptation_request", COORDINATOR,
         "Adaptation request accepted for {rollout}"),
    Rule("status_changed:accept_adaptation_request", UNIVERSITY,
         "{course} adaptation request was accepted by CSI"),
    Rule("raised_for_approval", HEAD, "{rollout} is waiting for your approval"),
    Rule("sent_to_university", UNIVERSITY, "{course} is ready for your review"),
    Rule("sent_to_university", HEAD, "{rollout} was sent to the university"),
    Rule("status_changed:approve_and_send", COORDINATOR,
         "CSI Head approved {rollout} and sent it to the university"),
    Rule("status_changed:approve_and_send", UNIVERSITY, "{course} is ready for your review"),
    Rule("status_changed:request_changes", COORDINATOR, "CSI Head requested changes on {rollout}"),
    Rule("status_changed:submit_to_csi_head", HEAD, "{rollout} is waiting for your approval"),
    Rule("status_changed:send_to_university", UNIVERSITY,
         "{course} is ready for your review"),
    Rule("status_changed:send_to_university", HEAD,
         "{rollout} was sent to the university"),
    Rule("status_changed:request_edits", COORDINATOR, "{university} requested edits on {course}"),
    Rule("status_changed:request_edits", HEAD, "{university} requested edits on {course}"),
    Rule("edits_added", COORDINATOR, "{university} added more edits on {course}"),
    Rule("edits_added", HEAD, "{university} added more edits on {course}"),
    Rule("status_changed:approve", COORDINATOR,
         "{university} approved {course}: hand it over to a content team"),
    Rule("status_changed:approve", HEAD, "{university} approved {course}"),
    Rule("status_changed:hand_over_to_content", CONTENT_TEAM,
         "{rollout} was handed over to your team"),
    Rule("status_changed:hand_over_to_content", HEAD,
         "{rollout} was handed over to the content team"),
    Rule("content_stage_updated", COORDINATOR, "Content team update on {rollout}"),
    Rule("content_stage_updated", HEAD, "Content team update on {rollout}"),
    Rule("status_changed:submit_prod_sequence", COORDINATOR,
         "Prod Sequence submitted for {rollout}: check slots and hand over to Program Ops"),
    Rule("status_changed:submit_prod_sequence", HEAD,
         "Prod Sequence submitted for {rollout}"),
    Rule("status_changed:request_content_fixes", CONTENT_TEAM,
         "CSI sent {rollout} back for slot or content adjustments"),
    Rule("status_changed:request_content_fixes", HEAD,
         "{rollout} was sent back to the content team"),
    Rule("status_changed:hand_over_to_program_ops", PROGRAM_OPS,
         "{rollout} is ready to load into TeachOS"),
    Rule("status_changed:hand_over_to_program_ops", HEAD,
         "{rollout} was handed over to Program Ops"),
    Rule("status_changed:return_to_csi", COORDINATOR,
         "Program Ops returned {rollout} to CSI"),
    Rule("status_changed:return_to_csi", HEAD,
         "Program Ops returned {rollout} to CSI"),
    Rule("status_changed:mark_loaded_in_teachos", COORDINATOR,
         "{rollout} is loaded in TeachOS and live"),
    Rule("status_changed:mark_loaded_in_teachos", HEAD, "{rollout} is live"),
    Rule("status_changed:mark_loaded_in_teachos", CONTENT_TEAM, "{rollout} is live"),
    Rule("status_changed:mark_loaded_in_teachos", UNIVERSITY, "{course} is live"),
    Rule("base_version_uploaded", COURSE_TEAM, "New base version for {course}"),
    Rule("course_updated", COURSE_TEAM, "Course details of {course} were updated"),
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
BASE_VERSION_EVENTS = {"base_version_uploaded", "base_version_submitted",
                       "base_version_approved", "base_version_changes_requested"}
FIELD_LABELS = {
    "code": "Code",
    "title": "Title",
    "description": "Description",
    "credits": "Credits",
    "lecture_classes_per_week": "Lecture / week",
    "tutorial_classes_per_week": "Tutorial / week",
    "practice_classes_per_week": "Practice / week",
}
DETAIL_LIMIT = 300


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
    details = {}
    notifications = {}
    for title, audience, recipients in pending:
        for_university = audience == UNIVERSITY
        if for_university not in details:
            details[for_university] = _detail(log, for_university=for_university)
        for recipient in recipients:
            if recipient.pk != log.actor_id:
                notifications.setdefault(recipient.pk, (title, details[for_university]))
    Notification.objects.bulk_create([
        Notification(recipient_id=user_id, audit_log=log, title=title, detail=detail,
                     rollout=rollout, course=course)
        for user_id, (title, detail) in notifications.items()
    ])


def _rule_recipients(log: AuditLog) -> list[tuple[str, str, list]]:
    pending = []
    for rule in RULES:
        if rule.event_type != log.event_type:
            continue
        template = rule.title
        if (log.event_type == "status_changed:send_to_university"
                and (log.before_data or {}).get("status") == "university_edits_requested"):
            template = (
                "The revised {course} is ready for your review"
                if rule.audience == UNIVERSITY
                else "The revised {rollout} was sent to the university"
            )
        title = template.format(**_placeholders(log))
        pending.append((title, rule.audience, _audience(rule.audience, log)))
    return pending


def _clip(text, limit: int = DETAIL_LIMIT) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= limit else f"{text[:limit - 1]}…"


def _detail(log: AuditLog, *, for_university: bool) -> str:
    """What changed, one line per fact. Universities only see the message or the released
    version; CSI notes, internal teams and links stay internal."""
    after = log.after_data
    if log.event_type in MESSAGE_EVENTS:
        entry = CommunicationEntry.objects.filter(pk=after.get("entry_id")).first()
        return _clip(entry.body) if entry else ""
    if for_university:
        released = after.get("released_version")
        return f"Version {released} is ready for you." if released else ""
    lines = []
    if after.get("content_team"):
        lines.append(f"Team: {after['content_team']}")
    if after.get("stage"):
        lines.append(f"Stage: {after['stage']}")
    version = after.get("version") or after.get("current_version")
    if version and after.get("notes"):
        prefix = "Base " if log.event_type in BASE_VERSION_EVENTS else ""
        lines.append(f"{prefix}{version}: {_clip(after['notes'], 120)}")
    elif after.get("released_version"):
        lines.append(f"Sent {after['released_version']}")
    for field, value in (after.get("changes") or {}).items():
        previous = (log.before_data or {}).get(field, "")
        lines.append(f"{FIELD_LABELS.get(field, field)}: "
                     f"{_clip(previous, 60) or '(empty)'} → {_clip(value, 60) or '(empty)'}")
    if after.get("prod_sequence_url"):
        lines.append(f"Prod Sequence: {after['prod_sequence_url']}")
    if after.get("estimated_slots_required"):
        lines.append(f"Estimated slots: {after['estimated_slots_required']}")
    if after.get("available_slots_note"):
        lines.append(f"Available slots: {after['available_slots_note']}")
    if after.get("teachos_reference"):
        lines.append(f"TeachOS: {after['teachos_reference']}")
    if after.get("note"):
        lines.append(f"“{_clip(after['note'], 200)}”")
    return "\n".join(lines)[:DETAIL_LIMIT * 2]


def _message_recipients(log: AuditLog) -> list[tuple[str, str, list]]:
    """Discussions reach whoever is on the other side, and always the CSI Head."""
    author = log.actor.get_full_name() or log.actor.username
    names = _placeholders(log)
    if log.rollout is None:
        return [(f"{author} commented on the {names['course']} discussion", COURSE_TEAM,
                 _audience(COURSE_TEAM, log))]
    author_role = getattr(getattr(log.actor, "profile", None), "role", None)
    if author_role in UNIVERSITY_ROLES:
        title = f"{names['university']} commented on {names['course']}"
        return [(title, COORDINATOR, _audience(COORDINATOR, log)),
                (title, HEAD, _audience(HEAD, log))]
    title = f"{author} commented on {names['rollout']}"
    pending = [(title, COORDINATOR, _audience(COORDINATOR, log)),
               (title, HEAD, _audience(HEAD, log))]
    if log.after_data.get("visibility") == Visibility.EXTERNAL:
        pending.append((f"CSI commented on {names['course']}", UNIVERSITY,
                        _audience(UNIVERSITY, log)))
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
        "rollout": (
            f"{course.code} for {rollout.university.code} "
            f"({rollout.semester_label if rollout.batch_id else (rollout.term.code if rollout.term_id else '')})"
            if rollout else course.code
        ),
        "university": rollout.university.code if rollout else "",
        "version": f"Base {log.after_data.get('version', '')}",
    }


def _audience(audience: str, log: AuditLog) -> list:
    users = get_user_model().objects.filter(is_active=True)
    rollout = log.rollout
    if audience == HEAD:
        return list(users.filter(profile__role=Role.CSI_ADMIN))
    if audience == PROPOSER:
        return list(users.filter(pk=log.after_data.get("proposed_by")))
    if audience == COURSE_TEAM:
        coordinator_ids = log.course.rollouts.values("coordinator_id")
        return list(users.filter(profile__role=Role.CSI_ADMIN)
                    | users.filter(pk__in=coordinator_ids))
    if rollout is None:
        return []
    if audience == CONTENT_TEAM:
        if rollout.content_team_id is None:
            return []
        return list(users.filter(content_teams=rollout.content_team_id))
    if audience == PROGRAM_OPS:
        return list(users.filter(profile__role=Role.PROGRAM_OPS,
                                 profile__program_id=rollout.course.program_id))
    if audience == UNIVERSITY:
        if rollout.sent_to_university_at is None:
            return []
        return list(users.filter(profile__role__in=UNIVERSITY_ROLES,
                                 profile__university_id=rollout.university_id))
    coordinator = rollout.coordinator
    return [coordinator] if coordinator and coordinator.is_active else []
