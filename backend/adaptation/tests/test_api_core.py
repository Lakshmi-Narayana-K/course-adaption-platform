import tempfile

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from adaptation.constants.enums import ChangeRequestStatus, RolloutStatus
from adaptation.interactors import change_requests as cr_ops


@pytest.fixture(autouse=True)
def media_root(settings):
    with tempfile.TemporaryDirectory() as directory:
        settings.MEDIA_ROOT = directory
        yield


# ---------------------------------------------------------------- courses & versions


def test_content_creates_course_and_uploads_base_version_file(world):
    client = world.client(world.content)
    course = client.post("/api/v1/courses/", {"code": "DB201", "title": "Databases",
                                              "base_content_hours": "48"}, format="json")
    assert course.status_code == 201
    upload = SimpleUploadedFile("syllabus.pdf", b"%PDF-1.4 demo", content_type="application/pdf")
    version = client.post(f"/api/v1/courses/{course.data['id']}/versions/",
                          {"version_label": "v1.0", "publish": "true", "artifact_file": upload},
                          format="multipart")
    assert version.status_code == 201
    assert version.data["artifact_original_name"] == "syllabus.pdf"
    assert version.data["artifact_file_url"].endswith(".pdf")
    assert version.data["publish_status"] == "published"


def test_base_version_requires_link_or_file(world):
    response = world.client(world.content).post(
        f"/api/v1/courses/{world.course.pk}/versions/", {"version_label": "v9"}, format="json"
    )
    assert response.status_code == 400
    assert response.data["code"] == "artifact_required"


def test_duplicate_version_label_rejected(world):
    response = world.client(world.content).post(
        f"/api/v1/courses/{world.course.pk}/versions/",
        {"version_label": "v1.0", "artifact_url": "https://example.com/dup"}, format="json",
    )
    assert response.status_code == 400
    assert response.data["code"] == "duplicate_version_label"


def test_university_user_cannot_create_courses(world):
    response = world.client(world.univ_a).post("/api/v1/courses/",
                                               {"code": "X", "title": "X"}, format="json")
    assert response.status_code == 403


def test_publish_draft_version_via_api(world):
    client = world.client(world.content)
    draft = client.post(f"/api/v1/courses/{world.course.pk}/versions/",
                        {"version_label": "v2.0", "artifact_url": "https://example.com/v2"},
                        format="json").data
    assert draft["publish_status"] == "draft"
    published = client.post(f"/api/v1/versions/{draft['id']}/publish/")
    assert published.data["publish_status"] == "published"
    again = client.post(f"/api/v1/versions/{draft['id']}/publish/")
    assert again.status_code == 400


# ---------------------------------------------------------------- contacts & reference data


def test_csi_manages_contacts_and_others_cannot(world):
    payload = {"university_id": str(world.uni_a.pk), "name": "PM A", "designation": "pm",
               "email": "pm@example.edu"}
    created = world.client(world.csi).post("/api/v1/contacts/", payload, format="json")
    assert created.status_code == 201
    updated = world.client(world.csi).patch(f"/api/v1/contacts/{created.data['id']}/",
                                            {"phone": "999"}, format="json")
    assert updated.data["phone"] == "999"
    assert world.client(world.content).post("/api/v1/contacts/", payload,
                                            format="json").status_code == 403


def test_contacts_are_scoped_for_university_users(world):
    codes = {row["university_code"] for row in
             world.client(world.univ_a).get("/api/v1/contacts/").data}
    assert codes == {"UA"}


def test_meta_exposes_workflow_definitions(world):
    data = world.client(world.csi).get("/api/v1/meta/").data
    actions = {row["action"] for row in data["workflows"]["rollout"]}
    assert {"approve", "close", "conflict_keep_approved"} <= actions
    assert len(world.client(world.csi).get("/api/v1/teams/").data) == 6


# ---------------------------------------------------------------- rollouts


def test_share_base_version_creates_rollouts_per_university(world):
    response = world.client(world.csi).post("/api/v1/rollouts/", {
        "base_version_id": str(world.base.pk), "term_id": str(world.term.pk),
        "university_ids": [str(world.uni_a.pk), str(world.uni_b.pk)],
    }, format="json")
    assert response.status_code == 201
    assert {row["status"] for row in response.data} == {RolloutStatus.BASE_SHARED}
    duplicate = world.client(world.csi).post("/api/v1/rollouts/", {
        "base_version_id": str(world.base.pk), "term_id": str(world.term.pk),
        "university_ids": [str(world.uni_a.pk)],
    }, format="json")
    assert duplicate.status_code == 400


def test_draft_base_version_cannot_be_shared(world):
    client = world.client(world.content)
    draft = client.post(f"/api/v1/courses/{world.course.pk}/versions/",
                        {"version_label": "v2.0", "artifact_url": "https://example.com/v2"},
                        format="json").data
    response = world.client(world.csi).post("/api/v1/rollouts/", {
        "base_version_id": draft["id"], "term_id": str(world.term.pk),
        "university_ids": [str(world.uni_a.pk)],
    }, format="json")
    assert response.status_code == 400


def test_rollout_detail_exposes_actions_and_blockers(world):
    rollout = world.share()
    csi_view = world.client(world.csi).get(f"/api/v1/rollouts/{rollout.pk}/").data
    assert {a["action"] for a in csi_view["available_actions"]} == {"adopt_as_is"}
    assert csi_view["completion_blockers"]
    univ_view = world.client(world.univ_a).get(f"/api/v1/rollouts/{rollout.pk}/").data
    assert {a["action"] for a in univ_view["available_actions"]} == {"adopt_as_is"}
    leader_view = world.client(world.leader).get(f"/api/v1/rollouts/{rollout.pk}/").data
    assert leader_view["available_actions"] == []


def test_rollout_transition_api_and_reason_errors(world):
    rollout = world.share()
    client = world.client(world.csi)
    adopted = client.post(f"/api/v1/rollouts/{rollout.pk}/transition/",
                          {"action": "adopt_as_is"}, format="json")
    assert adopted.data["status"] == RolloutStatus.ADOPTED_AS_IS
    missing_reason = client.post(f"/api/v1/rollouts/{rollout.pk}/transition/",
                                 {"action": "skip_validation"}, format="json")
    assert missing_reason.status_code == 400
    assert missing_reason.data["code"] == "reason_required"
    invalid = client.post(f"/api/v1/rollouts/{rollout.pk}/transition/",
                          {"action": "close"}, format="json")
    assert invalid.data["code"] == "invalid_transition"


def test_record_approval_with_evidence_file(world):
    rollout = world.share()
    evidence = SimpleUploadedFile("approval.eml", b"From: dean", content_type="message/rfc822")
    response = world.client(world.csi).post(f"/api/v1/rollouts/{rollout.pk}/approvals/", {
        "approval_type": "bos", "decision": "approved", "approver_contact_id":
        str(world.contact_a.pk), "evidence_file": evidence,
    }, format="multipart")
    assert response.status_code == 201
    assert response.data["approver_name"] == "Dean A"
    assert response.data["evidence_file_url"]


def test_approval_contact_must_belong_to_rollout_university(world):
    rollout = world.share()
    response = world.client(world.csi).post(f"/api/v1/rollouts/{rollout.pk}/approvals/", {
        "approval_type": "bos", "decision": "approved",
        "approver_contact_id": str(world.contact_b.pk),
    }, format="json")
    assert response.status_code == 400


def test_checklist_update_is_csi_only_and_audited(world):
    rollout = world.share()
    payload = {"checklist_syllabus_aligned": True,
               "course_links_json": [{"label": "LMS", "url": "https://lms.example.com"}]}
    assert world.client(world.content).patch(f"/api/v1/rollouts/{rollout.pk}/", payload,
                                             format="json").status_code == 403
    response = world.client(world.csi).patch(f"/api/v1/rollouts/{rollout.pk}/", payload,
                                             format="json")
    assert response.data["checklist_syllabus_aligned"] is True
    assert rollout.audit_logs.filter(event_type="rollout_updated").exists()
    bad_link = world.client(world.csi).patch(f"/api/v1/rollouts/{rollout.pk}/",
                                             {"course_links_json": [{"label": "x"}]},
                                             format="json")
    assert bad_link.status_code == 400


# ---------------------------------------------------------------- change requests


def _create_cr(client, rollout, **extra):
    payload = {"rollout_id": str(rollout.pk), "request_type": "syllabus_edit",
               "description": "Change module order", **extra}
    return client.post("/api/v1/change-requests/", payload, format="json")


def test_university_creates_request_with_defaults(world):
    rollout = world.share()
    response = _create_cr(world.client(world.univ_a), rollout, source="csi",
                          owner_id=world.content.pk)
    assert response.status_code == 201
    data = response.data
    assert data["reference_code"] == "CR-0001"
    assert data["source"] == "university"
    assert data["owner"]["username"] == "csi"
    assert {team["code"] for team in data["involved_teams"]} == {"csi_infra", "content"}
    assert data["sla"]["status"] == "on_track"
    assert data["rollout_status"] == RolloutStatus.IN_REVIEW
    assert _create_cr(world.client(world.univ_a), rollout).data["reference_code"] == "CR-0002"


def test_slot_feasibility_requires_structured_hours(world):
    rollout = world.share()
    client = world.client(world.csi)
    missing = _create_cr(client, rollout, request_type="slot_feasibility")
    assert missing.data["code"] == "slot_hours_required"
    mismatch = _create_cr(client, rollout, request_type="slot_feasibility", current_hours="60",
                          proposed_hours="40", proposed_classroom_hours="30",
                          proposed_self_learning_hours="5")
    assert mismatch.data["code"] == "slot_split_mismatch"
    ok = _create_cr(client, rollout, request_type="slot_feasibility", current_hours="60",
                    proposed_hours="40", proposed_classroom_hours="32",
                    proposed_self_learning_hours="8")
    assert ok.status_code == 201


def test_requests_cannot_be_logged_in_validation_states(world):
    rollout = world.share()
    client = world.client(world.csi)
    client.post(f"/api/v1/rollouts/{rollout.pk}/transition/", {"action": "adopt_as_is"},
                format="json")
    client.post(f"/api/v1/rollouts/{rollout.pk}/transition/",
                {"action": "send_to_validation"}, format="json")
    response = _create_cr(client, rollout)
    assert response.data["code"] == "rollout_not_reviewable"


def test_csi_reassigns_owner_content_and_teams(world):
    cr = world.change_request(world.share())
    team_ids = [str(world.teams["academic_ops"].pk), str(world.teams["content"].pk)]
    response = world.client(world.csi).patch(f"/api/v1/change-requests/{cr.pk}/", {
        "assigned_content_id": world.content.pk, "involved_team_ids": team_ids,
        "priority": "urgent",
    }, format="json")
    assert response.status_code == 200
    assert response.data["assigned_content"]["username"] == "content"
    assert {t["code"] for t in response.data["involved_teams"]} == {"academic_ops", "content"}
    log = cr.audit_logs.get(event_type="assigned")
    assert log.after_data["priority"] == "urgent"
    assert world.client(world.content).patch(f"/api/v1/change-requests/{cr.pk}/",
                                             {"priority": "low"},
                                             format="json").status_code == 403


def test_cannot_assign_university_user_as_owner(world):
    cr = world.change_request(world.share())
    response = world.client(world.csi).patch(f"/api/v1/change-requests/{cr.pk}/",
                                             {"owner_id": world.univ_a.pk}, format="json")
    assert response.status_code == 404


def test_change_request_filters(world):
    rollout_a = world.share(world.uni_a)
    rollout_b = world.share(world.uni_b)
    cr_a = world.change_request(rollout_a, request_type="clarification")
    cr_b = world.change_request(rollout_b)
    cr_ops.transition_change_request(world.actor(world.csi), cr_b, action="route_to_content")
    client = world.client(world.csi)

    def codes(query):
        return {row["reference_code"] for row in
                client.get(f"/api/v1/change-requests/?{query}").data}

    assert codes(f"university={world.uni_a.pk}") == {cr_a.reference_code}
    assert codes("status=with_content") == {cr_b.reference_code}
    assert codes("request_type=clarification,syllabus_edit") == {cr_a.reference_code,
                                                                 cr_b.reference_code}
    assert codes("team=content") == {cr_a.reference_code, cr_b.reference_code}
    assert codes("sla_status=on_track") == {cr_a.reference_code, cr_b.reference_code}
    assert codes("owner=me") == {cr_a.reference_code, cr_b.reference_code}
    assert codes(f"search={cr_b.reference_code}") == {cr_b.reference_code}


def test_change_request_transition_api_returns_actions(world):
    cr = world.change_request(world.share())
    response = world.client(world.csi).post(f"/api/v1/change-requests/{cr.pk}/transition/",
                                            {"action": "route_to_content"}, format="json")
    assert response.data["status"] == ChangeRequestStatus.WITH_CONTENT
    assert {a["action"] for a in response.data["available_actions"]} == {
        "mark_version_ready", "decline", "withdraw", "hold"
    }


# ---------------------------------------------------------------- slots


def test_slot_upsert_fit_status_and_preview(world):
    client = world.client(world.csi)
    payload = {"university_id": str(world.uni_a.pk), "course_id": str(world.course.pk),
               "term_id": str(world.term.pk), "allotted_hours": "50", "content_hours": "60"}
    created = client.post("/api/v1/slots/", payload, format="json")
    assert created.status_code == 201
    assert created.data["fit_status"] == "over"
    updated = client.patch(f"/api/v1/slots/{created.data['id']}/", {"allotted_hours": "64"},
                           format="json")
    assert updated.data["fit_status"] == "fits"
    assert [row["fit_status"] for row in client.get("/api/v1/slots/?fit_status=fits").data] == [
        "fits"
    ]

    world.share(world.uni_a)
    preview = client.get(f"/api/v1/courses/{world.course.pk}/slot-fit/?term={world.term.pk}")
    rows = {row["university_code"]: row for row in preview.data["rows"]}
    assert rows["UA"]["fit_status"] == "fits"
    assert rows["UA"]["rollout_status"] == RolloutStatus.BASE_SHARED
    assert rows["UB"]["fit_status"] == "unknown"


def test_slot_validation_and_permissions(world):
    payload = {"university_id": str(world.uni_a.pk), "course_id": str(world.course.pk),
               "term_id": str(world.term.pk), "allotted_hours": "-1"}
    assert world.client(world.csi).post("/api/v1/slots/", payload,
                                        format="json").status_code == 400
    payload["allotted_hours"] = "10"
    assert world.client(world.content).post("/api/v1/slots/", payload,
                                            format="json").status_code == 403
    assert world.client(world.univ_b).get("/api/v1/slots/").data == []
