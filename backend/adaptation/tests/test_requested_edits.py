import pytest

from adaptation.constants.enums import RolloutStatus
from adaptation.exceptions import DomainError, PermissionDeniedError
from adaptation.interactors import rollouts as rollout_ops
from adaptation.models import Notification


def _requested(world, *edits):
    return world.act(world.send(), world.univ_a, "request_edits", edits=list(edits))


def _rounds(world, user, rollout):
    return world.client(user).get(f"/api/v1/rollouts/{rollout.pk}/").data["requests"]


def test_the_university_lists_any_number_of_edits(world):
    rollout = _requested(world, "Add Unit 5 on recursion", " ", "Shorter labs", "Week 3 quiz")
    assert rollout.status == RolloutStatus.EDITS_REQUESTED_BY_UNIVERSITY
    round_ = _rounds(world, world.csi, rollout)[0]
    assert round_["reason"] == "1. Add Unit 5 on recursion\n2. Shorter labs\n3. Week 3 quiz"
    assert [e["description"] for e in round_["edits"]] == [
        "Add Unit 5 on recursion", "Shorter labs", "Week 3 quiz"]
    detail = Notification.objects.get(recipient=world.csi, title__contains="requested edits").detail
    assert "“1. Add Unit 5 on recursion 2. Shorter labs 3. Week 3 quiz”" in detail


def test_a_plain_reason_still_becomes_one_edit(world):
    rollout = world.act(world.send(), world.univ_a, "request_edits", "Shorter labs")
    assert [e["description"] for e in _rounds(world, world.csi, rollout)[0]["edits"]] == [
        "Shorter labs"]
    with pytest.raises(DomainError):
        world.act(world.send(world.uni_b), world.univ_b, "request_edits", edits=[" "])


def test_the_university_adds_edits_while_csi_revises(world):
    rollout = _requested(world, "Shorter labs")
    actor = world.actor(world.univ_a)
    rollout_ops.add_requested_edits(actor, rollout, edits=["Add a capstone", ""])
    edits = _rounds(world, world.univ_a, rollout)[0]["edits"]
    assert [(e["description"], e["added_later"]) for e in edits] == [
        ("Shorter labs", False), ("Add a capstone", True)]
    assert "UA added more edits on PY101 Python" in {
        n.title for n in Notification.objects.filter(recipient=world.csi)}
    with pytest.raises(DomainError) as error:
        rollout_ops.add_requested_edits(actor, rollout, edits=[" "])
    assert error.value.code == "edits_required"
    with pytest.raises(PermissionDeniedError):
        rollout_ops.add_requested_edits(world.actor(world.csi), rollout, edits=["x"])


def test_csi_ticks_edits_and_the_university_sees_them_with_the_revision(world):
    rollout = _requested(world, "Shorter labs", "Add a capstone")
    first, second = rollout.requested_edits.all()
    client = world.client(world.csi)
    response = client.post(f"/api/v1/rollouts/{rollout.pk}/edits/{first.pk}/", {"done": True},
                           format="json")
    assert [e["done"] for e in response.data["requests"][0]["edits"]] == [True, False]
    assert [e["done"] for e in _rounds(world, world.univ_a, rollout)[0]["edits"]] == [None, None]
    assert world.client(world.univ_a).post(
        f"/api/v1/rollouts/{rollout.pk}/edits/{second.pk}/", {"done": True},
        format="json").status_code == 403

    world.version(rollout)
    rollout = world.act(rollout, world.csi, "send_to_university")
    round_ = _rounds(world, world.univ_a, rollout)[0]
    assert round_["state"] == "addressed"
    assert [e["done"] for e in round_["edits"]] == [True, False]
    with pytest.raises(DomainError) as error:
        rollout_ops.mark_requested_edit(world.actor(world.csi), second, done=True)
    assert error.value.code == "request_closed"
    with pytest.raises(DomainError) as error:
        rollout_ops.add_requested_edits(world.actor(world.univ_a), rollout, edits=["More"])
    assert error.value.code == "no_open_request"
    assert "requested_edit_marked" not in [e["event_type"] for e in world.client(
        world.univ_a).get("/api/v1/audit-logs/", {"rollout": rollout.pk}).data]
