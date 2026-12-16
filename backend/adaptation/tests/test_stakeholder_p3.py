"""Stakeholder P3 fixes (resend timestamp, etc.)."""

from datetime import timedelta
from unittest.mock import patch

from adaptation.interactors import rollouts as rollout_ops


def test_resend_updates_sent_to_university_at(world):
    rollout = world.send()
    first_sent = rollout.sent_to_university_at
    assert first_sent is not None
    rollout = world.act(rollout, world.univ_a, "request_edits", reason="Update intro")
    later = first_sent + timedelta(days=1)
    with patch("django.utils.timezone.now", return_value=later):
        rollout = rollout_ops.transition_rollout(
            world.actor(world.csi),
            rollout,
            action="send_to_university",
            resend_same_version=True,
            note="Clarified intro only; same file.",
        )
    rollout.refresh_from_db()
    assert rollout.sent_to_university_at == later