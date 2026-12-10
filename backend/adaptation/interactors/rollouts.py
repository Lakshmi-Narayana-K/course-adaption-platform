from django.db import transaction
from django.utils import timezone

from adaptation.constants.enums import AuditEntityType, ContentStage, RolloutStatus
from adaptation.constants.permissions import Permission
from adaptation.domain import access_policy as policy
from adaptation.domain.access_policy import Actor
from adaptation.domain.audit import record_audit, snapshot
from adaptation.domain.encryption import decrypt, encrypt
from adaptation.domain.state_machine import rollout_state_machine
from adaptation.exceptions import DomainError, PermissionDeniedError
from adaptation.interactors.common import edit_sla_snapshot, edits_due_at, seconds_since
from adaptation.interactors.communications import post_communication
from adaptation.interactors.courses import approved_base_versions
from adaptation.models import ContentTeam, Course, CourseRollout, Term, University

APPROVAL_FIELDS = ("approved_by", "approved_at", "approval_note", "approval_on_behalf_of")

# A reason given with these actions is also posted to the rollout's timeline.
REASON_PREFIXES = {
    "request_changes": "CSI Head requested changes: ",
    "request_edits": "Requested edits: ",
    "request_content_fixes": "Sent back to the content team: ",
}


@transaction.atomic
def raise_for_approval(
    actor: Actor,
    *,
    course: Course,
    term: Term,
    universities: list[University],
    coordinator=None,
    ask_csi_head: bool = False,
) -> list[CourseRollout]:
    """Create one rollout per university from the course's latest approved base version.

    Rollouts go straight to the university unless a coordinator asks the CSI Head to approve
    first; then they wait for the Head's decision.
    """
    policy.require(actor, Permission.MANAGE_COURSES)
    base_version = approved_base_versions(course).first()
    if base_version is None:
        raise DomainError("The course needs an approved base version before it can be shared.",
                          code="no_approved_base")
    if term.program_id != course.program_id:
        raise DomainError("The semester belongs to a different program than the course.")
    if not universities:
        raise DomainError("Select at least one university.")

    now = timezone.now()
    sends_directly = actor.can(Permission.APPROVE_OUTGOING) or not ask_csi_head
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
    content_team: ContentTeam | None = None,
    beta_url: str = "",
    beta_access: str = "",
) -> CourseRollout:
    """Move a rollout along the workflow.

    Handing over needs ``content_team``; handing back for testing needs ``beta_url`` (and may
    replace the encrypted ``beta_access`` details).
    """
    rollout = CourseRollout.objects.select_for_update().get(pk=rollout.pk)
    policy.ensure_university_access(actor, rollout.university_id)
    policy.ensure_on_behalf_of_allowed(actor, on_behalf_of)
    transition = rollout_state_machine.validate(
        entity=rollout, action=action, role=actor.role, reason=note
    )
    now = timezone.now()
    to_status = transition.to_state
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
        if content_team is None:
            raise DomainError("Choose the content team to hand over to.",
                              code="content_team_required")
        rollout.content_team = content_team
        rollout.content_stage = ContentStage.COURSE_CREATION
        rollout.handed_to_content_at = now
        extra["content_team"] = content_team.name
    if action == "ready_for_testing":
        if not beta_url:
            raise DomainError("Add the beta link CSI should test.", code="beta_url_required")
        rollout.beta_url = beta_url
        if beta_access:
            rollout.beta_access_encrypted = encrypt(beta_access)
        rollout.ready_for_testing_at = now
        extra["beta_url"] = beta_url
    if action == "request_content_fixes":
        rollout.content_stage = ContentStage.FIXING_ISSUES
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
def update_content_stage(actor: Actor, rollout: CourseRollout, *, stage: str,
                         note: str = "") -> CourseRollout:
    """The content team says what they are working on; CSI and the Head follow along."""
    policy.require(actor, Permission.PREPARE_CONTENT)
    rollout = CourseRollout.objects.select_for_update().get(pk=rollout.pk)
    if rollout.status != RolloutStatus.WITH_CONTENT_TEAM:
        raise DomainError("The stage can be updated only while the rollout is with the content "
                          "team.", code="not_with_content_team")
    before = snapshot(rollout, ["content_stage"])
    rollout.content_stage = stage
    rollout.save(update_fields=["content_stage", "updated_at"])
    record_audit(
        entity_type=AuditEntityType.ROLLOUT,
        actor_user=actor.user,
        event_type="content_stage_updated",
        rollout=rollout,
        before=before,
        after={"content_stage": stage, "stage": rollout.get_content_stage_display(),
               **({"note": note} if note else {})},
    )
    return rollout


def reveal_beta_access(actor: Actor, rollout: CourseRollout) -> str:
    """Only the rollout's coordinator and the assigned content team may read the credentials."""
    user = actor.user
    is_coordinator = rollout.coordinator_id == user.pk
    in_team = (rollout.content_team_id is not None
               and rollout.content_team.members.filter(pk=user.pk).exists())
    if not (is_coordinator or in_team):
        raise PermissionDeniedError("Only the rollout's coordinator and the assigned content "
                                    "team can see the beta access details.")
    return decrypt(rollout.beta_access_encrypted)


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
