import pytest

from adaptation.constants.enums import ChangeRequestStatus, RolloutStatus, Visibility
from adaptation.exceptions import (
    DomainError,
    InvalidTransitionError,
    PermissionDeniedError,
    TransitionGuardError,
)
from adaptation.interactors import change_requests as cr_ops
from adaptation.interactors import courses as course_ops
from adaptation.interactors import rollouts as rollout_ops
from adaptation.models import AuditLog, CommunicationEntry, Course


def _rollout_move(world, user, rollout, action, **extra):
    return rollout_ops.transition_rollout(world.actor(user), rollout, action=action, **extra)


def _cr_move(world, user, change_request, action, **extra):
    return cr_ops.transition_change_request(world.actor(user), change_request, action=action,
                                            **extra)


# ------------------------------------------------------------------ rollouts


def test_sharing_needs_a_base_version(world):
    empty = Course.objects.create(program=world.program, code="EMPTY", title="Empty")
    with pytest.raises(DomainError, match="Upload a base version"):
        rollout_ops.share_course(world.actor(world.csi), course=empty, term=world.term,
                                 universities=[world.uni_a])


def test_sharing_twice_for_the_same_term_is_rejected(world):
    world.share()
    with pytest.raises(DomainError, match="already shared"):
        world.share()


def test_university_can_approve_a_shared_course_as_is(world):
    rollout = _rollout_move(world, world.univ_a, world.share(), "approve", note="As-is")
    assert rollout.status == RolloutStatus.APPROVED
    assert rollout.approved_by == world.univ_a
    assert rollout.approval_note == "As-is"


def test_raising_a_request_moves_the_rollout_into_review(world):
    rollout = world.share()
    world.change_request(rollout, user=world.univ_a)
    rollout.refresh_from_db()
    assert rollout.status == RolloutStatus.IN_REVIEW


def test_approval_waits_for_open_requests(world):
    rollout = world.share()
    change_request = world.change_request(rollout)
    with pytest.raises(TransitionGuardError, match="open change request"):
        _rollout_move(world, world.univ_a, rollout, "approve")
    _cr_move(world, world.univ_a, world.send_for_review(change_request), "accept")
    assert _rollout_move(world, world.univ_a, rollout, "approve").status == RolloutStatus.APPROVED


def test_a_new_request_or_version_reopens_an_approved_rollout(world):
    rollout = _rollout_move(world, world.univ_a, world.share(), "approve")
    world.version(rollout)
    rollout.refresh_from_db()
    assert rollout.status == RolloutStatus.IN_REVIEW
    assert rollout.approved_by is None

    rollout = _rollout_move(world, world.univ_a, rollout, "approve")
    world.change_request(rollout, user=world.univ_a)
    rollout.refresh_from_db()
    assert rollout.status == RolloutStatus.IN_REVIEW
    assert AuditLog.objects.filter(rollout=rollout,
                                   event_type="status_changed:reopened").count() == 2


def test_only_the_csi_head_marks_a_rollout_live_and_live_is_frozen(world):
    rollout = _rollout_move(world, world.univ_a, world.share(), "approve")
    for user in (world.univ_a, world.csi):
        with pytest.raises(PermissionDeniedError):
            _rollout_move(world, user, rollout, "go_live")
    rollout = _rollout_move(world, world.head, rollout, "go_live")
    assert rollout.status == RolloutStatus.LIVE
    assert rollout.live_at is not None
    with pytest.raises(DomainError, match="can't be changed now"):
        world.change_request(rollout, user=world.univ_a)
    with pytest.raises(DomainError, match="live"):
        world.version(rollout)


def test_go_live_requires_approval_first(world):
    with pytest.raises(InvalidTransitionError):
        _rollout_move(world, world.csi, world.share(), "go_live")


# ----------------------------------------------------------- change requests


def test_request_happy_path_through_review(world):
    rollout = world.share()
    change_request = world.change_request(rollout, user=world.univ_a)
    assert change_request.status == ChangeRequestStatus.OPEN
    assert change_request.owner == world.csi

    change_request = world.send_for_review(change_request)
    assert change_request.status == ChangeRequestStatus.SENT_FOR_REVIEW
    change_request = _cr_move(world, world.univ_a, change_request, "accept")
    assert change_request.status == ChangeRequestStatus.RESOLVED
    assert change_request.resolved_in_version.label == "v1"


def test_send_for_review_needs_a_version_from_this_rollout(world):
    rollout = world.share()
    other = world.share(world.uni_b)
    change_request = world.change_request(rollout)
    with pytest.raises(TransitionGuardError, match="Attach the updated version"):
        _cr_move(world, world.csi, change_request, "send_for_review")
    with pytest.raises(DomainError, match="this university's rollout"):
        world.send_for_review(change_request, world.version(other))
    with pytest.raises(DomainError, match="this university's rollout"):
        world.send_for_review(change_request, world.base)


def test_request_changes_reopens_and_needs_a_fresh_version(world):
    change_request = world.send_for_review(world.change_request(world.share()))
    with pytest.raises(DomainError, match="reason is required"):
        _cr_move(world, world.univ_a, change_request, "request_changes")
    change_request = _cr_move(world, world.univ_a, change_request, "request_changes",
                              reason="Add examples")
    assert change_request.status == ChangeRequestStatus.OPEN
    assert change_request.resolved_in_version is None
    feedback = CommunicationEntry.objects.get(change_request=change_request)
    assert feedback.body == "Requested more changes: Add examples"
    assert feedback.visibility == Visibility.EXTERNAL
    assert feedback.author == world.univ_a


def test_reject_needs_a_reason_and_is_csi_only(world):
    change_request = world.change_request(world.share(), user=world.univ_a)
    with pytest.raises(PermissionDeniedError):
        _cr_move(world, world.univ_a, change_request, "reject", reason="no")
    with pytest.raises(DomainError, match="reason is required"):
        _cr_move(world, world.csi, change_request, "reject")
    change_request = _cr_move(world, world.csi, change_request, "reject", reason="Out of scope")
    assert change_request.status == ChangeRequestStatus.REJECTION_PENDING
    assert change_request.resolution_reason == "Out of scope"
    change_request = _cr_move(world, world.head, change_request, "approve_rejection")
    assert change_request.status == ChangeRequestStatus.REJECTED


def test_university_cannot_work_requests_or_upload_versions(world):
    rollout = world.share()
    change_request = world.change_request(rollout, user=world.univ_a)
    with pytest.raises(PermissionDeniedError):
        _cr_move(world, world.univ_a, change_request, "send_for_review",
                 resolved_in_version=world.version(rollout))
    with pytest.raises(PermissionDeniedError):
        course_ops.upload_rollout_version(world.actor(world.univ_a), rollout,
                                          artifact_url="https://example.com/x")
    with pytest.raises(PermissionDeniedError):
        cr_ops.update_change_request(world.actor(world.univ_a), change_request,
                                     {"priority": "high"})


def test_university_cannot_assign_an_owner(world):
    change_request = world.change_request(world.share(), user=world.univ_a, owner=world.leader)
    assert change_request.owner == world.csi
