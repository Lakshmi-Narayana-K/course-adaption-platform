"""Regression checklist from Dec 15 stakeholder handoff (automated subset)."""

from adaptation.constants.enums import SlotFeasibilityStatus
from adaptation.domain.slots import compute_slot_feasibility
from adaptation.interactors import calendars as calendar_ops
from adaptation.models import UniversityTermCalendar
from django.conf import settings


def test_regression_demo_login_is_configurable():
    assert hasattr(settings, "DEMO_LOGIN_ENABLED")


def test_regression_w1_overflow_handover(world):
    from adaptation.interactors import rollouts as rollout_ops
    from adaptation.exceptions import DomainError
    from adaptation.constants.enums import RolloutStatus
    import pytest

    world.course.lecture_classes_per_week = 2
    world.course.save()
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
    rollout = world.raise_rollout()
    calendar = UniversityTermCalendar.objects.get(university=world.uni_a, term=world.term)
    rollout.estimated_slots_required = (compute_slot_feasibility(
        calendar=calendar, course=world.course, rollout=rollout, holidays=set(),
    ).total_available_slots or 0) + 20
    rollout.status = RolloutStatus.CSI_SEQUENCE_REVIEW
    rollout.save()
    with pytest.raises(DomainError) as exc:
        rollout_ops.transition_rollout(
            world.actor(world.csi), rollout, action="hand_over_to_program_ops", note="",
        )
    assert exc.value.code == "overflow_reason_required"


def test_regression_d2_slot_estimate_missing(world):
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
    world.course.save()
    rollout = world.raise_rollout()
    calendar = UniversityTermCalendar.objects.get(university=world.uni_a, term=world.term)
    result = compute_slot_feasibility(
        calendar=calendar, course=world.course, rollout=rollout, holidays=set(),
    )
    assert result.status == SlotFeasibilityStatus.ESTIMATE_MISSING


def test_regression_access_boundaries(world):
    rollout_a = world.raise_rollout()
    assert world.client(world.univ_b).get(f"/api/v1/rollouts/{rollout_a.pk}/").status_code == 404