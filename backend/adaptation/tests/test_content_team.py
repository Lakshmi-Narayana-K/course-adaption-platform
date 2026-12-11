import pytest

from adaptation.constants.enums import ContentStage, RolloutStatus, Visibility
from adaptation.exceptions import DomainError, PermissionDeniedError
from adaptation.interactors import communications
from adaptation.interactors import rollouts as rollout_ops
from adaptation.models import CommunicationEntry, Notification

BETA = {"beta_url": "https://beta.example.com/py101-ua", "beta_access": "tester / Secret#1"}
PROD = {"prod_url": "https://learn.ua.example.edu/py101", "prod_access": "admin / Prod#1"}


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


def _in_production_check(world):
    return world.act(_ready(world), world.content, "push_to_production", **PROD)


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
        f"/api/v1/rollouts/{rollout.pk}/").data["available_actions"]] == [
        "ready_for_testing", "push_to_production"]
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
    with pytest.raises(DomainError) as error:
        rollout_ops.update_content_stage(world.actor(world.content), rollout,
                                         stage=ContentStage.FIXING_ISSUES)
    assert error.value.code == "fixing_issues_set_by_csi"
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
    assert _notifications(world.csi)["PY101 for UA (T1) was pushed to beta: test it"] == (
        "Beta: https://beta.example.com/py101-ua")

    rollout = world.act(rollout, world.csi, "request_content_fixes", "Lab 2 is empty")
    assert rollout.status == RolloutStatus.WITH_CONTENT_TEAM
    assert rollout.content_stage == ContentStage.FIXING_ISSUES
    rollout = rollout_ops.update_content_stage(world.actor(world.content), rollout,
                                               stage=ContentStage.FIXING_ISSUES,
                                               note="Lab 2 refilled")
    client = world.client(world.csi)
    assert client.get(f"/api/v1/rollouts/{rollout.pk}/").data["content_stage_note"]["note"] == (
        "Lab 2 refilled")
    assert _notifications(world.content)["CSI sent PY101 for UA (T1) back for fixes"] == (
        "“Lab 2 is empty”")
    rollout = world.act(rollout, world.content, "ready_for_testing",
                        beta_url=BETA["beta_url"])
    assert rollout_ops.reveal_beta_access(world.actor(world.content), rollout) == (
        BETA["beta_access"])


def test_production_needs_a_beta_first_and_a_link(world):
    rollout = _handed_over(world)
    with pytest.raises(DomainError) as error:
        world.act(rollout, world.content, "push_to_production", **PROD)
    assert error.value.code == "beta_required_first"
    rollout = world.act(rollout, world.content, "ready_for_testing", **BETA)
    with pytest.raises(DomainError) as error:
        world.act(rollout, world.content, "push_to_production")
    assert error.value.code == "prod_url_required"
    rollout = world.act(rollout, world.content, "push_to_production", **PROD)
    assert rollout.status == RolloutStatus.PRODUCTION_CHECK
    assert PROD["prod_access"] not in rollout.prod_access_encrypted
    assert _notifications(world.csi)[
        "PY101 for UA (T1) was pushed to production: check it and mark Live"] == (
        "Production: https://learn.ua.example.edu/py101")


def test_csi_sends_back_from_production_and_the_team_repushes(world):
    rollout = world.act(_in_production_check(world), world.csi, "request_content_fixes",
                        "Videos missing on prod")
    assert rollout.content_stage == ContentStage.FIXING_ISSUES
    rollout = world.act(rollout, world.content, "push_to_production",
                        prod_url=PROD["prod_url"])
    assert rollout.status == RolloutStatus.PRODUCTION_CHECK
    assert rollout_ops.reveal_prod_access(world.actor(world.head), rollout) == PROD["prod_access"]


def test_csi_marks_live_only_after_the_production_check(world):
    rollout = world.act(_ready(world), world.csi, "share_beta_with_university")
    assert rollout.status == RolloutStatus.UNIVERSITY_BETA_REVIEW
    with pytest.raises(DomainError):
        world.act(rollout, world.csi, "go_live")
    rollout = world.act(rollout, world.univ_a, "approve_beta")
    rollout = world.act(rollout, world.content, "push_to_production", **PROD)
    with pytest.raises(PermissionDeniedError):
        world.act(rollout, world.content, "go_live")
    rollout = world.act(rollout, world.csi, "go_live", "UA confirmed on email")
    assert rollout.status == RolloutStatus.LIVE
    assert _notifications(world.univ_a)["PY101 Python is live"] == (
        "Production: https://learn.ua.example.edu/py101")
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


def test_the_university_follows_every_content_step_without_internal_details(world):
    rollout = world.act(_ready(world), world.csi, "request_content_fixes", "Lab 2 is empty")
    rollout_ops.update_content_stage(world.actor(world.content), rollout,
                                     stage=ContentStage.FIXING_ISSUES, note="Refilling lab 2")
    communications.post_communication(world.actor(world.csi), rollout=rollout,
                                      body="The labs are being fixed")
    communications.post_communication(world.actor(world.content), rollout=rollout,
                                      body="Lab 2 data set reloaded")
    assert sorted(CommunicationEntry.objects.filter(rollout=rollout).values_list(
        "body", "visibility")) == [
        ("Lab 2 data set reloaded", Visibility.INTERNAL),
        ("Sent back to the content team: Lab 2 is empty", Visibility.INTERNAL),
        ("The labs are being fixed", Visibility.EXTERNAL),
    ]
    client = world.client(world.univ_a)
    detail = client.get(f"/api/v1/rollouts/{rollout.pk}/").data
    assert (detail["status"], detail["content_stage"]) == (
        RolloutStatus.WITH_CONTENT_TEAM, ContentStage.FIXING_ISSUES)
    assert detail["available_actions"] == []
    assert all(detail[field] is None for field in (
        "content_team", "content_stage_note", "beta_url", "has_beta_access", "prod_url"))
    assert detail["requests"] == []
    assert [c["body"] for c in client.get("/api/v1/communications/",
                                          {"rollout": rollout.pk}).data] == [
        "The labs are being fixed"]
    events = client.get("/api/v1/audit-logs/", {"rollout": rollout.pk}).data
    assert "content_stage_updated" not in [e["event_type"] for e in events]
    assert all(e["after_data"] == {} for e in events)
    assert "CSI started preparing PY101 Python" in _notifications(world.univ_a)

    rollout = world.act(rollout, world.content, "ready_for_testing", **BETA)
    assert client.get(f"/api/v1/rollouts/{rollout.pk}/").data["beta_url"] is None
    assert client.get(f"/api/v1/rollouts/{rollout.pk}/beta-access/").status_code == 403
    rollout = world.act(rollout, world.csi, "share_beta_with_university")
    shared = client.get(f"/api/v1/rollouts/{rollout.pk}/").data
    assert shared["status"] == RolloutStatus.UNIVERSITY_BETA_REVIEW
    assert (shared["beta_url"], shared["can_reveal_beta_access"]) == (BETA["beta_url"], True)
    assert client.get(f"/api/v1/rollouts/{rollout.pk}/beta-access/").data == {
        "beta_access": BETA["beta_access"]}
    assert _notifications(world.univ_a)["The beta of PY101 Python is ready for your review"] == (
        "Beta: https://beta.example.com/py101-ua")

    rollout = world.act(rollout, world.univ_a, "approve_beta")
    rollout = world.act(rollout, world.content, "push_to_production", **PROD)
    checking = client.get(f"/api/v1/rollouts/{rollout.pk}/").data
    assert (checking["status"], checking["prod_url"]) == (RolloutStatus.PRODUCTION_CHECK, None)
    assert client.get(f"/api/v1/rollouts/{rollout.pk}/prod-access/").status_code == 403
    assert "PY101 Python was pushed to production; CSI is checking it" in _notifications(
        world.univ_a)

    world.act(rollout, world.csi, "go_live")
    live = client.get(f"/api/v1/rollouts/{rollout.pk}/").data
    assert live["prod_url"] == PROD["prod_url"]
    assert client.get(f"/api/v1/rollouts/{rollout.pk}/prod-access/").data == {
        "prod_access": PROD["prod_access"]}
