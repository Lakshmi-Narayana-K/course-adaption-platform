import pytest

from adaptation.constants.enums import (
    ApprovalDecision,
    ApprovalType,
    ChangeRequestStatus,
    RolloutStatus,
    ValidationOutcome,
)
from adaptation.exceptions import (
    DomainError,
    InvalidTransitionError,
    PermissionDeniedError,
    TransitionGuardError,
)
from adaptation.interactors import change_requests as cr_ops
from adaptation.interactors import courses as course_ops
from adaptation.interactors import rollouts as rollout_ops
from adaptation.interactors.validations import submit_validation
from adaptation.models import AuditLog


def _resolve(world, cr, version_label="v1.1"):
    csi = world.actor(world.csi)
    content = world.actor(world.content)
    cr = cr_ops.transition_change_request(csi, cr, action="route_to_content")
    course_ops.create_adapted_version(content, cr.rollout, version_label=version_label,
                                      artifact_url="https://example.com/a",
                                      resolves_change_requests=[cr])
    cr.refresh_from_db()
    cr = cr_ops.transition_change_request(content, cr, action="mark_version_ready")
    cr = cr_ops.transition_change_request(csi, cr, action="send_to_university")
    return cr_ops.transition_change_request(csi, cr, action="resolve")


def _sign_off(world, rollout, *, bos=False):
    csi = world.actor(world.csi)
    rollout.refresh_from_db()
    rollout_ops.record_approval(csi, rollout, approval_type=ApprovalType.UNIVERSITY_ACADEMIC,
                                decision=ApprovalDecision.APPROVED, approver_name="Dean")
    if bos:
        rollout_ops.record_approval(csi, rollout, approval_type=ApprovalType.BOS,
                                    decision=ApprovalDecision.APPROVED, approver_name="BOS")
    return rollout_ops.transition_rollout(csi, rollout, action="approve")


def _complete_checklist(world, rollout):
    rollout.refresh_from_db()
    return rollout_ops.update_rollout(world.actor(world.csi), rollout, {
        "checklist_syllabus_aligned": True,
        "checklist_changes_implemented": True,
        "checklist_approvals_received": True,
        "checklist_course_links_available": True,
        "course_links_json": [{"label": "LMS", "url": "https://lms.example.com"}],
    })


# ---------------------------------------------------------------- change requests


def test_invalid_change_request_transition_is_rejected(world):
    cr = world.change_request(world.share())
    with pytest.raises(InvalidTransitionError):
        cr_ops.transition_change_request(world.actor(world.csi), cr, action="resolve")


def test_role_not_allowed_for_transition(world):
    cr = world.change_request(world.share())
    with pytest.raises(PermissionDeniedError):
        cr_ops.transition_change_request(world.actor(world.univ_a), cr,
                                         action="route_to_content")


@pytest.mark.parametrize("action", ["decline", "hold", "withdraw"])
def test_terminal_and_hold_actions_require_reason(world, action):
    cr = world.change_request(world.share())
    with pytest.raises(DomainError) as error:
        cr_ops.transition_change_request(world.actor(world.csi), cr, action=action)
    assert error.value.code == "reason_required"


def test_mark_version_ready_requires_attached_version(world):
    cr = world.change_request(world.share())
    cr = cr_ops.transition_change_request(world.actor(world.csi), cr, action="route_to_content")
    with pytest.raises(TransitionGuardError):
        cr_ops.transition_change_request(world.actor(world.content), cr,
                                         action="mark_version_ready")


def test_hold_and_resume(world):
    csi = world.actor(world.csi)
    cr = world.change_request(world.share())
    cr = cr_ops.transition_change_request(csi, cr, action="hold", reason="Waiting")
    assert cr.status == ChangeRequestStatus.ON_HOLD
    assert cr.resolution_reason == "Waiting"
    cr = cr_ops.transition_change_request(csi, cr, action="resume")
    assert cr.status == ChangeRequestStatus.WITH_CONTENT


def test_transition_writes_audit_with_duration_and_actor(world):
    cr = world.change_request(world.share())
    cr_ops.transition_change_request(world.actor(world.csi), cr, action="decline",
                                     reason="Out of scope", on_behalf_of="")
    log = AuditLog.objects.filter(change_request=cr).order_by("-created_at").first()
    assert log.event_type == "status_changed:decline"
    assert (log.from_status, log.to_status) == ("logged", "declined")
    assert log.actor == world.csi
    assert log.after_data["reason"] == "Out of scope"
    assert log.duration_in_previous_status_sec is not None


def test_only_csi_can_act_on_behalf_of(world):
    rollout = world.share()
    with pytest.raises(PermissionDeniedError):
        world.change_request(rollout, user=world.univ_a, on_behalf_of="Dean A")
    cr = world.change_request(rollout, on_behalf_of="Dean A")
    log = AuditLog.objects.get(change_request=cr, event_type="created")
    assert log.on_behalf_of == "Dean A"


# ---------------------------------------------------------------- rollouts


def test_first_change_request_moves_rollout_to_review(world):
    rollout = world.share()
    world.change_request(rollout)
    rollout.refresh_from_db()
    assert rollout.status == RolloutStatus.IN_REVIEW
    assert AuditLog.objects.filter(rollout=rollout, event_type="status_changed:start_review",
                                   actor=world.csi).exists()


def test_system_only_transition_cannot_be_triggered_by_users(world):
    rollout = world.share()
    with pytest.raises(PermissionDeniedError):
        rollout_ops.transition_rollout(world.actor(world.csi), rollout, action="start_review")


def test_signoff_blocked_while_requests_are_open(world):
    rollout = world.share()
    world.change_request(rollout)
    rollout.refresh_from_db()
    with pytest.raises(TransitionGuardError):
        rollout_ops.transition_rollout(world.actor(world.csi), rollout, action="approve")


def test_signoff_requires_approval_on_active_version(world):
    rollout = world.share()
    cr = world.change_request(rollout)
    _resolve(world, cr)
    rollout.refresh_from_db()
    with pytest.raises(TransitionGuardError):
        rollout_ops.transition_rollout(world.actor(world.csi), rollout, action="approve")
    rollout = _sign_off(world, rollout)
    assert rollout.status == RolloutStatus.UNIVERSITY_APPROVED


def test_any_syllabus_change_after_approval_requires_reapproval(world):
    rollout = world.share()
    _resolve(world, world.change_request(rollout))
    rollout = _sign_off(world, rollout)
    rollout = _complete_checklist(world, rollout)

    world.change_request(rollout)
    rollout.refresh_from_db()
    assert rollout.status == RolloutStatus.IN_REVIEW
    assert rollout.checklist_approvals_received is False
    assert rollout.checklist_changes_implemented is False


def test_full_happy_path_to_closed(world):
    csi = world.actor(world.csi)
    rollout = world.share(world.uni_b)
    _resolve(world, world.change_request(rollout))
    rollout = _sign_off(world, rollout, bos=True)
    rollout = rollout_ops.transition_rollout(csi, rollout, action="send_to_validation")
    submit_validation(csi, rollout, outcome=ValidationOutcome.APPROVED)
    rollout = _complete_checklist(world, rollout)
    rollout = rollout_ops.transition_rollout(csi, rollout, action="close")
    assert rollout.status == RolloutStatus.CLOSED
    assert rollout.closed_at is not None


def test_close_blocked_by_incomplete_checklist(world):
    csi = world.actor(world.csi)
    rollout = world.share()
    rollout = rollout_ops.transition_rollout(csi, rollout, action="adopt_as_is")
    rollout = rollout_ops.transition_rollout(csi, rollout, action="skip_validation",
                                             reason="Validated last term")
    with pytest.raises(TransitionGuardError) as error:
        rollout_ops.transition_rollout(csi, rollout, action="close")
    assert "course link" in str(error.value).lower()


def test_close_requires_bos_when_university_demands_it(world):
    csi = world.actor(world.csi)
    rollout = world.share(world.uni_b)
    rollout = rollout_ops.transition_rollout(csi, rollout, action="adopt_as_is")
    rollout = rollout_ops.transition_rollout(csi, rollout, action="skip_validation",
                                             reason="Validated last term")
    rollout = _complete_checklist(world, rollout)
    with pytest.raises(TransitionGuardError) as error:
        rollout_ops.transition_rollout(csi, rollout, action="close")
    assert "BOS" in str(error.value)


def test_adopt_as_is_records_university_approval(world):
    rollout = world.share()
    rollout = rollout_ops.transition_rollout(world.actor(world.univ_a), rollout,
                                             action="adopt_as_is")
    approval = rollout.approvals.get()
    assert approval.approval_type == ApprovalType.UNIVERSITY_ACADEMIC
    assert approval.course_version_id == rollout.active_version_id


def test_conflict_review_paths(world):
    csi = world.actor(world.csi)
    rollout = world.share()
    rollout = rollout_ops.transition_rollout(csi, rollout, action="adopt_as_is")
    rollout = rollout_ops.transition_rollout(csi, rollout, action="send_to_validation")
    submit_validation(world.actor(world.instructor_a), rollout,
                      outcome=ValidationOutcome.CONFLICT_WITH_APPROVAL,
                      notes="Breaks prerequisite order")
    rollout.refresh_from_db()
    assert rollout.status == RolloutStatus.CONFLICT_REVIEW

    with pytest.raises(DomainError):
        rollout_ops.transition_rollout(csi, rollout, action="conflict_keep_approved")
    rollout = rollout_ops.transition_rollout(csi, rollout, action="conflict_keep_approved",
                                             reason="University approval stands")
    assert rollout.status == RolloutStatus.INSTRUCTOR_VALIDATION
    assert rollout.conflict_resolution_notes == "University approval stands"

    submit_validation(csi, rollout, outcome=ValidationOutcome.CONFLICT_WITH_APPROVAL,
                      notes="Still conflicting")
    rollout = rollout_ops.transition_rollout(csi, rollout, action="conflict_requires_change",
                                             reason="Re-open with university")
    assert rollout.status == RolloutStatus.IN_REVIEW


def test_changes_needed_paths(world):
    csi = world.actor(world.csi)
    rollout = world.share()
    rollout = rollout_ops.transition_rollout(csi, rollout, action="adopt_as_is")
    rollout = rollout_ops.transition_rollout(csi, rollout, action="send_to_validation")
    submit_validation(world.actor(world.instructor_a), rollout,
                      outcome=ValidationOutcome.CHANGES_NEEDED, notes="Fix typos",
                      is_non_syllabus_fix=True)
    rollout.refresh_from_db()
    assert rollout.status == RolloutStatus.CHANGES_NEEDED
    rollout = rollout_ops.transition_rollout(csi, rollout, action="non_syllabus_fix",
                                             reason="Typos fixed, no syllabus change")
    assert rollout.status == RolloutStatus.INSTRUCTOR_VALIDATION


def test_validator_actions_need_the_validation_form(world):
    csi = world.actor(world.csi)
    rollout = world.share()
    rollout = rollout_ops.transition_rollout(csi, rollout, action="adopt_as_is")
    rollout = rollout_ops.transition_rollout(csi, rollout, action="send_to_validation")
    with pytest.raises(TransitionGuardError):
        rollout_ops.transition_rollout(csi, rollout, action="validator_approve")


def test_instructor_cannot_validate_other_university(world):
    csi = world.actor(world.csi)
    rollout = world.share(world.uni_b)
    rollout = rollout_ops.transition_rollout(csi, rollout, action="adopt_as_is")
    rollout = rollout_ops.transition_rollout(csi, rollout, action="send_to_validation")
    with pytest.raises(PermissionDeniedError):
        submit_validation(world.actor(world.instructor_a), rollout,
                          outcome=ValidationOutcome.APPROVED)


def test_rollout_transition_audit_includes_reason_and_on_behalf_of(world):
    rollout = world.share(world.uni_c)
    rollout_ops.transition_rollout(world.actor(world.csi), rollout, action="adopt_as_is",
                                   on_behalf_of="Dean C", reason="Confirmed by phone")
    log = AuditLog.objects.get(rollout=rollout, event_type="status_changed:adopt_as_is")
    assert log.on_behalf_of == "Dean C"
    assert log.after_data["reason"] == "Confirmed by phone"
    assert (log.from_status, log.to_status) == ("base_shared", "adopted_as_is")
