import pytest

from adaptation.constants.enums import Role
from adaptation.constants.permissions import ROLE_PERMISSIONS, Permission
from adaptation.domain.access_policy import build_actor
from adaptation.exceptions import PermissionDeniedError
from adaptation.interactors import communications


def test_role_table_is_the_admin_member_contract():
    assert ROLE_PERMISSIONS[Role.CSI_ADMIN] == frozenset(Permission) - {
        Permission.REVIEW_ROLLOUT, Permission.PREPARE_CONTENT, Permission.LOAD_TEACHOS,
        Permission.REQUEST_ADAPTATION, Permission.MANAGE_UNIVERSITY_REQUIREMENTS,
    } | {Permission.RECORD_DEVIATIONS, Permission.VIEW_DELIVERY, Permission.LOG_DELIVERY_FEEDBACK}
    assert ROLE_PERMISSIONS[Role.CSI_MEMBER] == frozenset(Permission) - {
        Permission.APPROVE_OUTGOING, Permission.REVIEW_ROLLOUT,
        Permission.PREPARE_CONTENT, Permission.LOAD_TEACHOS,
        Permission.REQUEST_ADAPTATION, Permission.MANAGE_UNIVERSITY_REQUIREMENTS,
        Permission.MANAGE_PLATFORM, Permission.MANAGE_BATCHES,
    } | {Permission.RECORD_DEVIATIONS, Permission.VIEW_DELIVERY, Permission.LOG_DELIVERY_FEEDBACK}
    assert ROLE_PERMISSIONS[Role.CONTENT_TEAM] == {
        Permission.PREPARE_CONTENT, Permission.COMMENT, Permission.VIEW_INTERNAL,
    }
    assert ROLE_PERMISSIONS[Role.PROGRAM_OPS] == {
        Permission.LOAD_TEACHOS, Permission.COMMENT, Permission.VIEW_INTERNAL,
    }
    assert ROLE_PERMISSIONS[Role.UNIVERSITY_ADMIN] == {
        Permission.REVIEW_ROLLOUT,
        Permission.COMMENT,
        Permission.REQUEST_ADAPTATION,
        Permission.MANAGE_UNIVERSITY_REQUIREMENTS,
    }
    assert ROLE_PERMISSIONS[Role.UNIVERSITY_MEMBER] == {Permission.COMMENT}
    assert ROLE_PERMISSIONS[Role.PLATFORM_ADMIN] == {
        Permission.VIEW_DASHBOARD, Permission.VIEW_INTERNAL, Permission.MANAGE_PLATFORM,
        Permission.MANAGE_CALENDARS, Permission.MANAGE_BATCHES,
    }


def test_me_returns_the_permission_list(world):
    data = world.client(world.univ_a).get("/api/v1/auth/me/").data
    assert data["role"] == Role.UNIVERSITY_ADMIN
    assert data["university"]["code"] == "UA"
    assert set(data["permissions"]) == ROLE_PERMISSIONS[Role.UNIVERSITY_ADMIN]


def test_accounts_without_role_or_portal_are_rejected(world):
    with pytest.raises(PermissionDeniedError):
        build_actor(world.no_profile)
    world.uni_c.portal_login_enabled = False
    world.uni_c.save()
    assert world.client(world.univ_c).get("/api/v1/rollouts/").status_code == 403


def test_universities_only_see_their_own_released_rollouts(world):
    own = world.send(world.uni_a)
    world.raise_rollout(world.uni_a.__class__.objects.create(
        program=world.program, code="UD", name="Uni UD", portal_login_enabled=True))
    other = world.send(world.uni_b)
    client = world.client(world.member_a)

    assert [r["id"] for r in client.get("/api/v1/rollouts/").data] == [str(own.pk)]
    assert client.get(f"/api/v1/rollouts/{other.pk}/").status_code == 404
    assert [u["code"] for u in client.get("/api/v1/universities/").data] == ["UA"]
    assert {c["university_code"] for c in client.get("/api/v1/contacts/").data} == {"UA"}


def test_rollouts_awaiting_the_csi_head_are_invisible_to_the_university(world):
    rollout = world.raise_rollout()
    client = world.client(world.univ_a)
    assert client.get("/api/v1/rollouts/").data == []
    assert client.get(f"/api/v1/rollouts/{rollout.pk}/").status_code == 404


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


def test_platform_admin_monitors_everything_but_changes_nothing(world):
    rollout = world.raise_rollout()
    communications.post_communication(world.actor(world.csi), course=world.course,
                                      body="Internal course note")
    client = world.client(world.platform)
    assert client.get("/api/v1/dashboard/").status_code == 200
    assert [r["id"] for r in client.get("/api/v1/rollouts/").data] == [str(rollout.pk)]
    assert client.get(f"/api/v1/rollouts/{rollout.pk}/").data["available_actions"] == []
    assert [c["body"] for c in client.get(
        f"/api/v1/communications/?course={world.course.pk}").data] == ["Internal course note"]
    assert client.post(f"/api/v1/rollouts/{rollout.pk}/transition/",
                       {"action": "approve_and_send"}, format="json").status_code == 403
    assert client.post("/api/v1/communications/", {
        "rollout_id": str(rollout.pk), "body": "hi",
    }, format="json").status_code == 403


def test_available_actions_follow_the_permission_table(world):
    rollout = world.send()
    actions = {
        user.username: [a["action"] for a in world.client(user).get(
            f"/api/v1/rollouts/{rollout.pk}/").data["available_actions"]]
        for user in (world.csi, world.head, world.univ_a, world.member_a)
    }
    assert actions == {
        "csi": [], "head": [], "univ_a": ["approve", "request_edits"], "member_a": [],
    }


def test_university_members_comment_but_cannot_log_interactions(world):
    rollout = world.send()
    member = world.actor(world.member_a)
    with pytest.raises(PermissionDeniedError):
        communications.post_communication(member, rollout=rollout, body="call",
                                          entry_type="interaction_log", channel="call")
    response = world.client(world.member_a).post("/api/v1/communications/", {
        "rollout_id": str(rollout.pk), "body": "Looks good",
    }, format="json")
    assert response.status_code == 201
    assert response.data["visibility"] == "external"
    titles = set(world.head.notifications.values_list("title", flat=True))
    assert "UA commented on PY101 Python" in titles


def test_csi_talk_during_the_head_review_stays_internal(world):
    rollout = world.send()
    csi = world.actor(world.csi)
    communications.post_communication(csi, rollout=rollout, body="Shared with UA")
    world.act(rollout, world.univ_a, "request_edits", "Shorter labs")
    communications.post_communication(csi, rollout=rollout, body="Working on it")
    world.version(rollout)
    world.act(rollout, world.csi, "submit_to_csi_head")
    communications.post_communication(csi, rollout=rollout, body="Head, please check v1")

    bodies = [entry["body"] for entry in world.client(world.univ_a).get(
        f"/api/v1/communications/?rollout={rollout.pk}").data]
    assert bodies == ["Shared with UA", "Requested edits: Shorter labs", "Working on it"]
    internal = [entry["body"] for entry in world.client(world.head).get(
        f"/api/v1/communications/?rollout={rollout.pk}").data if entry["visibility"] == "internal"]
    assert internal == ["Head, please check v1"]
    audit = world.client(world.univ_a).get(f"/api/v1/audit-logs/?rollout={rollout.pk}").data
    assert audit and all(entry["after_data"] == {} for entry in audit)
    assert "status_changed:submit_to_csi_head" not in {entry["event_type"] for entry in audit}


def test_course_discussion_is_csi_only(world):
    world.send()
    response = world.client(world.csi).post("/api/v1/communications/", {
        "course_id": str(world.course.pk), "body": "Should we split module 4?",
    }, format="json")
    assert response.status_code == 201
    assert response.data["visibility"] == "internal"
    assert response.data["rollout"] is None
    assert world.client(world.univ_a).get(
        f"/api/v1/communications/?course={world.course.pk}").data == []
    assert world.client(world.univ_a).post("/api/v1/communications/", {
        "course_id": str(world.course.pk), "body": "x",
    }, format="json").status_code == 403
    titles = set(world.head.notifications.values_list("title", flat=True))
    assert "Csi commented on the PY101 Python discussion" in titles


def test_only_the_university_decides_on_its_rollout(world):
    rollout = world.send()
    for user in (world.csi, world.head):
        response = world.client(user).post(f"/api/v1/rollouts/{rollout.pk}/transition/", {
            "action": "approve", "on_behalf_of": "Dean A", "reason": "Confirmed on call",
        }, format="json")
        assert response.status_code == 403
    response = world.client(world.univ_a).post(f"/api/v1/rollouts/{rollout.pk}/transition/",
                                               {"action": "approve"}, format="json")
    assert response.data["status"] == "approved_by_university"
