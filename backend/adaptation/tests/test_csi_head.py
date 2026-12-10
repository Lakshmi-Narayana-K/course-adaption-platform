import pytest

from adaptation.constants.enums import ChangeRequestStatus, RolloutStatus
from adaptation.exceptions import DomainError, PermissionDeniedError
from adaptation.interactors import change_requests as cr_ops
from adaptation.interactors import rollouts as rollout_ops
from adaptation.models import Notification


def _rollout_move(world, user, rollout, action, **kwargs):
    return rollout_ops.transition_rollout(world.actor(user), rollout, action=action, **kwargs)


def _cr_move(world, user, change_request, action, **kwargs):
    return cr_ops.transition_change_request(world.actor(user), change_request, action=action,
                                            **kwargs)


def _titles(user):
    return list(Notification.objects.filter(recipient=user).order_by("created_at")
                .values_list("title", flat=True))


# ------------------------------------------------------------------ sharing


def test_a_coordinator_share_stays_hidden_until_the_head_approves(world):
    rollout = world.share(pending=True)
    assert rollout.status == RolloutStatus.PENDING_APPROVAL
    univ = world.client(world.univ_a)
    assert univ.get(f"/api/v1/rollouts/{rollout.pk}/").status_code == 404
    assert univ.get("/api/v1/courses/").data == []
    assert univ.get(f"/api/v1/versions/{world.base.pk}/").status_code == 404
    assert _titles(world.head) == ["PY101 for UA (T1) is waiting for your approval to share"]
    assert _titles(world.univ_a) == []

    with pytest.raises(PermissionDeniedError):
        _rollout_move(world, world.csi, rollout, "approve_share")
    rollout = _rollout_move(world, world.head, rollout, "approve_share")
    assert rollout.status == RolloutStatus.SHARED
    assert rollout.shared_at is not None
    assert univ.get(f"/api/v1/rollouts/{rollout.pk}/").status_code == 200
    assert _titles(world.univ_a) == ["PY101 Python has been shared with you"]
    assert _titles(world.csi) == ["CSI Head approved sharing PY101 for UA (T1)"]
    assert not Notification.objects.filter(recipient=world.head, read_at__isnull=True).exists()


def test_a_sent_back_share_needs_a_reason_and_can_be_resubmitted(world):
    rollout = world.share(pending=True)
    with pytest.raises(DomainError, match="reason is required"):
        _rollout_move(world, world.head, rollout, "send_back_share")
    rollout = _rollout_move(world, world.head, rollout, "send_back_share", note="Wrong term")
    assert rollout.status == RolloutStatus.SENT_BACK
    assert _titles(world.csi) == ["CSI Head sent back sharing PY101 for UA (T1)"]

    resubmitted = world.share(pending=True)
    assert resubmitted.pk == rollout.pk
    assert resubmitted.status == RolloutStatus.PENDING_APPROVAL
    assert world.client(world.univ_a).get(f"/api/v1/rollouts/{rollout.pk}/").status_code == 404


def test_a_sent_back_share_can_be_resubmitted_from_the_rollout(world):
    rollout = _rollout_move(world, world.head, world.share(pending=True), "send_back_share",
                            note="Wrong term")
    rollout = _rollout_move(world, world.csi, rollout, "resubmit_share")
    assert rollout.status == RolloutStatus.PENDING_APPROVAL
    assert _titles(world.head)[-1] == "PY101 for UA (T1) was resubmitted for your approval"
    rollout = _rollout_move(world, world.head, _rollout_move(
        world, world.head, rollout, "send_back_share", note="Still wrong"), "resubmit_share")
    assert rollout.status == RolloutStatus.SHARED
    assert _titles(world.univ_a) == ["PY101 Python has been shared with you"]
    audit = world.client(world.univ_a).get(f"/api/v1/audit-logs/?rollout={rollout.pk}").data
    assert [(entry["event_type"], entry["from_status"]) for entry in audit] == [("shared", "")]


def test_the_heads_own_share_goes_straight_to_the_university(world):
    rollout = rollout_ops.share_course(world.actor(world.head), course=world.course,
                                       term=world.term, universities=[world.uni_a])[0]
    assert rollout.status == RolloutStatus.SHARED
    assert rollout.audit_logs.get().event_type == "shared"
    assert _titles(world.univ_a) == ["PY101 Python has been shared with you"]


def test_sharing_twice_is_still_refused(world):
    world.share()
    with pytest.raises(DomainError, match="already shared"):
        world.share()


# --------------------------------------------------------- change requests


def test_a_version_waiting_for_the_head_looks_open_to_the_university(world):
    change_request = world.change_request(world.share(), user=world.univ_a)
    change_request = world.send_for_review(change_request, pending=True)
    assert change_request.status == ChangeRequestStatus.PENDING_APPROVAL
    assert change_request.resolved_in_version is not None

    seen = world.client(world.univ_a).get(f"/api/v1/change-requests/{change_request.pk}/").data
    assert seen["status"] == "open"
    assert seen["resolved_in_version"] is None
    assert seen["available_actions"] == []
    with pytest.raises(DomainError):
        _cr_move(world, world.univ_a, change_request, "accept")

    change_request = _cr_move(world, world.head, change_request, "send_back",
                              reason="Module order is still wrong")
    assert change_request.status == ChangeRequestStatus.OPEN
    assert change_request.resolved_in_version is None
    assert _titles(world.csi)[-1] == f"CSI Head sent back {change_request.reference_code}"
    audit = world.client(world.univ_a).get(
        f"/api/v1/audit-logs/?change_request={change_request.pk}").data
    assert [entry["event_type"] for entry in audit] == ["created"]


def test_a_rejection_waits_for_the_head_and_its_reason_stays_hidden(world):
    change_request = world.change_request(world.share(), user=world.univ_a)
    change_request = _cr_move(world, world.csi, change_request, "reject", reason="Out of scope")
    seen = world.client(world.univ_a).get(f"/api/v1/change-requests/{change_request.pk}/").data
    assert (seen["status"], seen["resolution_reason"]) == ("open", "")
    assert _titles(world.univ_a) == ["PY101 Python has been shared with you"]

    change_request = _cr_move(world, world.head, change_request, "approve_rejection")
    assert change_request.status == ChangeRequestStatus.REJECTED
    seen = world.client(world.univ_a).get(f"/api/v1/change-requests/{change_request.pk}/").data
    assert (seen["status"], seen["resolution_reason"]) == ("rejected", "Out of scope")
    assert _titles(world.univ_a)[-1] == f"{change_request.reference_code} was rejected"
    audit = world.client(world.univ_a).get(
        f"/api/v1/audit-logs/?change_request={change_request.pk}").data
    assert [(entry["event_type"], entry["from_status"]) for entry in audit] == [
        ("created", ""), ("status_changed:reject", "open"),
    ]


def test_available_actions_tell_the_coordinator_what_needs_the_head(world):
    change_request = world.change_request(world.share(), user=world.univ_a)
    world.version(change_request.rollout)

    def reject_action(user):
        actions = world.client(user).get(
            f"/api/v1/change-requests/{change_request.pk}/").data["available_actions"]
        return next(a for a in actions if a["action"] == "reject")

    assert reject_action(world.csi)["to_state"] == "rejection_pending"
    assert reject_action(world.csi)["needs_head_approval"] is True
    assert reject_action(world.head)["to_state"] == "rejected"
    assert reject_action(world.head)["needs_head_approval"] is False


def test_the_head_can_be_picked_as_owner(world):
    response = world.client(world.csi).get("/api/v1/users/")
    assert {user["username"] for user in response.data} == {"csi", "head"}


# ------------------------------------------------------------ notifications


def test_the_inbox_counts_unread_and_marks_items_read(world):
    change_request = world.change_request(world.share(), user=world.univ_a)
    world.send_for_review(change_request)
    client = world.client(world.univ_a)

    inbox = client.get("/api/v1/notifications/").data
    assert inbox["unread_count"] == 2
    assert [item["title"] for item in inbox["results"]] == [
        f"{change_request.reference_code} is ready for your review",
        "PY101 Python has been shared with you",
    ]
    first = inbox["results"][0]["id"]
    assert client.post("/api/v1/notifications/read/", {"ids": [first]},
                       format="json").data == {"marked_read": 1}
    assert client.get("/api/v1/notifications/").data["unread_count"] == 1
    assert client.post("/api/v1/notifications/read/", {}, format="json").data == {
        "marked_read": 1,
    }
    assert world.client(world.univ_b).get("/api/v1/notifications/").data == {
        "unread_count": 0, "results": [],
    }


def test_nobody_is_notified_about_their_own_action(world):
    change_request = world.change_request(world.share(), user=world.univ_a)
    assert _titles(world.csi) == [
        "CSI Head approved sharing PY101 for UA (T1)",
        f"UA raised {change_request.reference_code}",
    ]
    world.change_request(change_request.rollout, user=world.csi)
    assert len(_titles(world.csi)) == 2
