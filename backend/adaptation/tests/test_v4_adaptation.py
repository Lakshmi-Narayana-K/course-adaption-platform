"""University-initiated adaptation, BoS registers, and delivery feedback."""

from adaptation.constants.enums import RolloutStatus
from adaptation.interactors import bos_delivery, rollouts as rollout_ops
from adaptation.interactors import courses as course_ops
from adaptation.models import CourseRollout, UniversityRequirement
from adaptation.tests.conftest import gdoc, gsheets


def _second_course(world, code: str):
    course = course_ops.create_course(
        world.actor(world.csi), program=world.program,
        data={"code": code, "title": f"Course {code}"},
    )
    version = course_ops.upload_base_version(
        world.actor(world.csi), course, artifact_url=gdoc(code), ask_csi_head=True,
    )
    course_ops.review_base_version(world.actor(world.head), version, action="approve")
    return course


def test_university_requests_adaptation(world):
    univ = world.actor(world.univ_b)
    rollout = rollout_ops.request_adaptation(
        univ, course=world.course, term=world.term, note="Council approved Python.",
    )
    assert rollout.status == RolloutStatus.ADAPTATION_REQUESTED
    assert rollout.initiated_by_side == "university"
    assert rollout.adaptation_request_note == "Council approved Python."


def test_csi_accepts_adaptation_request(world):
    univ = world.actor(world.univ_b)
    course = _second_course(world, "DB201")
    rollout = rollout_ops.request_adaptation(univ, course=course, term=world.term)
    rollout = world.act(rollout, world.csi, "accept_adaptation_request")
    rollout.refresh_from_db()
    assert rollout.status == RolloutStatus.PREPARING_FOR_UNIVERSITY


def test_decline_adaptation_request(world):
    univ = world.actor(world.univ_b)
    course = _second_course(world, "WEB301")
    rollout = rollout_ops.request_adaptation(univ, course=course, term=world.term)
    rollout_ops.decline_adaptation_request(world.actor(world.csi), rollout, reason="Not this term")
    rollout.refresh_from_db()
    assert rollout.status == RolloutStatus.ADAPTATION_DECLINED


def test_university_requirements(world):
    actor = world.actor(world.univ_b)
    req = bos_delivery.create_requirement(
        actor,
        world.uni_b,
        category="assessment",
        title="Continuous assessment",
        body="40% internal, 60% end-sem.",
    )
    assert UniversityRequirement.objects.filter(pk=req.pk, university=world.uni_b).exists()
    listed = bos_delivery.list_requirements(actor, world.uni_b)
    assert any(item.title == "Continuous assessment" for item in listed)


def test_delivery_feedback_on_live_rollout(world):
    rollout = world.send(world.uni_a)
    rollout = world.act(rollout, world.univ_a, "approve")
    rollout = world.act(
        rollout, world.csi, "hand_over_to_content", content_team=world.team,
    )
    rollout = world.act(
        rollout, world.content, "submit_prod_sequence",
        prod_sequence_url=gsheets("prod"), estimated_slots_required=40,
    )
    rollout = world.act(rollout, world.csi, "hand_over_to_program_ops")
    rollout = world.act(
        rollout, world.program_ops, "mark_loaded_in_teachos", teachos_reference="TeachOS #TEST",
    )
    feedback = bos_delivery.log_delivery_feedback(
        world.actor(world.csi),
        rollout,
        channel="zoho",
        body="Lab access issue",
        zoho_ticket_url="https://desk.zoho.in/ticket/1",
    )
    assert feedback.rollout_id == rollout.pk