"""Stakeholder P1 workflow rules (Dec 2025 handoff)."""

import pytest

from adaptation.constants.enums import RolloutStatus, SlotFeasibilityStatus
from adaptation.domain.slots import compute_slot_feasibility
from adaptation.exceptions import DomainError
from adaptation.interactors import rollouts as rollout_ops
from adaptation.interactors import calendars as calendar_ops
from adaptation.models import UniversityTermCalendar
from adaptation.tests.conftest import gdoc


def test_request_adaptation_assigns_coordinator_when_university_has_none(world):
    world.uni_b.default_coordinator = None
    world.uni_b.save(update_fields=["default_coordinator"])
    rollout = rollout_ops.request_adaptation(
        world.actor(world.univ_b), course=world.course, term=world.term,
    )
    assert rollout.coordinator_id is not None
    assert rollout.coordinator.profile.role in ("csi_admin", "csi_member")


def test_decline_adaptation_requires_reason(world):
    from adaptation.interactors import courses as course_ops

    course = course_ops.create_course(
        world.actor(world.csi), program=world.program, data={"code": "X101", "title": "X"},
    )
    version = course_ops.upload_base_version(
        world.actor(world.csi), course, artifact_url=gdoc("x101"), ask_csi_head=True,
    )
    course_ops.review_base_version(world.actor(world.head), version, action="approve")
    rollout = rollout_ops.request_adaptation(
        world.actor(world.univ_b), course=course, term=world.term,
    )
    with pytest.raises(DomainError) as exc:
        rollout_ops.decline_adaptation_request(world.actor(world.csi), rollout, reason="  ")
    assert exc.value.code == "reason_required"
    rollout_ops.decline_adaptation_request(
        world.actor(world.csi), rollout, reason="Not scheduled this term.",
    )
    rollout.refresh_from_db()
    assert rollout.adaptation_decline_reason == "Not scheduled this term."


def test_send_to_university_after_edits_requires_new_version_or_resend(world):
    rollout = world.send()
    rollout = world.act(rollout, world.univ_a, "request_edits", reason="Fix module order")
    with pytest.raises(DomainError) as exc:
        world.act(rollout, world.csi, "send_to_university")
    assert exc.value.code == "resend_requires_confirmation"
    with pytest.raises(DomainError) as exc:
        rollout_ops.transition_rollout(
            world.actor(world.csi), rollout, action="send_to_university",
            resend_same_version=True, note="",
        )
    assert exc.value.code == "reason_required"
    rollout = rollout_ops.transition_rollout(
        world.actor(world.csi), rollout, action="send_to_university",
        resend_same_version=True, note="Minor wording only; no file change.",
    )
    assert rollout.status == RolloutStatus.AWAITING_UNIVERSITY_REVIEW


def test_handover_to_program_ops_blocks_overflow_without_reason(world):
    world.course.lecture_classes_per_week = 2
    world.course.tutorial_classes_per_week = 1
    world.course.practice_classes_per_week = 1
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
    calendar = UniversityTermCalendar.objects.get(university=rollout.university, term=rollout.term)
    rollout.estimated_slots_required = (compute_slot_feasibility(
        calendar=calendar, course=rollout.course, rollout=rollout, holidays=set(),
    ).total_available_slots or 0) + 12
    rollout.status = RolloutStatus.CSI_SEQUENCE_REVIEW
    rollout.save(update_fields=["estimated_slots_required", "status"])
  # workflow tests use act through API-like path
    feasibility = compute_slot_feasibility(
        calendar=calendar, course=rollout.course, rollout=rollout, holidays=set(),
    )
    assert feasibility.status == SlotFeasibilityStatus.OVERFLOW
    with pytest.raises(DomainError) as exc:
        rollout_ops.transition_rollout(
            world.actor(world.csi), rollout, action="hand_over_to_program_ops", note="",
        )
    assert exc.value.code == "overflow_reason_required"
    rollout_ops.transition_rollout(
        world.actor(world.csi), rollout, action="hand_over_to_program_ops",
        note="BoS approved extra labs for this term.",
    )
    rollout.refresh_from_db()
    assert rollout.slot_overflow_override_reason.startswith("BoS approved")