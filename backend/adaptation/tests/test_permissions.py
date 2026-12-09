import pytest

from adaptation.constants.enums import Role
from adaptation.constants.permissions import ROLE_PERMISSIONS, Permission
from adaptation.domain.access_policy import build_actor
from adaptation.exceptions import PermissionDeniedError
from adaptation.interactors import communications


def test_role_table_is_the_v1_contract():
    assert ROLE_PERMISSIONS[Role.CSI_COORDINATOR] == frozenset(Permission)
    assert ROLE_PERMISSIONS[Role.UNIVERSITY_USER] == {
        Permission.APPROVE_ROLLOUT, Permission.RAISE_REQUEST, Permission.REVIEW_REQUEST,
        Permission.COMMENT_EXTERNAL,
    }
    assert ROLE_PERMISSIONS[Role.LEADERSHIP] == {Permission.VIEW_DASHBOARD,
                                                  Permission.VIEW_INTERNAL}


def test_me_returns_the_permission_list(world):
    data = world.client(world.univ_a).get("/api/v1/auth/me/").data
    assert data["role"] == Role.UNIVERSITY_USER
    assert data["university"]["code"] == "UA"
    assert set(data["permissions"]) == ROLE_PERMISSIONS[Role.UNIVERSITY_USER]


def test_accounts_without_role_or_portal_are_rejected(world):
    with pytest.raises(PermissionDeniedError):
        build_actor(world.no_profile)
    assert world.client(world.univ_c).get("/api/v1/rollouts/").status_code == 403


def test_university_users_only_see_their_own_university(world):
    own = world.share(world.uni_a)
    other = world.share(world.uni_b)
    client = world.client(world.univ_a)

    assert [r["id"] for r in client.get("/api/v1/rollouts/").data] == [str(own.pk)]
    assert client.get(f"/api/v1/rollouts/{other.pk}/").status_code == 404
    assert [u["code"] for u in client.get("/api/v1/universities/").data] == ["UA"]
    assert {c["university_code"] for c in client.get("/api/v1/contacts/").data} == {"UA"}
    other_request = world.change_request(other)
    assert client.get(f"/api/v1/change-requests/{other_request.pk}/").status_code == 404


@pytest.mark.parametrize(
    ("method", "path", "payload"),
    [
        ("post", "/api/v1/courses/", {"code": "X1", "title": "X"}),
        ("post", "/api/v1/contacts/", {"name": "N", "designation": "dean"}),
        ("get", "/api/v1/users/", None),
        ("get", "/api/v1/dashboard/", None),
    ],
)
def test_university_users_cannot_use_internal_endpoints(world, method, path, payload):
    response = getattr(world.client(world.univ_a), method)(path, payload, format="json")
    assert response.status_code == 403


def test_leadership_is_read_only(world):
    rollout = world.share()
    client = world.client(world.leader)
    assert client.get("/api/v1/dashboard/").status_code == 200
    assert client.get(f"/api/v1/rollouts/{rollout.pk}/").data["available_actions"] == []
    assert client.post("/api/v1/change-requests/", {
        "rollout_id": str(rollout.pk), "request_type": "other", "description": "x",
    }, format="json").status_code == 403
    assert client.post(f"/api/v1/rollouts/{rollout.pk}/transition/",
                       {"action": "approve"}, format="json").status_code == 403
    assert client.post("/api/v1/communications/", {
        "rollout_id": str(rollout.pk), "body": "hi",
    }, format="json").status_code == 403


def test_available_actions_follow_the_permission_table(world):
    rollout = world.share()
    actions = {
        user.username: [a["action"] for a in world.client(user).get(
            f"/api/v1/rollouts/{rollout.pk}/").data["available_actions"]]
        for user in (world.csi, world.univ_a)
    }
    assert actions == {"csi": ["start_review", "approve"], "univ_a": ["approve"]}


def test_university_comments_are_always_external(world):
    rollout = world.share()
    univ = world.actor(world.univ_a)
    with pytest.raises(PermissionDeniedError):
        communications.post_communication(univ, rollout=rollout, body="secret",
                                          visibility="internal")
    with pytest.raises(PermissionDeniedError):
        communications.post_communication(univ, rollout=rollout, body="call",
                                          entry_type="interaction_log", channel="call",
                                          visibility="external")
    response = world.client(world.univ_a).post("/api/v1/communications/", {
        "rollout_id": str(rollout.pk), "body": "Looks good",
    }, format="json")
    assert response.status_code == 201
    assert response.data["visibility"] == "external"


def test_internal_notes_are_hidden_from_universities(world):
    rollout = world.share()
    csi = world.actor(world.csi)
    communications.post_communication(csi, rollout=rollout, body="internal note")
    communications.post_communication(csi, rollout=rollout, body="hello",
                                      visibility="external")
    bodies = [entry["body"] for entry in world.client(world.univ_a).get(
        f"/api/v1/communications/?rollout={rollout.pk}").data]
    assert bodies == ["hello"]
    audit = world.client(world.univ_a).get(f"/api/v1/audit-logs/?rollout={rollout.pk}").data
    assert audit and all(entry["after_data"] == {} for entry in audit)


def test_only_csi_can_act_on_behalf_of_a_university(world):
    rollout = world.share()
    response = world.client(world.univ_a).post(f"/api/v1/rollouts/{rollout.pk}/transition/", {
        "action": "approve", "on_behalf_of": "Dean A",
    }, format="json")
    assert response.status_code == 403
    response = world.client(world.csi).post(f"/api/v1/rollouts/{rollout.pk}/transition/", {
        "action": "approve", "on_behalf_of": "Dean A", "reason": "Confirmed on call",
    }, format="json")
    assert response.status_code == 200
    assert response.data["approval_on_behalf_of"] == "Dean A"
