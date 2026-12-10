from adaptation.models import AuditLog
from adaptation.tests.conftest import docx_upload, gdoc


def _transition(client, rollout_id, action, **extra):
    return client.post(f"/api/v1/rollouts/{rollout_id}/transition/",
                       {"action": action, **extra}, format="json")


def test_full_flow_through_the_api(world):
    csi = world.client(world.csi)
    head = world.client(world.head)
    univ = world.client(world.univ_a)

    course = csi.post("/api/v1/courses/", {"code": "DSA", "title": "DSA"}, format="json").data
    base = csi.post(f"/api/v1/courses/{course['id']}/versions/",
                    {"artifact_url": gdoc("dsa-v1")}, format="json").data
    assert base["review_status"] == "awaiting_csi_head"
    raise_payload = {
        "course_id": course["id"], "term_id": str(world.term.pk),
        "university_ids": [str(world.uni_a.pk), str(world.uni_b.pk)],
    }
    blocked = csi.post("/api/v1/rollouts/", raise_payload, format="json")
    assert blocked.status_code == 400
    assert blocked.data["code"] == "no_approved_base"
    pending = head.get("/api/v1/courses/", {"pending_review": 1}).data
    assert [c["code"] for c in pending] == ["DSA"]
    assert csi.post(f"/api/v1/versions/{base['id']}/review/",
                    {"action": "approve"}, format="json").status_code == 403
    approved = head.post(f"/api/v1/versions/{base['id']}/review/",
                         {"action": "approve"}, format="json")
    assert approved.data["review_status"] == "approved"
    raised = csi.post("/api/v1/rollouts/", raise_payload, format="json")
    assert raised.status_code == 201
    assert {r["status"] for r in raised.data} == {"awaiting_csi_head"}
    assert {r["waiting_on"] for r in raised.data} == {"csi_head"}
    rollout_id = next(r["id"] for r in raised.data if r["university"]["code"] == "UA")
    assert univ.get(f"/api/v1/rollouts/{rollout_id}/").status_code == 404

    sent = head.post("/api/v1/rollouts/bulk-transition/", {
        "rollout_ids": [r["id"] for r in raised.data], "action": "approve_and_send",
    }, format="json")
    assert sent.status_code == 200
    assert {r["status"] for r in sent.data} == {"awaiting_university_review"}
    assert [a["action"] for a in univ.get(
        f"/api/v1/rollouts/{rollout_id}/").data["available_actions"]] == [
        "approve", "request_edits",
    ]

    assert _transition(univ, rollout_id, "request_edits").status_code == 400
    edits = _transition(univ, rollout_id, "request_edits", reason="Reorder the tree modules")
    assert edits.data["status"] == "university_edits_requested"
    assert edits.data["edit_sla"]["status"] == "on_track"

    version = csi.post(f"/api/v1/rollouts/{rollout_id}/versions/",
                       {"artifact_file": docx_upload("dsa-ua-v1.docx"),
                        "notes": "Reordered"}, format="multipart").data
    assert univ.get(f"/api/v1/rollouts/{rollout_id}/").data["current_version"]["label"] == "v1"
    assert univ.get(f"/api/v1/rollouts/{rollout_id}/").data["current_version"]["is_base"]
    resubmitted = _transition(csi, rollout_id, "submit_to_csi_head")
    assert resubmitted.data["status"] == "awaiting_csi_head"
    masked = univ.get(f"/api/v1/rollouts/{rollout_id}/").data
    assert masked["status"] == "university_edits_requested"
    assert masked["available_actions"] == []

    resent = _transition(head, rollout_id, "approve_and_send")
    assert resent.data["status"] == "awaiting_university_review"
    assert str(univ.get(f"/api/v1/rollouts/{rollout_id}/").data["current_version"]["id"]) == (
        str(version["id"])
    )
    approved = _transition(univ, rollout_id, "approve", reason="Committee approved")
    assert approved.data["status"] == "approved_by_university"
    assert _transition(csi, rollout_id, "hand_over_to_content").data["status"] == (
        "with_content_team")
    assert univ.get(f"/api/v1/rollouts/{rollout_id}/").data["status"] == "approved_by_university"
    assert _transition(head, rollout_id, "go_live").status_code == 403
    content = world.client(world.content)
    assert _transition(content, rollout_id, "go_live").data["status"] == "live"

    events = list(AuditLog.objects.filter(rollout_id=rollout_id)
                  .values_list("event_type", flat=True))
    assert events == [
        "raised_for_approval", "status_changed:approve_and_send",
        "status_changed:request_edits", "comment_posted", "version_uploaded",
        "status_changed:submit_to_csi_head", "status_changed:approve_and_send",
        "status_changed:approve", "status_changed:hand_over_to_content",
        "status_changed:go_live",
    ]
    university_view = [entry["event_type"] for entry in univ.get(
        f"/api/v1/audit-logs/?rollout={rollout_id}").data]
    assert university_view == [
        "sent_to_university", "status_changed:request_edits", "comment_posted",
        "sent_to_university", "status_changed:approve", "status_changed:go_live",
    ]


def test_invalid_actions_return_clear_errors(world):
    rollout = world.raise_rollout()
    client = world.client(world.csi)
    response = _transition(client, rollout.pk, "go_live")
    assert response.status_code == 400
    assert "not allowed" in response.data["detail"]
    assert _transition(client, rollout.pk, "nope").status_code == 400
    assert world.client(world.head).post("/api/v1/rollouts/bulk-transition/", {
        "rollout_ids": [str(rollout.pk)], "action": "request_changes",
    }, format="json").status_code == 400


def test_meta_exposes_enums_permissions_and_workflows(world):
    data = world.client(world.univ_a).get("/api/v1/meta/").data
    assert [s["value"] for s in data["enums"]["RolloutStatus"]] == [
        "awaiting_csi_head", "csi_head_changes_requested", "awaiting_university_review",
        "university_edits_requested", "approved_by_university", "with_content_team", "live",
    ]
    assert data["role_permissions"]["platform_admin"] == ["view_dashboard", "view_internal"]
    assert {t["action"] for t in data["workflows"]["rollout"]} == {
        "approve_and_send", "request_changes", "submit_to_csi_head", "approve",
        "request_edits", "hand_over_to_content", "go_live",
    }
