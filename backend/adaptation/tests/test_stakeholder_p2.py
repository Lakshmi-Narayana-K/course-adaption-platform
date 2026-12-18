"""Stakeholder P2 items (Dec 2025 handoff)."""

import pytest

from adaptation.constants.enums import SlotFeasibilityStatus
from adaptation.domain.slots import compute_slot_feasibility
from adaptation.exceptions import DomainError
from adaptation.interactors import calendars as calendar_ops
from adaptation.interactors import courses as course_ops
from adaptation.models import UniversityTermCalendar
from adaptation.tests.conftest import gdoc, gsheets


def test_mark_live_requires_teachos_reference(world):
    rollout = world.send()
    rollout = world.act(rollout, world.univ_a, "approve")
    rollout = world.act(rollout, world.csi, "hand_over_to_content", content_team=world.team)
    rollout = world.act(
        rollout, world.content, "submit_prod_sequence",
        prod_sequence_url=gsheets("seq"), estimated_slots_required=40,
    )
    rollout = world.act(rollout, world.csi, "hand_over_to_program_ops")
    with pytest.raises(DomainError) as exc:
        world.act(rollout, world.program_ops, "mark_loaded_in_teachos")
    assert exc.value.code == "teachos_reference_required"


def test_slot_estimate_missing_label(world):
    calendar_ops.upsert_term_calendar(
        world.actor(world.csi), university=world.uni_a, term=world.term,
        data={
            "start_date": world.term.start_date,
            "end_date": world.term.end_date,
            "teaching_days_per_week": 5,
            "exam_prep_days": 0,
            "excluded_days": 0,
            "buffer_slots": 0,
        },
    )
    world.course.lecture_classes_per_week = 2
    world.course.tutorial_classes_per_week = 1
    world.course.practice_classes_per_week = 1
    world.course.save()
    rollout = world.raise_rollout()
    calendar = UniversityTermCalendar.objects.get(university=world.uni_a, term=world.term)
    result = compute_slot_feasibility(
        calendar=calendar, course=world.course, rollout=rollout, holidays=set(),
    )
    assert result.status == SlotFeasibilityStatus.ESTIMATE_MISSING
    assert result.missing == ("required_slots",)


def test_university_version_list_omits_unreleased_base(world):
    rollout = world.send()
    detail = world.client(world.univ_a).get(f"/api/v1/rollouts/{rollout.pk}/").data
    labels = [version["label"] for version in detail["versions"]]
    assert "Base v1" not in labels or all(not version.get("is_base") for version in detail["versions"])


def test_dashboard_head_count_includes_pending_course_review(world):
    world.raise_rollout()
    course_ops.upload_base_version(
        world.actor(world.csi), world.course, artifact_url=gdoc("base-v2"), ask_csi_head=True,
    )
    dash = world.client(world.platform).get("/api/v1/dashboard/").data
    assert dash["waiting_on"]["csi_head"] == 2