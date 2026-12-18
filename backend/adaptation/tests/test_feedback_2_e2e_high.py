"""E2E report Dec 2026 — high-priority regressions (#1–#5)."""

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from freezegun import freeze_time

from adaptation.constants.enums import RolloutStatus
from adaptation.exceptions import DomainError
from adaptation.interactors import rollouts as rollout_ops
from adaptation.tests.conftest import gdoc

IST = ZoneInfo("Asia/Kolkata")
SHEETS = "https://docs.google.com/spreadsheets/d/abc123/edit"
DOC_LINK = "https://docs.google.com/document/d/not-a-sheet/edit"


def test_report_1_api_accepts_resend_same_version_after_edits(world):
    """#1: transition API must not drop resend_same_version (serializer field)."""
    rollout = world.send()
    world.act(rollout, world.univ_a, "request_edits", "Fix module order")
    client = world.client(world.csi)
    response = client.post(
        f"/api/v1/rollouts/{rollout.pk}/transition/",
        {
            "action": "send_to_university",
            "reason": "Wording unchanged; resending for university records.",
            "resend_same_version": True,
        },
        format="json",
    )
    assert response.status_code == 200
    assert response.data["status"] == RolloutStatus.AWAITING_UNIVERSITY_REVIEW


def test_report_2_sla_due_11_59_two_working_days_from_request(world):
    """#2: MRU-style due date — 16 Dec request → 18 Dec 11:59 IST."""
    rollout = world.send()
    requested = datetime(2026, 12, 16, 11, 59, tzinfo=IST)
    with freeze_time(requested):
        rollout = world.act(rollout, world.univ_a, "request_edits", "Update labs")
    assert rollout.edits_due_at == datetime(2026, 12, 18, 11, 59, tzinfo=IST)


def test_report_3_prod_sequence_must_be_google_sheets(world):
    """#3: reject non-spreadsheet URLs."""
    rollout = world.raise_rollout()
    rollout = world.act(rollout, world.head, "approve_and_send")
    rollout = world.act(rollout, world.univ_a, "approve", "OK")
    rollout = world.act(rollout, world.csi, "hand_over_to_content", content_team=world.team)
    with pytest.raises(DomainError) as exc:
        rollout_ops.transition_rollout(
            world.actor(world.content), rollout, action="submit_prod_sequence",
            prod_sequence_url=DOC_LINK, estimated_slots_required=10,
        )
    assert exc.value.code == "invalid_prod_sequence_url"


def test_report_3_negative_slots_rejected_by_api(world):
    rollout = world.raise_rollout()
    client = world.client(world.csi)
    response = client.post(
        f"/api/v1/rollouts/{rollout.pk}/transition/",
        {"action": "submit_prod_sequence", "prod_sequence_url": SHEETS, "estimated_slots_required": -5},
        format="json",
    )
    assert response.status_code == 400


def test_report_4_handover_requires_slot_estimate(world):
    """#4: cannot hand over without estimated_slots_required."""
    rollout = world.raise_rollout()
    rollout = world.act(rollout, world.head, "approve_and_send")
    rollout = world.act(rollout, world.univ_a, "approve", "OK")
    rollout = world.act(rollout, world.csi, "hand_over_to_content", content_team=world.team)
    rollout = rollout_ops.transition_rollout(
        world.actor(world.content), rollout, action="submit_prod_sequence",
        prod_sequence_url=SHEETS, estimated_slots_required=40,
    )
    rollout.estimated_slots_required = None
    rollout.save(update_fields=["estimated_slots_required"])
    with pytest.raises(DomainError) as exc:
        rollout_ops.transition_rollout(
            world.actor(world.csi), rollout, action="hand_over_to_program_ops",
        )
    assert exc.value.code == "slot_estimate_required"


def test_report_6_submit_to_head_requires_resend_or_new_version(world):
    """#6: Head path matches direct send after university edits."""
    rollout = world.send()
    world.act(rollout, world.univ_a, "request_edits", "Tweak")
    with pytest.raises(DomainError) as exc:
        world.act(rollout, world.csi, "submit_to_csi_head")
    assert exc.value.code == "resend_requires_confirmation"


def test_report_5_archived_test_course_hidden_from_university(world):
    """#5: archived courses do not appear in university catalog."""
    from adaptation.interactors import courses as course_ops
    from adaptation.interactors import platform_admin as platform_ops

    course = course_ops.create_course(
        world.actor(world.csi), program=world.program,
        data={"code": "DSA202", "title": "Testing"},
    )
    course_ops.upload_base_version(world.actor(world.csi), course, artifact_url=gdoc("dsa202"))
    rollout_ops.raise_for_approval(
        world.actor(world.csi), course=course, term=world.term, universities=[world.uni_a],
    )
    platform_ops.archive_course(world.actor(world.platform), course)
    listed = world.client(world.univ_a).get("/api/v1/courses/").data
    assert not any(item["code"] == "DSA202" for item in listed)