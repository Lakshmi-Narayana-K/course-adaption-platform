from datetime import timedelta

import pytest
from django.utils import timezone

from adaptation.constants.enums import RolloutStatus, Visibility
from adaptation.exceptions import DomainError, InvalidTransitionError, PermissionDeniedError
from adaptation.interactors import courses as course_ops
from adaptation.interactors import rollouts as rollout_ops
from adaptation.models import AuditLog, CommunicationEntry, CourseRollout, Notification
from adaptation.tests.conftest import gdoc


def _unread_titles(user):
    return sorted(Notification.objects.filter(recipient=user, read_at__isnull=True)
                  .values_list("title", flat=True))


def test_coordinator_raises_for_the_csi_head_who_sends_it_on(world):
    rollout = world.raise_rollout()
    assert rollout.status == RolloutStatus.AWAITING_CSI_HEAD
    assert rollout.released_version is None
    assert rollout.raised_by == world.csi
    assert "PY101 for UA (T1) is waiting for your approval" in _unread_titles(world.head)
    with pytest.raises(PermissionDeniedError):
        world.act(rollout, world.csi, "approve_and_send")

    rollout = world.act(rollout, world.head, "approve_and_send")
    assert rollout.status == RolloutStatus.AWAITING_UNIVERSITY_REVIEW
    assert rollout.released_version == world.base
    assert rollout.sent_to_university_at is not None
    assert "PY101 for UA (T1) is waiting for your approval" not in _unread_titles(world.head)
    assert _unread_titles(world.univ_a) == ["PY101 Python is ready for your review"]
    assert _unread_titles(world.member_a) == ["PY101 Python is ready for your review"]


def test_coordinators_send_straight_to_the_university_and_the_head_follows(world):
    rollout = world.raise_rollout(ask_csi_head=False)
    assert rollout.status == RolloutStatus.AWAITING_UNIVERSITY_REVIEW
    assert rollout.released_version == world.base
    assert _unread_titles(world.head) == ["PY101 for UA (T1) was sent to the university"]
    assert _unread_titles(world.univ_a) == ["PY101 Python is ready for your review"]

    rollout = world.act(rollout, world.univ_a, "request_edits", "Shorter labs")
    world.version(rollout)
    rollout = world.act(rollout, world.csi, "send_to_university")
    assert rollout.status == RolloutStatus.AWAITING_UNIVERSITY_REVIEW
    assert rollout.released_version.label == "v1"
    assert "The revised PY101 Python is ready for your review" in _unread_titles(world.univ_a)
    assert "The revised PY101 for UA (T1) was sent to the university" in _unread_titles(
        world.head)


def test_the_heads_own_rollouts_go_straight_to_the_university(world):
    rollout = rollout_ops.raise_for_approval(world.actor(world.head), course=world.course,
                                             term=world.term, universities=[world.uni_a])[0]
    assert rollout.status == RolloutStatus.AWAITING_UNIVERSITY_REVIEW
    assert rollout.released_version == world.base
    with pytest.raises(DomainError, match="already raised"):
        world.raise_rollout(world.uni_a)


def test_head_requests_changes_and_the_revision_comes_back_to_the_head(world):
    rollout = world.raise_rollout()
    with pytest.raises(DomainError):
        world.act(rollout, world.head, "request_changes")
    rollout = world.act(rollout, world.head, "request_changes", "Add a UA-specific lab")
    assert rollout.status == RolloutStatus.CHANGES_REQUESTED_BY_CSI_HEAD
    reason = CommunicationEntry.objects.get(rollout=rollout)
    assert reason.body == "CSI Head requested changes: Add a UA-specific lab"
    assert reason.visibility == Visibility.INTERNAL
    assert _unread_titles(world.csi) == ["CSI Head requested changes on PY101 for UA (T1)"]

    world.version(rollout)
    rollout = world.act(rollout, world.csi, "submit_to_csi_head")
    assert rollout.status == RolloutStatus.AWAITING_CSI_HEAD
    assert rollout.released_version is None
    assert world.client(world.univ_a).get(f"/api/v1/rollouts/{rollout.pk}/").status_code == 404
    rollout = world.act(rollout, world.head, "approve_and_send")
    assert rollout.released_version.label == "v1"


def test_university_edits_go_back_through_the_csi_head(world):
    rollout = world.send()
    with pytest.raises(PermissionDeniedError):
        world.act(rollout, world.member_a, "request_edits", "x")
    rollout = world.act(rollout, world.univ_a, "request_edits", "Swap the AWS lab for Azure")
    assert rollout.status == RolloutStatus.EDITS_REQUESTED_BY_UNIVERSITY
    assert rollout.edits_due_at is not None
    assert "UA requested edits on PY101 Python" in _unread_titles(world.csi)
    assert "UA requested edits on PY101 Python" in _unread_titles(world.head)

    world.version(rollout)
    rollout = world.act(rollout, world.csi, "submit_to_csi_head")
    assert rollout.status == RolloutStatus.AWAITING_CSI_HEAD
    assert rollout.released_version == world.base
    assert rollout.edits_due_at is not None
    rollout = world.act(rollout, world.head, "approve_and_send")
    assert rollout.released_version.label == "v1"
    assert rollout.edits_due_at is None
    released = AuditLog.objects.filter(rollout=rollout).latest("created_at")
    assert released.after_data["edit_sla_met"] is True


def test_the_head_sends_revisions_and_is_never_asked_by_themselves(world):
    rollout = world.act(world.send(), world.univ_a, "request_edits", "Shorter module 3")
    world.version(rollout)
    with pytest.raises(PermissionDeniedError):
        world.act(rollout, world.head, "submit_to_csi_head")
    detail = world.client(world.head).get(f"/api/v1/rollouts/{rollout.pk}/").data
    assert [a["action"] for a in detail["available_actions"]] == ["send_to_university"]
    rollout = world.act(rollout, world.head, "send_to_university")
    assert rollout.status == RolloutStatus.AWAITING_UNIVERSITY_REVIEW
    assert rollout.released_version.label == "v1"


def test_a_late_revision_is_recorded_as_a_breached_edit_sla(world):
    rollout = world.act(world.send(), world.univ_a, "request_edits", "More practice sets")
    CourseRollout.objects.filter(pk=rollout.pk).update(
        edits_due_at=timezone.now() - timedelta(hours=1))
    world.version(rollout)
    world.act(rollout, world.csi, "submit_to_csi_head")
    world.act(rollout, world.head, "approve_and_send")
    released = AuditLog.objects.filter(rollout=rollout).latest("created_at")
    assert released.after_data["edit_sla_met"] is False


def test_csi_never_records_the_universitys_decision(world):
    rollout = world.send(world.uni_c)
    with pytest.raises(PermissionDeniedError):
        world.act(rollout, world.csi, "approve", on_behalf_of="Dean C")
    rollout = world.act(rollout, world.univ_c, "approve")
    assert rollout.status == RolloutStatus.APPROVED_BY_UNIVERSITY


def test_versions_can_only_change_while_csi_owns_the_rollout(world):
    rollout = world.send()
    with pytest.raises(DomainError) as error:
        world.version(rollout)
    assert error.value.code == "rollout_not_editable"
    with pytest.raises(InvalidTransitionError):
        world.act(rollout, world.csi, "submit_to_csi_head")


def test_a_new_base_keeps_existing_rollouts_pinned_until_switched(world):
    untouched = world.raise_rollout(world.uni_a)
    adapted = world.raise_rollout(world.uni_b)
    world.version(adapted)
    sent = world.send(world.uni_c)
    base_v2 = course_ops.upload_base_version(world.actor(world.csi), world.course,
                                             artifact_url=gdoc("base-v2"), ask_csi_head=True)
    untouched.refresh_from_db()
    assert untouched.current_version == world.base
    course_ops.review_base_version(world.actor(world.head), base_v2, action="approve")
    for rollout in (untouched, adapted, sent):
        rollout.refresh_from_db()
    assert untouched.current_version == world.base
    assert adapted.current_version.label == "v1"
    assert sent.current_version == world.base
    switched = course_ops.switch_rollout_to_latest_base(world.actor(world.csi), untouched)
    assert switched.base_version == base_v2
    assert switched.current_version == base_v2


def test_head_bulk_actions_are_all_or_nothing(world):
    first = world.raise_rollout(world.uni_a)
    sent = world.send(world.uni_b)
    with pytest.raises(InvalidTransitionError):
        rollout_ops.bulk_transition(world.actor(world.head), [first, sent],
                                    action="approve_and_send")
    first.refresh_from_db()
    assert first.status == RolloutStatus.AWAITING_CSI_HEAD


def test_a_reason_comment_does_not_double_notify(world):
    world.act(world.send(), world.univ_a, "request_edits", "Fix module order")
    titles = _unread_titles(world.csi) + _unread_titles(world.head)
    assert titles.count("UA requested edits on PY101 Python") == 2
    assert not any("commented" in title for title in titles)
