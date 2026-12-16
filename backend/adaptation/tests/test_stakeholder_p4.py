"""Stakeholder handoff items: archive, LTP, slot owner, content stage, terms calendar."""

import pytest

from adaptation.constants.enums import ContentStage, Role
from adaptation.exceptions import DomainError
from adaptation.interactors import courses as course_ops
from adaptation.interactors import platform_admin as platform_ops
from adaptation.models import UniversityTermCalendar


def test_course_ltp_validation(world):
    csi = world.actor(world.csi)
    with pytest.raises(DomainError) as exc:
        course_ops.create_course(
            csi, program=world.program,
            data={"code": "ZERO", "title": "Zero LTP", "credits": 4,
                  "lecture_classes_per_week": 0, "tutorial_classes_per_week": 0,
                  "practice_classes_per_week": 0},
        )
    assert exc.value.code == "invalid_ltp"


def test_slot_planning_blocked_for_other_coordinator(world):
    other_csi = world._user("csi_alt", Role.CSI_MEMBER)
    rollout = world.send()
    response = world.client(other_csi).patch(
        f"/api/v1/rollouts/{rollout.pk}/slot-planning/",
        {"estimated_slots_required": 40},
        format="json",
    )
    assert response.status_code == 400
    payload = response.data
    code = payload.get("code")
    assert code == "not_rollout_owner"


def test_submit_prod_sequence_advances_content_stage(world):
    rollout = world.send()
    rollout = world.act(rollout, world.univ_a, "approve")
    rollout = world.act(rollout, world.csi, "hand_over_to_content", content_team=world.team)
    rollout.content_stage = ContentStage.PORTAL_LOADING
    rollout.save(update_fields=["content_stage"])
    rollout = world.act(
        rollout, world.content, "submit_prod_sequence",
        prod_sequence_url="https://docs.google.com/spreadsheets/d/test",
    )
    assert rollout.content_stage == ContentStage.PROD_SEQUENCE_PREP


def test_platform_admin_can_archive_course(world):
    course = course_ops.create_course(
        world.actor(world.csi), program=world.program,
        data={"code": "ARCH1", "title": "Archive me", "credits": 3,
              "lecture_classes_per_week": 2, "tutorial_classes_per_week": 0,
              "practice_classes_per_week": 0},
    )
    client = world.client(world.platform)
    assert client.post(f"/api/v1/platform/courses/{course.pk}/archive/").status_code == 204
    codes = [item["code"] for item in client.get("/api/v1/courses/").data]
    assert "ARCH1" not in codes
    assert "PY101" in codes
    course.refresh_from_db()
    assert course.archived_at is not None


def test_adaptation_terms_flag_calendar_ready(world):
    UniversityTermCalendar.objects.filter(university=world.uni_a, term=world.term).delete()
    terms = world.client(world.univ_a).get("/api/v1/terms/?for_adaptation=1").data
    match = next(item for item in terms if item["id"] == str(world.term.pk))
    assert match["adaptation_calendar_ready"] is False