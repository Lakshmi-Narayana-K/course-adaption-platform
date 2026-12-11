import pytest

from adaptation.constants.enums import RolloutStatus, Visibility
from adaptation.exceptions import DomainError, PermissionDeniedError
from adaptation.interactors import rollouts as rollout_ops
from adaptation.models import CommunicationEntry, RequestedEdit
from adaptation.tests.test_content_team import BETA, PROD, _notifications, _ready


def _shared(world):
    return world.act(_ready(world), world.csi, "share_beta_with_university")


def _detail(world, user, rollout):
    return world.client(user).get(f"/api/v1/rollouts/{rollout.pk}/").data


def test_university_beta_changes_reach_csi_and_the_content_team(world):
    rollout = world.act(_shared(world), world.univ_a, "request_beta_changes",
                        edits=["Lab 2 has no data set", "Typos on slide 4"])
    assert rollout.status == RolloutStatus.BETA_CHANGES_REQUESTED
    assert rollout.beta_approved_at is None
    for user in (world.csi, world.content):
        assert any("requested changes to the beta" in title for title in _notifications(user))
    rollout_ops.add_requested_edits(world.actor(world.univ_a), rollout, edits=["Add a quiz"])
    assert any("added more edits" in title for title in _notifications(world.content))

    content_view = _detail(world, world.content, rollout)["requests"][0]
    assert (content_view["about"], content_view["requested_by"], content_view["state"]) == (
        "beta", "university", "open")
    assert [e["description"] for e in content_view["edits"]] == [
        "Lab 2 has no data set", "Typos on slide 4", "Add a quiz"]
    assert CommunicationEntry.objects.get(
        rollout=rollout, body__startswith="Requested beta changes").visibility == (
        Visibility.EXTERNAL)

    first = RequestedEdit.objects.filter(rollout=rollout).order_by("created_at").first()
    rollout_ops.mark_requested_edit(world.actor(world.csi), first, done=True)
    assert _detail(world, world.univ_a, rollout)["requests"][0]["edits"][0]["done"] is None

    rollout = world.act(rollout, world.csi, "request_content_fixes", "Please fix lab 2 and slide 4")
    rollout = world.act(rollout, world.content, "ready_for_testing", **BETA)
    assert "push_to_production" not in [
        a["action"] for a in _detail(world, world.content, rollout)["available_actions"]]
    with pytest.raises(DomainError) as error:
        world.act(rollout, world.content, "push_to_production", **PROD)
    assert error.value.code == "beta_approval_required"

    world.act(rollout, world.csi, "share_beta_with_university")
    university_round = _detail(world, world.univ_a, rollout)["requests"][0]
    assert university_round["state"] == "addressed"
    assert [e["done"] for e in university_round["edits"]] == [True, False, False]


def test_production_waits_for_the_university_beta_approval(world):
    rollout = _shared(world)
    with pytest.raises(DomainError):
        world.act(rollout, world.content, "push_to_production", **PROD)
    with pytest.raises(PermissionDeniedError):
        world.act(rollout, world.csi, "approve_beta")
    rollout = world.act(rollout, world.univ_a, "approve_beta")
    assert rollout.status == RolloutStatus.BETA_APPROVED_BY_UNIVERSITY
    assert "PY101 Python" in next(
        title for title in _notifications(world.content) if "push it to production" in title)
    rollout = world.act(rollout, world.content, "push_to_production", **PROD)
    assert rollout.status == RolloutStatus.PRODUCTION_CHECK

    rollout = world.act(rollout, world.csi, "request_content_fixes", "Broken video on prod")
    rollout = world.act(rollout, world.content, "push_to_production", **PROD)
    assert rollout.status == RolloutStatus.PRODUCTION_CHECK


def test_csi_records_an_offline_beta_approval_the_university_can_see(world):
    rollout = _shared(world)
    with pytest.raises(PermissionDeniedError):
        world.act(rollout, world.univ_a, "record_beta_approval", "Approved")
    with pytest.raises(DomainError):
        world.act(rollout, world.csi, "record_beta_approval")
    rollout = world.act(rollout, world.csi, "record_beta_approval",
                        "Dr. Rao approved it on today's call")
    assert rollout.status == RolloutStatus.BETA_APPROVED_BY_UNIVERSITY
    comments = world.client(world.univ_a).get("/api/v1/communications/",
                                              {"rollout": rollout.pk}).data
    assert [c["body"] for c in comments] == [
        "Recorded the university's beta approval: Dr. Rao approved it on today's call"]
