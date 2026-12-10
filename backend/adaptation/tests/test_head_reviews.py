from datetime import date

import pytest

from adaptation.constants.enums import ReviewStatus
from adaptation.exceptions import DomainError, PermissionDeniedError
from adaptation.interactors import courses as course_ops
from adaptation.models import CommunicationEntry, Notification, Term
from adaptation.tests.conftest import gdoc


def _unread_titles(user):
    return sorted(Notification.objects.filter(recipient=user, read_at__isnull=True)
                  .values_list("title", flat=True))


def test_a_coordinators_base_version_applies_at_once_unless_they_ask_the_head(world):
    version = course_ops.upload_base_version(world.actor(world.csi), world.course,
                                             artifact_url=gdoc("base-v2"), notes="Adds pytest")
    assert version.review_status == ReviewStatus.APPROVED
    notification = Notification.objects.get(recipient=world.head)
    assert notification.title == "New base version for PY101 Python"
    assert notification.detail == "Base v2: Adds pytest"
    assert world.raise_rollout().base_version == version


def test_a_coordinators_base_version_waits_for_the_csi_head_when_asked(world):
    pending = course_ops.upload_base_version(world.actor(world.csi), world.course,
                                             artifact_url=gdoc("base-v2"), ask_csi_head=True)
    assert pending.review_status == ReviewStatus.AWAITING_CSI_HEAD
    assert "Base v2 of PY101 Python is waiting for your approval" in _unread_titles(world.head)
    course = world.client(world.csi).get(f"/api/v1/courses/{world.course.pk}/").data
    assert course["latest_base_version"]["label"] == "v1"
    assert course["pending_base_version"]["label"] == "v2"
    assert world.raise_rollout().base_version == world.base

    with pytest.raises(PermissionDeniedError):
        course_ops.review_base_version(world.actor(world.csi), pending, action="approve")
    course_ops.review_base_version(world.actor(world.head), pending, action="approve")
    assert world.raise_rollout(world.uni_b).base_version == pending
    assert "CSI Head approved Base v2 of PY101 Python" in _unread_titles(world.csi)
    assert not any("Base v2" in title for title in _unread_titles(world.head))


def test_the_head_sends_a_base_version_back_and_the_next_upload_replaces_it(world):
    first = course_ops.upload_base_version(world.actor(world.csi), world.course,
                                           artifact_url=gdoc("base-v2"), ask_csi_head=True)
    with pytest.raises(DomainError) as error:
        course_ops.review_base_version(world.actor(world.head), first,
                                       action="request_changes")
    assert error.value.code == "reason_required"
    course_ops.review_base_version(world.actor(world.head), first, action="request_changes",
                                   note="Add the pytest module")
    first.refresh_from_db()
    assert first.review_status == ReviewStatus.CHANGES_REQUESTED
    assert first.review_note == "Add the pytest module"
    assert CommunicationEntry.objects.get(course=world.course, rollout=None).body == (
        "CSI Head requested changes on Base v2: Add the pytest module"
    )
    assert _unread_titles(world.csi) == ["CSI Head requested changes on Base v2 of PY101 Python"]
    data = world.client(world.csi).get(f"/api/v1/courses/{world.course.pk}/").data
    assert data["pending_base_version"]["review_note"] == "Add the pytest module"

    second = course_ops.upload_base_version(world.actor(world.csi), world.course,
                                            artifact_url=gdoc("base-v3"), ask_csi_head=True)
    third = course_ops.upload_base_version(world.actor(world.csi), world.course,
                                           artifact_url=gdoc("base-v4"), ask_csi_head=True)
    second.refresh_from_db()
    assert second.review_status == ReviewStatus.SUPERSEDED
    with pytest.raises(DomainError):
        course_ops.review_base_version(world.actor(world.head), second, action="approve")
    assert third.review_status == ReviewStatus.AWAITING_CSI_HEAD


def test_the_heads_own_base_version_is_approved_at_once(world):
    version = course_ops.upload_base_version(world.actor(world.head), world.course,
                                             artifact_url=gdoc("base-v2"))
    assert version.review_status == ReviewStatus.APPROVED
    assert world.raise_rollout().base_version == version


def test_universities_never_see_pending_base_versions(world):
    world.send()
    course_ops.upload_base_version(world.actor(world.csi), world.course,
                                   artifact_url=gdoc("base-v2"), ask_csi_head=True)
    client = world.client(world.univ_a)
    course = client.get(f"/api/v1/courses/{world.course.pk}/").data
    assert course["pending_base_version"] is None
    labels = [v["label"] for v in client.get(f"/api/v1/courses/{world.course.pk}/versions/").data]
    assert labels == ["v1"]


def test_a_coordinators_course_edit_applies_at_once_and_says_what_changed(world):
    response = world.client(world.csi).patch(f"/api/v1/courses/{world.course.pk}/",
                                             {"title": "Python Programming"}, format="json")
    assert response.data["title"] == "Python Programming"
    assert response.data["pending_edit"] is None
    notification = Notification.objects.get(recipient=world.head)
    assert notification.title == "Course details of PY101 Python Programming were updated"
    assert notification.detail == "Title: Python → Python Programming"


def test_a_coordinators_course_edit_waits_for_the_csi_head_when_asked(world):
    csi_client = world.client(world.csi)
    response = csi_client.patch(f"/api/v1/courses/{world.course.pk}/",
                                {"title": "Python Programming", "ask_csi_head": True},
                                format="json")
    assert response.data["title"] == "Python"
    proposal = response.data["pending_edit"]
    assert proposal["proposed_data"] == {"title": "Python Programming"}
    assert proposal["previous_data"] == {"title": "Python"}
    assert "Course details edit for PY101 Python needs your approval" in _unread_titles(
        world.head)

    head = world.client(world.head)
    assert csi_client.post(f"/api/v1/course-edits/{proposal['id']}/review/",
                           {"action": "approve"}, format="json").status_code == 403
    approved = head.post(f"/api/v1/course-edits/{proposal['id']}/review/",
                         {"action": "approve"}, format="json")
    assert approved.data["status"] == ReviewStatus.APPROVED
    world.course.refresh_from_db()
    assert world.course.title == "Python Programming"
    assert "CSI Head approved your edit to PY101 Python Programming" in _unread_titles(world.csi)


def test_the_head_can_send_a_course_edit_back(world):
    course_ops.update_course(world.actor(world.csi), world.course, {"description": "Short"},
                             ask_csi_head=True)
    proposal = world.course.edit_proposals.get()
    course_ops.review_course_edit(world.actor(world.head), proposal, action="request_changes",
                                  note="Keep the full description")
    world.course.refresh_from_db()
    assert world.course.description == ""
    data = world.client(world.csi).get(f"/api/v1/courses/{world.course.pk}/").data
    assert data["pending_edit"]["status"] == ReviewStatus.CHANGES_REQUESTED
    assert data["pending_edit"]["review_note"] == "Keep the full description"


def test_request_rounds_show_who_asked_and_whether_it_was_addressed(world):
    rollout = world.raise_rollout()
    world.act(rollout, world.head, "request_changes", "Add a UA lab")
    world.version(rollout)
    world.act(rollout, world.csi, "submit_to_csi_head")
    world.act(rollout, world.head, "approve_and_send")
    world.act(rollout, world.univ_a, "request_edits", "Shorter labs")
    url = f"/api/v1/rollouts/{rollout.pk}/"

    rounds = world.client(world.csi).get(url).data["requests"]
    assert [(r["requested_by"], r["state"], r["reason"]) for r in rounds] == [
        ("university", "open", "Shorter labs"),
        ("csi_head", "addressed", "Add a UA lab"),
    ]
    assert rounds[0]["version"] == "v1"
    assert rounds[1]["version"] == "Base v1"

    world.version(rollout)
    world.act(rollout, world.csi, "submit_to_csi_head")
    assert world.client(world.csi).get(url).data["requests"][0]["state"] == "with_csi_head"
    university_view = world.client(world.univ_a).get(url).data["requests"]
    assert [(r["requested_by"], r["state"]) for r in university_view] == [("university", "open")]

    world.act(rollout, world.head, "approve_and_send")
    latest = world.client(world.univ_a).get(url).data["requests"][0]
    assert (latest["state"], latest["addressed_version"]) == ("addressed", "v2")


def test_csi_users_add_shared_semesters_without_duplicates(world):
    client = world.client(world.csi)
    created = client.post("/api/v1/terms/", {
        "name": "Odd  Semester 2027", "start_date": "2027-07-01", "end_date": "2027-11-30",
    }, format="json")
    assert created.status_code == 201
    assert (created.data["code"], created.data["name"]) == ("ODD-SEMESTER-2027",
                                                            "Odd Semester 2027")
    duplicate = client.post("/api/v1/terms/", {
        "name": "odd semester 2027", "start_date": "2027-07-01", "end_date": "2027-11-30",
    }, format="json")
    assert duplicate.status_code == 400
    backwards = client.post("/api/v1/terms/", {
        "name": "Even 2028", "start_date": "2028-05-01", "end_date": "2028-01-01",
    }, format="json")
    assert backwards.status_code == 400

    found = world.client(world.head).get("/api/v1/terms/", {"search": "odd sem"}).data
    assert [t["name"] for t in found] == ["Odd Semester 2027"]
    assert world.client(world.univ_a).post("/api/v1/terms/", {
        "name": "Uni term", "start_date": "2027-01-01", "end_date": "2027-02-01",
    }, format="json").status_code == 403
    assert Term.objects.get(code="ODD-SEMESTER-2027").start_date == date(2027, 7, 1)
