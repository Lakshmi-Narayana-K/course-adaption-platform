import pytest

from adaptation.constants.enums import ContentStage, InitiatedBySide, RolloutStatus, Visibility
from adaptation.exceptions import DomainError, PermissionDeniedError
from adaptation.interactors import communications
from adaptation.interactors import rollouts as rollout_ops
from adaptation.models import CommunicationEntry, Notification

SEQ = {
    "prod_sequence_url": "https://docs.google.com/spreadsheets/d/py101-ua-prod-seq",
    "estimated_slots_required": 42,
}


def _approved(world, university=None):
    rollout = world.send(university)
    reviewer = {world.uni_a.pk: world.univ_a, world.uni_b.pk: world.univ_b}[rollout.university_id]
    return world.act(rollout, reviewer, "approve")


def _handed_over(world, university=None):
    return world.act(_approved(world, university), world.csi, "hand_over_to_content",
                     content_team=world.team)


def _in_sequence_review(world):
    return world.act(_handed_over(world), world.content, "submit_prod_sequence",
                     "All topics loaded", **SEQ)


def _with_program_ops(world):
    return world.act(_in_sequence_review(world), world.csi, "hand_over_to_program_ops",
                     "Fits the semester calendar", available_slots_note="45 slots available")


def _notifications(user):
    return {n.title: n.detail for n in Notification.objects.filter(recipient=user,
                                                                   read_at__isnull=True)}


def test_prep_state_tentative_flag_and_initiator_stay_hidden_from_university(world):
    rollouts = rollout_ops.raise_for_approval(
        world.actor(world.csi), course=world.course, term=world.term,
        universities=[world.uni_a], is_tentative=True,
        initiated_by_side=InitiatedBySide.PROGRAM_OPS, start_in_prep=True,
    )
    rollout = rollouts[0]
    assert rollout.status == RolloutStatus.PREPARING_FOR_UNIVERSITY
    assert rollout.is_tentative is True
    assert rollout.initiated_by_side == InitiatedBySide.PROGRAM_OPS

    univ = world.client(world.univ_a)
    assert univ.get("/api/v1/rollouts/").data == []
    assert univ.get(f"/api/v1/rollouts/{rollout.pk}/").status_code == 404

    csi = world.client(world.csi)
    updated = csi.patch(f"/api/v1/rollouts/{rollout.pk}/", {"is_tentative": False}, format="json")
    assert updated.status_code == 200
    assert updated.data["is_tentative"] is False

    sent = world.act(rollout, world.csi, "send_to_university")
    assert sent.status == RolloutStatus.AWAITING_UNIVERSITY_REVIEW
    assert univ.get(f"/api/v1/rollouts/{rollout.pk}/").status_code == 200


def test_csi_hands_over_to_a_chosen_team_without_the_head(world):
    rollout = _approved(world)
    with pytest.raises(DomainError) as error:
        world.act(rollout, world.csi, "hand_over_to_content")
    assert error.value.code == "content_team_required"
    with pytest.raises(PermissionDeniedError):
        world.act(rollout, world.univ_a, "hand_over_to_content", content_team=world.team)
    rollout = world.act(rollout, world.csi, "hand_over_to_content", "Prioritize lab units",
                        content_team=world.team)
    assert rollout.status == RolloutStatus.WITH_CONTENT_TEAM
    assert rollout.content_team == world.team
    assert rollout.content_stage == ContentStage.COURSE_CREATION
    assert _notifications(world.content) == {
        "PY101 for UA (T1) was handed over to your team": (
            "Team: Python team\n“Prioritize lab units”"
        ),
    }
    assert _notifications(world.content_other) == {}
    assert "PY101 for UA (T1) was handed over to the content team" in _notifications(world.head)


def test_only_the_assigned_team_sees_and_works_on_the_rollout(world):
    rollout = _handed_over(world)
    other = world.client(world.content_other)
    assert other.get("/api/v1/rollouts/").data == []
    assert other.get(f"/api/v1/rollouts/{rollout.pk}/").status_code == 404
    client = world.client(world.content)
    assert [r["id"] for r in client.get("/api/v1/rollouts/").data] == [str(rollout.pk)]
    assert [a["action"] for a in client.get(
        f"/api/v1/rollouts/{rollout.pk}/").data["available_actions"]] == ["submit_prod_sequence"]
    assert client.post(f"/api/v1/courses/{world.course.pk}/versions/",
                       {"artifact_url": "https://docs.google.com/document/d/x/edit"},
                       format="json").status_code == 403


def test_the_content_team_reports_its_stage_to_csi(world):
    rollout = _handed_over(world)
    with pytest.raises(PermissionDeniedError):
        rollout_ops.update_content_stage(world.actor(world.csi), rollout,
                                         stage=ContentStage.PORTAL_LOADING)
    rollout = rollout_ops.update_content_stage(world.actor(world.content), rollout,
                                               stage=ContentStage.PORTAL_LOADING,
                                               note="Loading on learning.ccbp")
    assert rollout.content_stage == ContentStage.PORTAL_LOADING
    with pytest.raises(DomainError) as error:
        rollout_ops.update_content_stage(world.actor(world.content), rollout,
                                         stage=ContentStage.FIXING_ISSUES)
    assert error.value.code == "fixing_issues_set_by_csi"
    assert _notifications(world.csi)["Content team update on PY101 for UA (T1)"] == (
        "Stage: Loading on learning.ccbp\n“Loading on learning.ccbp”")


def test_content_submits_prod_sequence_and_csi_loops_slot_fixes(world):
    rollout = _handed_over(world)
    with pytest.raises(DomainError) as error:
        world.act(rollout, world.content, "submit_prod_sequence")
    assert error.value.code == "prod_sequence_url_required"
    rollout = world.act(rollout, world.content, "submit_prod_sequence", **SEQ)
    assert rollout.status == RolloutStatus.CSI_SEQUENCE_REVIEW
    assert rollout.prod_sequence_url == SEQ["prod_sequence_url"]
    assert rollout.estimated_slots_required == 42
    assert _notifications(world.csi)[
        "Prod Sequence submitted for PY101 for UA (T1): check slots and hand over to Program Ops"
    ] == f"Prod Sequence: {SEQ['prod_sequence_url']}\nEstimated slots: 42"

    rollout = world.act(rollout, world.csi, "request_content_fixes", "Only 38 slots available")
    assert rollout.status == RolloutStatus.WITH_CONTENT_TEAM
    assert rollout.content_stage == ContentStage.FIXING_ISSUES
    rollout = rollout_ops.update_content_stage(world.actor(world.content), rollout,
                                               stage=ContentStage.FIXING_ISSUES,
                                               note="Trimmed 4 optional practice slots")
    client = world.client(world.csi)
    assert client.get(f"/api/v1/rollouts/{rollout.pk}/").data["content_stage_note"]["note"] == (
        "Trimmed 4 optional practice slots")
    assert _notifications(world.content)[
        "CSI sent PY101 for UA (T1) back for slot or content adjustments"] == (
        "“Only 38 slots available”")
    rollout = world.act(rollout, world.content, "submit_prod_sequence",
                        estimated_slots_required=38)
    assert rollout.status == RolloutStatus.CSI_SEQUENCE_REVIEW
    assert rollout.estimated_slots_required == 38


def test_program_ops_loads_in_teachos_and_can_return_to_csi(world):
    rollout = _with_program_ops(world)
    assert rollout.status == RolloutStatus.WITH_PROGRAM_OPS
    assert rollout.available_slots_note == "45 slots available"
    assert _notifications(world.program_ops)[
        "PY101 for UA (T1) is ready to load into TeachOS"] == (
        "Available slots: 45 slots available\n“Fits the semester calendar”")

    with pytest.raises(PermissionDeniedError):
        world.act(rollout, world.csi, "mark_loaded_in_teachos")
    with pytest.raises(PermissionDeniedError):
        world.act(rollout, world.content, "mark_loaded_in_teachos")

    returned = world.act(rollout, world.program_ops, "return_to_csi",
                         "Campus portal batch dates shifted")
    assert returned.status == RolloutStatus.CSI_SEQUENCE_REVIEW
    assert _notifications(world.csi)[
        "Program Ops returned PY101 for UA (T1) to CSI"] == (
        "“Campus portal batch dates shifted”")

    rehanded = world.act(returned, world.csi, "hand_over_to_program_ops",
                         available_slots_note="Aligned to new batch start")
    live = world.act(rehanded, world.program_ops, "mark_loaded_in_teachos",
                     "Loaded via Campus Admin Portal", teachos_reference="TeachOS #PY101-UA")
    assert live.status == RolloutStatus.LIVE
    assert live.teachos_reference == "TeachOS #PY101-UA"
    assert live.teachos_loaded_at is not None
    assert "PY101 Python is live" in _notifications(world.univ_a)
    assert "PY101 for UA (T1) is loaded in TeachOS and live" in _notifications(world.csi)
    assert "PY101 for UA (T1) is live" in _notifications(world.content)
    assert "PY101 for UA (T1) is live" in _notifications(world.head)


def test_post_approval_internal_pipeline_stays_masked_for_the_university(world):
    rollout = _handed_over(world)
    rollout_ops.update_content_stage(world.actor(world.content), rollout,
                                     stage=ContentStage.PORTAL_LOADING, note="Loading now")
    communications.post_communication(world.actor(world.csi), rollout=rollout,
                                      body="Internal check on slots")
    communications.post_communication(world.actor(world.content), rollout=rollout,
                                      body="Portal upload complete")
    assert sorted(CommunicationEntry.objects.filter(rollout=rollout).values_list(
        "body", "visibility")) == [
        ("Internal check on slots", Visibility.INTERNAL),
        ("Portal upload complete", Visibility.INTERNAL),
    ]

    client = world.client(world.univ_a)
    for expected_internal_step in (
        lambda r: r,
        lambda r: world.act(r, world.content, "submit_prod_sequence", **SEQ),
        lambda r: world.act(r, world.csi, "hand_over_to_program_ops",
                            available_slots_note="45 slots"),
    ):
        rollout = expected_internal_step(rollout)
        detail = client.get(f"/api/v1/rollouts/{rollout.pk}/").data
        assert detail["status"] == RolloutStatus.APPROVED_BY_UNIVERSITY
        assert all(detail[field] is None for field in (
            "content_stage", "content_team", "content_stage_note",
            "prod_sequence_url", "estimated_slots_required",
            "available_slots_note", "teachos_reference"))
        assert detail["available_actions"] == []
        assert client.get("/api/v1/communications/", {"rollout": rollout.pk}).data == []

    world.act(rollout, world.program_ops, "mark_loaded_in_teachos",
              teachos_reference="TeachOS #1")
    live = client.get(f"/api/v1/rollouts/{rollout.pk}/").data
    assert live["status"] == RolloutStatus.LIVE
    assert live["prod_sequence_url"] is None
    assert live["teachos_reference"] is None
