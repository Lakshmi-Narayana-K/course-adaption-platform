import pytest

from adaptation.exceptions import DomainError
from adaptation.interactors import bos_delivery, rollouts as rollout_ops
from adaptation.tests.conftest import gsheets


def _live_rollout(world):
    rollout = world.send(world.uni_a)
    rollout = world.act(rollout, world.univ_a, "approve")
    rollout = world.act(rollout, world.csi, "hand_over_to_content", content_team=world.team)
    rollout = world.act(
        rollout, world.content, "submit_prod_sequence",
        prod_sequence_url=gsheets("prod"), estimated_slots_required=40,
    )
    rollout = world.act(rollout, world.csi, "hand_over_to_program_ops")
    return world.act(rollout, world.program_ops, "mark_loaded_in_teachos", teachos_reference="TeachOS #TEST")


def test_rollout_list_search_matches_course_code(world):
    world.raise_rollout(world.uni_a)
    client = world.client(world.csi)
    all_rows = client.get("/api/v1/rollouts/").data
    assert len(all_rows) >= 1
    hits = client.get("/api/v1/rollouts/", {"search": "PY101"}).data
    assert len(hits) >= 1
    assert all("PY101" in row["course"]["code"] for row in hits)
    empty = client.get("/api/v1/rollouts/", {"search": "NO_SUCH_COURSE_XYZ"}).data
    assert empty == []


def test_deviation_update_delete_and_live_requires_bos(world):
    rollout = world.send(world.uni_a)
    rollout = world.act(rollout, world.univ_a, "approve")
    deviation = bos_delivery.add_deviation(
        world.actor(world.csi),
        rollout,
        category="content",
        summary="Dropped recursion unit",
        differs_from_base="One fewer week on trees",
        bos_reason="",
    )
    rollout = world.act(rollout, world.csi, "hand_over_to_content", content_team=world.team)
    rollout = world.act(
        rollout, world.content, "submit_prod_sequence",
        prod_sequence_url=gsheets("prod"), estimated_slots_required=40,
    )
    rollout = world.act(rollout, world.csi, "hand_over_to_program_ops")
    with pytest.raises(DomainError) as error:
        world.act(rollout, world.program_ops, "mark_loaded_in_teachos", teachos_reference="Ref-1")
    assert error.value.code == "deviation_bos_required"

    client = world.client(world.csi)
    patch = client.patch(
        f"/api/v1/rollouts/{rollout.pk}/deviations/{deviation.pk}/",
        {"bos_reason": "BoS approved tailored track"},
        format="json",
    )
    assert patch.status_code == 200
    live = world.act(rollout, world.program_ops, "mark_loaded_in_teachos", teachos_reference="Ref-1")
    assert live.status == "live"

    another = bos_delivery.add_deviation(
        world.actor(world.csi),
        live,
        category="assessment",
        summary="Extra quiz",
        differs_from_base="Weekly quiz",
        bos_reason="Minutes item 3",
    )
    deleted = client.delete(f"/api/v1/rollouts/{live.pk}/deviations/{another.pk}/")
    assert deleted.status_code == 204
    live.refresh_from_db()
    assert not live.deviations.filter(pk=another.pk).exists()


def test_delivery_feedback_triage(world):
    rollout = _live_rollout(world)
    feedback = bos_delivery.log_delivery_feedback(
        world.actor(world.csi), rollout, channel="in_app", body="Lab VPN down",
    )
    response = world.client(world.csi).patch(
        f"/api/v1/delivery/feedback/{feedback.pk}/",
        {"status": "csi_reviewing", "owner_id": world.csi.pk},
        format="json",
    )
    assert response.status_code == 200
    assert response.data["status"] == "csi_reviewing"
    assert response.data["owner"]["id"] == world.csi.pk


def test_mark_edit_links_version(world):
    rollout = world.act(world.send(world.uni_a), world.univ_a, "request_edits", reason="", edits=["Add capstone"])
    version = world.version(rollout)
    edit = rollout.requested_edits.first()
    rollout_ops.mark_requested_edit(
        world.actor(world.csi), edit, done=True, addressed_in_version_id=version.pk,
    )
    detail = world.client(world.csi).get(f"/api/v1/rollouts/{rollout.pk}/").data
    linked = detail["requests"][0]["edits"][0]["addressed_in_version"]
    assert linked is not None
    assert str(linked["id"]) == str(version.pk)