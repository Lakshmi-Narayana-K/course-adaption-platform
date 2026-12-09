from django.db import transaction
from django.utils import timezone

from adaptation.constants.enums import (
    TERMINAL_REQUEST_STATUSES,
    ApprovalDecision,
    ApprovalType,
    AuditEntityType,
    PublishStatus,
    RolloutStatus,
)
from adaptation.constants.workflows import SYSTEM_ROLE
from adaptation.domain import access_policy as policy
from adaptation.domain.access_policy import Actor
from adaptation.domain.audit import record_audit, snapshot
from adaptation.domain.state_machine import rollout_state_machine
from adaptation.exceptions import DomainError, TransitionGuardError
from adaptation.interactors.common import seconds_since
from adaptation.models import (
    Approval,
    CourseRollout,
    CourseVersion,
    Term,
    University,
    UniversityContact,
)
from adaptation.notifications import recipients
from adaptation.notifications.dispatcher import notify
from adaptation.storages.artifact_storage import ArtifactStorageService

SIGNOFF_APPROVAL_TYPES = (ApprovalType.UNIVERSITY_ACADEMIC, ApprovalType.DEAN_DIRECTOR)
CHECKLIST_FIELDS = (
    "checklist_syllabus_aligned",
    "checklist_changes_implemented",
    "checklist_approvals_received",
    "checklist_course_links_available",
)
ROLLOUT_EDITABLE_FIELDS = ("coordinator", "course_links_json", *CHECKLIST_FIELDS)


# --------------------------------------------------------------------------- #
# Queries used by guards and presenters
# --------------------------------------------------------------------------- #


def open_change_request_count(rollout: CourseRollout) -> int:
    return rollout.change_requests.exclude(status__in=TERMINAL_REQUEST_STATUSES).count()


def has_signoff_for_active_version(rollout: CourseRollout) -> bool:
    return rollout.approvals.filter(
        course_version_id=rollout.active_version_id,
        approval_type__in=SIGNOFF_APPROVAL_TYPES,
        decision=ApprovalDecision.APPROVED,
    ).exists()


def has_bos_for_active_version(rollout: CourseRollout) -> bool:
    return rollout.approvals.filter(
        course_version_id=rollout.active_version_id,
        approval_type=ApprovalType.BOS,
        decision=ApprovalDecision.APPROVED,
    ).exists()


def completion_blockers(rollout: CourseRollout) -> list[str]:
    """CSI's definition of done; every item must hold before a rollout can close."""
    blockers: list[str] = []
    if not rollout.checklist_syllabus_aligned:
        blockers.append("Syllabus and course requirements are not marked aligned.")
    if not rollout.checklist_changes_implemented:
        blockers.append("Requested changes are not marked implemented.")
    if open_change_request_count(rollout):
        blockers.append("There are still open change requests on this rollout.")
    if not rollout.checklist_approvals_received:
        blockers.append("University approvals are not marked received.")
    if not has_signoff_for_active_version(rollout):
        blockers.append("No university sign-off is recorded for the active version.")
    if rollout.university.requires_bos_approval and not has_bos_for_active_version(rollout):
        blockers.append("This university requires a BOS approval for the active version.")
    if not rollout.checklist_course_links_available:
        blockers.append("Course links are not marked available.")
    if not rollout.course_links_json:
        blockers.append("Add at least one course link.")
    return blockers


# --------------------------------------------------------------------------- #
# Guards
# --------------------------------------------------------------------------- #


def _guard_university_signoff_ready(rollout: CourseRollout, context: dict) -> None:
    if open_change_request_count(rollout):
        raise TransitionGuardError(
            "All change requests must be resolved, declined or withdrawn before sign-off."
        )
    if not has_signoff_for_active_version(rollout):
        raise TransitionGuardError(
            "Record an approved university academic or dean/director approval for the active "
            "version first."
        )


def _guard_validation_feedback_submitted(rollout: CourseRollout, context: dict) -> None:
    if context.get("feedback") is None:
        raise TransitionGuardError("Use the instructor validation form to submit an outcome.")


def _guard_completion_checklist_complete(rollout: CourseRollout, context: dict) -> None:
    blockers = completion_blockers(rollout)
    if blockers:
        raise TransitionGuardError("Cannot close: " + " ".join(blockers))


ROLLOUT_GUARDS = {
    "university_signoff_ready": _guard_university_signoff_ready,
    "validation_feedback_submitted": _guard_validation_feedback_submitted,
    "completion_checklist_complete": _guard_completion_checklist_complete,
}


# --------------------------------------------------------------------------- #
# Commands
# --------------------------------------------------------------------------- #


@transaction.atomic
def share_base_version(
    actor: Actor,
    *,
    base_version: CourseVersion,
    term: Term,
    universities: list[University],
    coordinator=None,
) -> list[CourseRollout]:
    policy.ensure_can_coordinate(actor)
    if not base_version.is_base or base_version.publish_status != PublishStatus.PUBLISHED:
        raise DomainError("Only a published base version can be shared.")
    if term.program_id != base_version.course.program_id:
        raise DomainError("The term belongs to a different program than the course.")
    if not universities:
        raise DomainError("Select at least one university.")

    now = timezone.now()
    created: list[CourseRollout] = []
    for university in universities:
        if university.program_id != base_version.course.program_id:
            raise DomainError(f"{university.code} belongs to a different program.")
        if CourseRollout.objects.filter(
            university=university, course=base_version.course, term=term
        ).exists():
            raise DomainError(
                f"{base_version.course.code} is already shared with {university.code} "
                f"for {term.code}."
            )
        rollout = CourseRollout.objects.create(
            university=university,
            course=base_version.course,
            term=term,
            coordinator=coordinator or university.default_coordinator or actor.user,
            base_version=base_version,
            active_version=base_version,
            status=RolloutStatus.BASE_SHARED,
            status_changed_at=now,
            shared_by=actor.user,
            shared_at=now,
        )
        record_audit(
            entity_type=AuditEntityType.ROLLOUT,
            actor_user=actor.user,
            event_type="base_shared",
            rollout=rollout,
            to_status=RolloutStatus.BASE_SHARED,
            after={"base_version": base_version.version_label, "term": term.code},
        )
        notify(
            event_type="base_shared",
            recipients=[*recipients.university_portal_users(university), rollout.coordinator],
            subject=f"{base_version.course.code} {base_version.version_label} shared for "
            f"{term.code}",
            body=(
                f"The base version {base_version.version_label} of {base_version.course.title} "
                f"has been shared with {university.name} for {term.name}. Please review it and "
                "either adopt it as-is or request an adaptation."
            ),
            rollout=rollout,
            exclude_user=actor.user,
        )
        created.append(rollout)
    return created


def _enter_in_review_side_effects(rollout: CourseRollout) -> None:
    rollout.checklist_approvals_received = False
    rollout.checklist_changes_implemented = False


@transaction.atomic
def transition_rollout(
    actor: Actor | None,
    rollout: CourseRollout,
    *,
    action: str,
    reason: str = "",
    on_behalf_of: str = "",
    context: dict | None = None,
    system_user=None,
) -> CourseRollout:
    """Move a rollout through its state machine; ``actor=None`` means a system action."""
    rollout = CourseRollout.objects.select_for_update().get(pk=rollout.pk)
    role = SYSTEM_ROLE if actor is None else actor.role
    if actor is not None:
        policy.ensure_university_access(actor, rollout.university_id)
        policy.ensure_on_behalf_of_allowed(actor, on_behalf_of)

    transition = rollout_state_machine.validate(
        entity=rollout,
        action=action,
        role=role,
        reason=reason,
        guards=ROLLOUT_GUARDS,
        context=context,
    )
    actor_user = system_user if actor is None else actor.user
    from_status = rollout.status
    duration = seconds_since(rollout.status_changed_at)
    before = snapshot(rollout, ["status", *CHECKLIST_FIELDS])

    rollout.status = transition.to_state
    rollout.status_changed_at = timezone.now()
    extra_after: dict = {}

    if transition.to_state == RolloutStatus.IN_REVIEW:
        _enter_in_review_side_effects(rollout)
    if action == "adopt_as_is":
        approval = Approval.objects.create(
            rollout=rollout,
            course_version=rollout.active_version,
            approval_type=ApprovalType.UNIVERSITY_ACADEMIC,
            approver_name=on_behalf_of or actor.display_name,
            decision=ApprovalDecision.APPROVED,
            decided_at=timezone.now(),
            notes=reason or "Adopted the shared base version as-is.",
            recorded_by=actor_user,
            on_behalf_of=on_behalf_of,
        )
        extra_after["approval_id"] = str(approval.pk)
    if action == "skip_validation":
        rollout.skip_instructor_validation = True
        rollout.skip_validation_reason = reason
    if action in {"conflict_requires_change", "conflict_keep_approved"}:
        rollout.conflict_resolution_notes = reason
    if action == "close":
        rollout.closed_at = timezone.now()
    rollout.save()

    after = {**snapshot(rollout, ["status", *CHECKLIST_FIELDS]), **extra_after}
    if reason:
        after["reason"] = reason
    record_audit(
        entity_type=AuditEntityType.ROLLOUT,
        actor_user=actor_user,
        event_type=f"status_changed:{action}",
        rollout=rollout,
        on_behalf_of=on_behalf_of,
        from_status=from_status,
        to_status=rollout.status,
        before=before,
        after=after,
        duration_in_previous_status_sec=duration,
    )

    notify_users = recipients.rollout_internal_recipients(rollout)
    if rollout.status == RolloutStatus.INSTRUCTOR_VALIDATION:
        notify_users += recipients.instructor_validators(rollout)
    if rollout.status in {RolloutStatus.UNIVERSITY_APPROVED, RolloutStatus.CLOSED}:
        notify_users += recipients.university_portal_users(rollout.university)
    notify(
        event_type="rollout_status_changed",
        recipients=notify_users,
        subject=f"{rollout}: {transition.label}",
        body=(
            f"Rollout {rollout} moved from {from_status} to {rollout.status} by "
            f"{actor_user.get_full_name() or actor_user.username}."
            + (f"\nReason: {reason}" if reason else "")
        ),
        rollout=rollout,
        exclude_user=actor_user,
    )
    return rollout


def ensure_rollout_in_review(rollout: CourseRollout, actor_user) -> CourseRollout:
    """Called when a change request is logged: the rollout enters review."""
    if rollout.status == RolloutStatus.IN_REVIEW:
        return rollout
    transition = rollout_state_machine.get("start_review")
    if rollout.status not in transition.from_states:
        raise DomainError(
            f"Change requests cannot be logged while the rollout is "
            f"'{rollout.get_status_display()}'. "
            "Use the validation or conflict-review flow first.",
            code="rollout_not_reviewable",
        )
    return transition_rollout(None, rollout, action="start_review", system_user=actor_user)


@transaction.atomic
def update_rollout(actor: Actor, rollout: CourseRollout, data: dict) -> CourseRollout:
    policy.ensure_can_coordinate(actor)
    if rollout.status == RolloutStatus.CLOSED:
        raise DomainError("Closed rollouts cannot be edited.")
    fields = [field for field in ROLLOUT_EDITABLE_FIELDS if field in data]
    if not fields:
        return rollout
    before = snapshot(rollout, fields)
    for field in fields:
        setattr(rollout, field, data[field])
    rollout.save()
    record_audit(
        entity_type=AuditEntityType.ROLLOUT,
        actor_user=actor.user,
        event_type="rollout_updated",
        rollout=rollout,
        before=before,
        after=snapshot(rollout, fields),
    )
    return rollout


def _version_belongs_to_rollout(version: CourseVersion, rollout: CourseRollout) -> bool:
    if version.pk == rollout.base_version_id:
        return True
    return (
        version.course_id == rollout.course_id
        and version.university_id == rollout.university_id
        and version.term_id == rollout.term_id
    )


@transaction.atomic
def record_approval(
    actor: Actor,
    rollout: CourseRollout,
    *,
    approval_type: str,
    decision: str,
    course_version: CourseVersion | None = None,
    approver_contact: UniversityContact | None = None,
    approver_name: str = "",
    decided_at=None,
    evidence_url: str = "",
    evidence_file=None,
    notes: str = "",
    on_behalf_of: str = "",
) -> Approval:
    policy.ensure_can_record_approval(actor)
    policy.ensure_university_access(actor, rollout.university_id)
    policy.ensure_on_behalf_of_allowed(actor, on_behalf_of)
    if rollout.status == RolloutStatus.CLOSED:
        raise DomainError("Closed rollouts cannot receive new approvals.")
    version = course_version or rollout.active_version
    if not _version_belongs_to_rollout(version, rollout):
        raise DomainError("The selected version does not belong to this rollout.")
    if approver_contact is not None and approver_contact.university_id != rollout.university_id:
        raise DomainError("The approver contact belongs to a different university.")

    approval = Approval(
        rollout=rollout,
        course_version=version,
        approval_type=approval_type,
        approver_contact=approver_contact,
        approver_name=approver_name
        or (approver_contact.name if approver_contact else actor.display_name),
        decision=decision,
        decided_at=decided_at or timezone.now(),
        evidence_url=evidence_url,
        notes=notes,
        recorded_by=actor.user,
        on_behalf_of=on_behalf_of,
    )
    ArtifactStorageService.attach(approval, file_field="evidence_file", uploaded_file=evidence_file)
    approval.save()
    record_audit(
        entity_type=AuditEntityType.APPROVAL,
        actor_user=actor.user,
        event_type="approval_recorded",
        rollout=rollout,
        on_behalf_of=on_behalf_of,
        after={
            "approval_type": approval_type,
            "decision": decision,
            "course_version": version.version_label,
            "approver_name": approval.approver_name,
            "evidence_url": evidence_url,
        },
    )
    notify(
        event_type="approval_recorded",
        recipients=recipients.rollout_internal_recipients(rollout),
        subject=f"{rollout}: {approval.get_approval_type_display()} {decision}",
        body=f"{approval.approver_name} recorded '{decision}' on {version.version_label}.",
        rollout=rollout,
        exclude_user=actor.user,
    )
    return approval
