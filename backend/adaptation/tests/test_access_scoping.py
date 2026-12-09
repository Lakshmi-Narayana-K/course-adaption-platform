import pytest
from django.test import override_settings
from rest_framework.test import APIClient

from adaptation.constants.enums import Visibility
from adaptation.interactors.communications import post_communication


def test_login_returns_token_and_profile(world):
    response = APIClient().post("/api/v1/auth/login/",
                                {"username": "csi", "password": "pass1234"}, format="json")
    assert response.status_code == 200
    assert response.data["token"]
    assert response.data["user"]["role"] == "csi_coordinator"

    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Token {response.data['token']}")
    assert client.get("/api/v1/auth/me/").data["username"] == "csi"


def test_login_rejects_bad_password(world):
    response = APIClient().post("/api/v1/auth/login/",
                                {"username": "csi", "password": "nope"}, format="json")
    assert response.status_code == 400


def test_login_blocked_when_university_portal_disabled(world):
    response = APIClient().post("/api/v1/auth/login/",
                                {"username": "univ_c", "password": "pass1234"}, format="json")
    assert response.status_code == 403


def test_unauthenticated_requests_are_rejected(world):
    assert APIClient().get("/api/v1/rollouts/").status_code == 401


def test_user_without_profile_is_forbidden(world):
    assert world.client(world.no_profile).get("/api/v1/rollouts/").status_code == 403


@override_settings(COURSE_ADAPTATION_ENABLED=False)
def test_feature_flag_disables_the_api(world):
    assert world.client(world.csi).get("/api/v1/rollouts/").status_code == 403


def test_university_user_only_sees_own_rollouts_and_requests(world):
    rollout_a = world.share(world.uni_a)
    rollout_b = world.share(world.uni_b)
    cr_b = world.change_request(rollout_b)
    client = world.client(world.univ_a)

    ids = {row["id"] for row in client.get("/api/v1/rollouts/").data}
    assert ids == {str(rollout_a.pk)}
    assert client.get(f"/api/v1/rollouts/{rollout_b.pk}/").status_code == 404
    assert client.get(f"/api/v1/change-requests/{cr_b.pk}/").status_code == 404
    assert client.get("/api/v1/change-requests/").data == []
    universities = client.get("/api/v1/universities/").data
    assert [row["code"] for row in universities] == ["UA"]


def test_university_user_cannot_create_request_for_another_university(world):
    rollout_b = world.share(world.uni_b)
    response = world.client(world.univ_a).post(
        "/api/v1/change-requests/",
        {"rollout_id": str(rollout_b.pk), "request_type": "syllabus_edit", "description": "x"},
        format="json",
    )
    assert response.status_code == 404


def test_instructor_is_scoped_to_university(world):
    world.share(world.uni_a)
    rollout_b = world.share(world.uni_b)
    client = world.client(world.instructor_a)
    assert len(client.get("/api/v1/rollouts/").data) == 1
    assert client.get(f"/api/v1/rollouts/{rollout_b.pk}/").status_code == 404


def test_university_user_never_sees_internal_messages(world):
    rollout = world.share(world.uni_a)
    cr = world.change_request(rollout)
    csi = world.actor(world.csi)
    post_communication(csi, change_request=cr, body="internal note")
    post_communication(csi, change_request=cr, body="external note",
                       visibility=Visibility.EXTERNAL)
    bodies = [row["body"] for row in world.client(world.univ_a).get(
        f"/api/v1/communications/?change_request={cr.pk}").data]
    assert bodies == ["external note"]
    internal_bodies = [row["body"] for row in world.client(world.content).get(
        f"/api/v1/communications/?change_request={cr.pk}").data]
    assert internal_bodies == ["internal note", "external note"]


def test_university_user_cannot_post_internal_message(world):
    rollout = world.share(world.uni_a)
    response = world.client(world.univ_a).post(
        "/api/v1/communications/",
        {"rollout_id": str(rollout.pk), "body": "hi", "visibility": "internal"}, format="json",
    )
    assert response.status_code == 403


def test_university_user_sees_only_published_versions_of_their_scope(world):
    rollout = world.share(world.uni_a)
    client = world.client(world.univ_a)
    versions = client.get(f"/api/v1/courses/{world.course.pk}/versions/").data
    assert [row["id"] for row in versions] == [str(rollout.base_version_id)]


@pytest.mark.parametrize(
    ("method", "url", "payload"),
    [
        ("post", "/api/v1/courses/", {"code": "X1", "title": "X"}),
        ("post", "/api/v1/rollouts/", None),
        ("post", "/api/v1/contacts/", {"name": "n", "designation": "dean"}),
    ],
)
def test_leadership_is_read_only(world, method, url, payload):
    if payload is None:
        payload = {"base_version_id": str(world.base.pk), "term_id": str(world.term.pk),
                   "university_ids": [str(world.uni_a.pk)]}
    if url == "/api/v1/contacts/":
        payload["university_id"] = str(world.uni_a.pk)
    response = getattr(world.client(world.leader), method)(url, payload, format="json")
    assert response.status_code == 403


def test_leadership_cannot_transition_requests(world):
    cr = world.change_request(world.share())
    response = world.client(world.leader).post(
        f"/api/v1/change-requests/{cr.pk}/transition/", {"action": "route_to_content"},
        format="json",
    )
    assert response.status_code == 403
