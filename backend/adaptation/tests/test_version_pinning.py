"""Feedback 2.0 #9 — course version pinning (VP-1 … VP-5).

VP-1: Base approve moves base_version + current_version only for first-review rollouts
      with no university-specific CourseVersion rows.
VP-2: Rollouts with a custom upload keep current_version and base_version; UI uses
      newer_base_version_number until a new rollout upload.
VP-3: released_version changes only on send_to_university (and resend rules), not on base approve.
VP-4: Marking edits addressed links addressed_in_version; does not change released_version.
VP-5: University rollout detail exposes released doc via released_version / masked current.
"""

import pytest

from adaptation.interactors import courses as course_ops
from adaptation.interactors import rollouts as rollout_ops
from adaptation.tests.conftest import gdoc


def test_vp1_first_review_without_upload_moves_base_and_current(world):
    """VP-1: pristine rollout tracks newly approved base on current_version."""
    rollout = world.raise_rollout()
    assert rollout.current_version_id == world.base.pk
    base_v2 = world.approved_base(gdoc("base-v2"))
    rollout.refresh_from_db()
    assert rollout.base_version_id == base_v2.pk
    assert rollout.current_version_id == base_v2.pk


def test_vp2_custom_upload_keeps_current_on_base_approve(world):
    """VP-2 / #9: coordinator draft must not be replaced silently."""
    rollout = world.raise_rollout()
    custom = world.version(rollout)
    before_current = custom.pk
    pending = course_ops.upload_base_version(
        world.actor(world.csi), world.course, artifact_url=gdoc("base-v2"), ask_csi_head=True,
    )
    course_ops.review_base_version(world.actor(world.head), pending, action="approve")
    rollout.refresh_from_db()
    assert rollout.current_version_id == before_current
    assert rollout.current_version.rollout_id == rollout.pk
    data = world.client(world.csi).get(f"/api/v1/rollouts/{rollout.pk}/").data
    assert data["newer_base_version_number"] == 2


def test_vp3_released_unchanged_on_base_approve(world):
    """VP-3: university-facing pin is released_version until CSI sends again."""
    rollout = world.send()
    released_id = rollout.released_version_id
    assert released_id is not None
    world.approved_base(gdoc("base-after-send"))
    rollout.refresh_from_db()
    assert rollout.released_version_id == released_id


def test_vp4_addressed_version_does_not_change_released(world):
    """VP-4: closing edit rounds does not republish to the university."""
    rollout = world.send()
    released_id = rollout.released_version_id
    world.act(rollout, world.univ_a, "request_edits", "Add lab")
    fix = world.version(rollout)
    edit = rollout.requested_edits.get()
    rollout_ops.mark_requested_edit(
        world.actor(world.csi), edit, done=True, addressed_in_version_id=fix.pk,
    )
    rollout.refresh_from_db()
    assert rollout.released_version_id == released_id


def test_vp5_university_sees_released_not_coordinator_draft(world):
    """VP-5: after send, university current_version in API is the released pin."""
    rollout = world.act(world.send(), world.univ_a, "request_edits", "Tweak intro")
    world.version(rollout)
    rollout.refresh_from_db()
    data = world.client(world.univ_a).get(f"/api/v1/rollouts/{rollout.pk}/").data
    assert str(data["current_version"]["id"]) == str(rollout.released_version_id)
    assert str(data["current_version"]["id"]) != str(rollout.current_version_id)


@pytest.mark.skip(reason="Release D5 #42 — batch-scoped base pinning (VP-D1…D3) not implemented yet")
def test_vp_d1_batch_curriculum_pins_base(world):
    """VP-D1: BatchCurriculumRow records approved base per batch-sem-course."""
    raise NotImplementedError


@pytest.mark.skip(reason="Release D5 #42 — batch-scoped base pinning (VP-D1…D3) not implemented yet")
def test_vp_d2_base_approve_respects_batch_scope(world):
    """VP-D2: auto-apply new base only when rollout batch-sem matches curriculum row."""
    raise NotImplementedError


def test_batch_semester_feature_flag_defaults_off():
    """Cutover gate: batch-sem UI stays off until BATCH_SEMESTER_ENABLED is set."""
    from adaptation.constants.feature_flags import BATCH_SEMESTER_ENABLED

    assert BATCH_SEMESTER_ENABLED is False