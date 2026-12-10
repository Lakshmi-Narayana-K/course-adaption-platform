import pytest

from adaptation.constants.enums import RolloutStatus
from adaptation.exceptions import PermissionDeniedError
from adaptation.models import Notification


def _approved(world, university=None):
    rollout = world.send(university)
    reviewer = {world.uni_a.pk: world.univ_a, world.uni_b.pk: world.univ_b}[rollout.university_id]
    return world.act(rollout, reviewer, "approve")


def _unread_titles(user):
    return sorted(Notification.objects.filter(recipient=user, read_at__isnull=True)
                  .values_list("title", flat=True))


def test_csi_hands_an_approved_course_to_the_content_team_without_the_head(world):
    rollout = _approved(world)
    with pytest.raises(PermissionDeniedError):
        world.act(rollout, world.univ_a, "hand_over_to_content")
    rollout = world.act(rollout, world.csi, "hand_over_to_content")
    assert rollout.status == RolloutStatus.WITH_CONTENT_TEAM
    assert rollout.handed_to_content_at is not None
    assert "PY101 for UA (T1) was handed over to you: prepare the content and load it" in (
        _unread_titles(world.content))
    assert "PY101 for UA (T1) was handed over to the content team" in _unread_titles(world.head)


def test_only_the_content_team_marks_it_live(world):
    rollout = world.act(_approved(world), world.csi, "hand_over_to_content")
    for user in (world.csi, world.head):
        with pytest.raises(PermissionDeniedError):
            world.act(rollout, user, "go_live")
    rollout = world.act(rollout, world.content, "go_live")
    assert rollout.status == RolloutStatus.LIVE
    assert "PY101 Python is live" in _unread_titles(world.univ_a)
    assert "PY101 for UA (T1) is live" in _unread_titles(world.head)


def test_the_university_keeps_seeing_its_approval_until_live(world):
    rollout = world.act(_approved(world), world.csi, "hand_over_to_content")
    client = world.client(world.univ_a)
    detail = client.get(f"/api/v1/rollouts/{rollout.pk}/").data
    assert detail["status"] == RolloutStatus.APPROVED_BY_UNIVERSITY
    assert detail["handed_to_content_at"] is None
    assert detail["available_actions"] == []
    listed = client.get("/api/v1/rollouts/", {"status": "approved_by_university"}).data
    assert [r["id"] for r in listed] == [str(rollout.pk)]
    assert client.get("/api/v1/rollouts/", {"status": "with_content_team"}).data == []
    events = [e["event_type"] for e in client.get("/api/v1/audit-logs/",
                                                    {"rollout": rollout.pk}).data]
    assert "status_changed:hand_over_to_content" not in events

    world.act(rollout, world.content, "go_live")
    events = client.get("/api/v1/audit-logs/", {"rollout": rollout.pk}).data
    assert events[-1]["event_type"] == "status_changed:go_live"
    assert events[-1]["from_status"] == RolloutStatus.APPROVED_BY_UNIVERSITY


def test_the_content_team_sees_internal_activity_but_cannot_change_courses(world):
    rollout = world.act(_approved(world), world.csi, "hand_over_to_content")
    client = world.client(world.content)
    assert [a["action"] for a in client.get(
        f"/api/v1/rollouts/{rollout.pk}/").data["available_actions"]] == ["go_live"]
    assert client.post(f"/api/v1/courses/{world.course.pk}/versions/",
                       {"artifact_url": "https://docs.google.com/document/d/x/edit"},
                       format="json").status_code == 403
    assert client.post("/api/v1/communications/", {
        "rollout_id": str(rollout.pk), "body": "Slides are ready",
    }, format="json").status_code == 201
