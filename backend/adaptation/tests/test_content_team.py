import pytest

from adaptation.constants.enums import ContentStage, RolloutStatus, Visibility
from adaptation.exceptions import DomainError, PermissionDeniedError
from adaptation.interactors import communications
from adaptation.interactors import rollouts as rollout_ops
from adaptation.models import CommunicationEntry, Notification

BETA = {"beta_url": "https://beta.example.com/py101-ua", "beta_access": "tester / Secret#1"}


def _approved(world, university=None):
    rollout = world.send(university)
    reviewer = {world.uni_a.pk: world.univ_a, world.uni_b.pk: world.univ_b}[rollout.university_id]
    return world.act(rollout, reviewer, "approve")


def _handed_over(world, university=None):
    return world.act(_approved(world, university), world.csi, "hand_over_to_content",
                     content_team=world.team)


def _ready(world):
    return world.act(_handed_over(world), world.content, "ready_for_testing", "All loaded",
                     **BETA)


def _notifications(user):
    return {n.title: n.detail for n in Notification.objects.filter(recipient=user,
                                                                   read_at__isnull=True)}


def test_csi_hands_over_to_a_chosen_team_without_the_head(world):
    rollout = _approved(world)
    with pytest.raises(DomainError) as error:
        world.act(rollout, world.csi, "hand_over_to_content")
    assert error.value.code == "content_team_required"
    with pytest.raises(PermissionDeniedError):
        world.act(rollout, world.univ_a, "hand_over_to_content", content_team=world.team)
    rollout = world.act(rollout, world.csi, "hand_over_to_content", "Use UA's LMS",
                        content_team=world.team)
    assert rollout.status == RolloutStatus.WITH_CONTENT_TEAM
    assert rollout.content_team == world.team
    assert rollout.content_stage == ContentStage.COURSE_CREATION
    assert _notifications(world.content) == {
        "PY101 for UA (T1) was handed over to your team": "Team: Python team\n“Use UA's LMS”",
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
        f"/api/v1/rollouts/{rollout.pk}/").data["available_actions"]] == ["ready_for_testing"]
    assert client.post(f"/api/v1/courses/{world.course.pk}/versions/",
                       {"artifact_url": "https://docs.google.com/document/d/x/edit"},
                       format="json").status_code == 403


def test_the_content_team_reports_its_stage_to_csi(world):
    rollout = _handed_over(world)
    with pytest.raises(PermissionDeniedError):
        rollout_ops.update_content_stage(world.actor(world.csi), rollout,
                                         stage=ContentStage.CONTENT_LOADING)
    rollout = rollout_ops.update_content_stage(world.actor(world.content), rollout,
                                               stage=ContentStage.CONTENT_LOADING,
                                               note="Slides done, loading labs")
    assert rollout.content_stage == ContentStage.CONTENT_LOADING
    assert _notifications(world.csi)["Content team update on PY101 for UA (T1)"] == (
        "Stage: Content loading\n“Slides done, loading labs”")


def test_the_content_team_hands_back_for_testing_and_csi_loops_fixes(world):
    rollout = _handed_over(world)
    with pytest.raises(DomainError) as error:
        world.act(rollout, world.content, "ready_for_testing")
    assert error.value.code == "beta_url_required"
    rollout = world.act(rollout, world.content, "ready_for_testing", **BETA)
    assert rollout.status == RolloutStatus.READY_FOR_CSI_TESTING
    assert BETA["beta_access"] not in rollout.beta_access_encrypted
    assert _notifications(world.csi)["PY101 for UA (T1) is ready for your testing"] == (
        "Beta: https://beta.example.com/py101-ua")

    rollout = world.act(rollout, world.csi, "request_content_fixes", "Lab 2 is empty")
    assert rollout.status == RolloutStatus.WITH_CONTENT_TEAM
    assert rollout.content_stage == ContentStage.FIXING_ISSUES
    assert _notifications(world.content)["CSI sent PY101 for UA (T1) back for fixes"] == (
        "“Lab 2 is empty”")
    rollout = world.act(rollout, world.content, "ready_for_testing",
                        beta_url=BETA["beta_url"])
    assert rollout_ops.reveal_beta_access(world.actor(world.content), rollout) == (
        BETA["beta_access"])


def test_csi_marks_live_after_testing_or_the_university_beta_review(world):
    rollout = _ready(world)
    with pytest.raises(PermissionDeniedError):
        world.act(rollout, world.content, "go_live")
    rollout = world.act(rollout, world.csi, "share_beta_with_university")
    assert rollout.status == RolloutStatus.UNIVERSITY_BETA_REVIEW
    rollout = world.act(rollout, world.csi, "go_live", "UA confirmed on email")
    assert rollout.status == RolloutStatus.LIVE
    assert _notifications(world.univ_a)["PY101 Python is live"] == ""
    assert "PY101 for UA (T1) is live" in _notifications(world.content)
    assert "PY101 for UA (T1) is live" in _notifications(world.head)


def test_beta_access_is_revealed_only_to_the_coordinator_and_the_team(world):
    rollout = _ready(world)
    assert rollout_ops.reveal_beta_access(world.actor(world.csi), rollout) == BETA["beta_access"]
    head = world.client(world.head).get(f"/api/v1/rollouts/{rollout.pk}/beta-access/")
    assert head.status_code == 403
    assert world.client(world.head).get(
        f"/api/v1/rollouts/{rollout.pk}/").data["can_reveal_beta_access"] is False
    content = world.client(world.content).get(f"/api/v1/rollouts/{rollout.pk}/beta-access/")
    assert content.data == {"beta_access": BETA["beta_access"]}
    university = world.client(world.univ_a).get(f"/api/v1/rollouts/{rollout.pk}/beta-access/")
    assert university.status_code == 403


def test_the_university_sees_none_of_the_content_phase(world):
    rollout = _ready(world)
    communications.post_communication(world.actor(world.csi), rollout=rollout,
                                      body="Testing the labs now")
    assert set(CommunicationEntry.objects.filter(rollout=rollout).values_list(
        "visibility", flat=True)) == {Visibility.INTERNAL}
    client = world.client(world.univ_a)
    detail = client.get(f"/api/v1/rollouts/{rollout.pk}/").data
    assert detail["status"] == RolloutStatus.APPROVED_BY_UNIVERSITY
    assert detail["available_actions"] == []
    assert all(detail[field] is None for field in (
        "content_team", "content_stage", "beta_url", "handed_to_content_at",
        "ready_for_testing_at", "has_beta_access"))
    listed = client.get("/api/v1/rollouts/", {"status": "approved_by_university"}).data
    assert [r["id"] for r in listed] == [str(rollout.pk)]
    assert client.get("/api/v1/rollouts/", {"status": "ready_for_csi_testing"}).data == []
    assert [e["event_type"] for e in client.get("/api/v1/audit-logs/",
                                                {"rollout": rollout.pk}).data] == [
        "sent_to_university", "status_changed:approve"]
    assert client.get("/api/v1/communications/", {"rollout": rollout.pk}).data == []

    world.act(rollout, world.csi, "go_live")
    events = client.get("/api/v1/audit-logs/", {"rollout": rollout.pk}).data
    assert events[-1]["event_type"] == "status_changed:go_live"
    assert events[-1]["from_status"] == RolloutStatus.APPROVED_BY_UNIVERSITY
