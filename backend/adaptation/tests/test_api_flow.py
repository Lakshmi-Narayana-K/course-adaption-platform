from adaptation.models import AuditLog
from adaptation.tests.conftest import docx_upload, gdoc


def test_full_flow_through_the_api(world):
    csi = world.client(world.csi)
    head = world.client(world.head)
    univ = world.client(world.univ_a)

    course = csi.post("/api/v1/courses/", {"code": "DSA", "title": "DSA"}, format="json").data
    csi.post(f"/api/v1/courses/{course['id']}/versions/",
             {"artifact_url": gdoc("dsa-v1")}, format="json")
    shared = csi.post("/api/v1/rollouts/", {
        "course_id": course["id"], "term_id": str(world.term.pk),
        "university_ids": [str(world.uni_a.pk)],
    }, format="json")
    assert shared.status_code == 201
    rollout_id = shared.data[0]["id"]
    assert shared.data[0]["status"] == "pending_approval"
    assert univ.get(f"/api/v1/rollouts/{rollout_id}/").status_code == 404
    approved_share = head.post(f"/api/v1/rollouts/{rollout_id}/transition/",
                               {"action": "approve_share"}, format="json")
    assert approved_share.data["status"] == "shared"

    request = univ.post("/api/v1/change-requests/", {
        "rollout_id": rollout_id, "request_type": "syllabus_edit",
        "description": "Reorder modules", "target_module_or_topic": "Trees",
    }, format="json")
    assert request.status_code == 201
    request_id = request.data["id"]
    assert univ.get(f"/api/v1/rollouts/{rollout_id}/").data["status"] == "in_review"

    version = csi.post(f"/api/v1/rollouts/{rollout_id}/versions/",
                       {"artifact_file": docx_upload("dsa-ua-v1.docx"),
                        "notes": "Reordered"}, format="multipart").data
    assert csi.get(version["artifact_file_url"]).status_code == 200
    sent = csi.post(f"/api/v1/change-requests/{request_id}/transition/", {
        "action": "send_for_review", "resolved_in_version_id": version["id"],
    }, format="json")
    assert sent.data["status"] == "pending_approval"
    assert univ.get(f"/api/v1/change-requests/{request_id}/").data["status"] == "open"
    sent = head.post(f"/api/v1/change-requests/{request_id}/transition/",
                     {"action": "approve_send"}, format="json")
    assert sent.data["status"] == "sent_for_review"
    assert [a["action"] for a in univ.get(
        f"/api/v1/change-requests/{request_id}/").data["available_actions"]] == [
        "accept", "request_changes",
    ]

    accepted = univ.post(f"/api/v1/change-requests/{request_id}/transition/",
                         {"action": "accept"}, format="json")
    assert accepted.data["status"] == "resolved"
    approved = univ.post(f"/api/v1/rollouts/{rollout_id}/transition/",
                         {"action": "approve", "reason": "Committee approved"}, format="json")
    assert approved.data["status"] == "approved"
    assert csi.post(f"/api/v1/rollouts/{rollout_id}/transition/", {"action": "go_live"},
                    format="json").status_code == 403
    live = head.post(f"/api/v1/rollouts/{rollout_id}/transition/", {"action": "go_live"},
                     format="json")
    assert live.data["status"] == "live"

    events = list(AuditLog.objects.filter(rollout_id=rollout_id)
                  .values_list("event_type", flat=True))
    assert events == [
        "share_requested", "status_changed:approve_share", "status_changed:reopened",
        "created", "version_uploaded", "status_changed:send_for_review",
        "status_changed:approve_send", "status_changed:accept", "status_changed:approve",
        "status_changed:go_live",
    ]
    university_view = [entry["event_type"] for entry in univ.get(
        f"/api/v1/audit-logs/?rollout={rollout_id}").data]
    assert university_view == [
        "shared", "status_changed:reopened", "created", "version_uploaded",
        "status_changed:send_for_review", "status_changed:accept", "status_changed:approve",
        "status_changed:go_live",
    ]


def test_invalid_actions_return_clear_errors(world):
    rollout = world.share()
    client = world.client(world.csi)
    response = client.post(f"/api/v1/rollouts/{rollout.pk}/transition/", {"action": "go_live"},
                           format="json")
    assert response.status_code == 400
    assert "not allowed" in response.data["detail"]
    response = client.post(f"/api/v1/rollouts/{rollout.pk}/transition/", {"action": "nope"},
                           format="json")
    assert response.status_code == 400


def test_meta_exposes_enums_permissions_and_workflows(world):
    data = world.client(world.univ_a).get("/api/v1/meta/").data
    assert [s["value"] for s in data["enums"]["RolloutStatus"]] == [
        "pending_approval", "sent_back", "shared", "in_review", "approved", "live",
    ]
    assert data["role_permissions"]["leadership"] == ["view_dashboard", "view_internal"]
    assert {t["action"] for t in data["workflows"]["change_request"]} == {
        "send_for_review", "approve_send", "accept", "request_changes", "reject",
        "approve_rejection", "send_back",
    }
