import tempfile

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from adaptation.constants.enums import RolloutStatus
from adaptation.interactors import change_requests as cr_ops
from adaptation.interactors import rollouts as rollout_ops
from adaptation.models import AuditLog, CommunicationEntry, CourseVersion


@pytest.fixture(autouse=True)
def media_root(settings):
    with tempfile.TemporaryDirectory() as directory:
        settings.MEDIA_ROOT = directory
        yield


def _with_content(world, cr):
    return cr_ops.transition_change_request(world.actor(world.csi), cr, action="route_to_content")


# ---------------------------------------------------------------- communications


def test_comment_on_request_is_audited_and_touches_request(world):
    cr = world.change_request(world.share())
    before = cr.updated_at
    response = world.client(world.content).post("/api/v1/communications/", {
        "change_request_id": str(cr.pk), "body": "Looking into it", "channel": "call",
    }, format="json")
    assert response.status_code == 201
    assert response.data["channel"] == "platform"
    assert response.data["visibility"] == "internal"
    assert response.data["rollout"] == cr.rollout_id
    cr.refresh_from_db()
    assert cr.updated_at > before
    assert AuditLog.objects.filter(change_request=cr, event_type="comment_posted").exists()


def test_interaction_log_with_contacts_and_attachment(world):
    rollout = world.share()
    attachment = SimpleUploadedFile("call-notes.txt", b"notes", content_type="text/plain")
    response = world.client(world.csi).post("/api/v1/communications/", {
        "rollout_id": str(rollout.pk), "entry_type": "interaction_log", "channel": "meeting",
        "body": "Met with the dean", "participants_text": "Dean A, CSI",
        "contact_ids": [str(world.contact_a.pk)], "occurred_at": "2026-07-01T10:00:00+05:30",
        "attachment_file": attachment, "external_id": "gmail-thread-1",
    }, format="multipart")
    assert response.status_code == 201, response.data
    assert response.data["contacts"][0]["name"] == "Dean A"
    assert response.data["attachment_name"] == "call-notes.txt"
    assert response.data["external_id"] == "gmail-thread-1"


def test_interaction_log_rules(world):
    rollout = world.share()
    client = world.client(world.csi)
    platform = client.post("/api/v1/communications/", {
        "rollout_id": str(rollout.pk), "entry_type": "interaction_log", "body": "x",
    }, format="json")
    assert platform.status_code == 400
    foreign_contact = client.post("/api/v1/communications/", {
        "rollout_id": str(rollout.pk), "entry_type": "interaction_log", "channel": "call",
        "body": "x", "contact_ids": [str(world.contact_b.pk)],
    }, format="json")
    assert foreign_contact.status_code == 400
    leader = world.client(world.leader).post("/api/v1/communications/", {
        "rollout_id": str(rollout.pk), "body": "x"}, format="json")
    assert leader.status_code == 403
    university_log = world.client(world.univ_a).post("/api/v1/communications/", {
        "rollout_id": str(rollout.pk), "entry_type": "interaction_log", "channel": "call",
        "body": "x", "visibility": "external"}, format="json")
    assert university_log.status_code == 403


def test_university_comment_defaults_to_external(world):
    rollout = world.share()
    response = world.client(world.univ_a).post("/api/v1/communications/", {
        "rollout_id": str(rollout.pk), "body": "Question from university"}, format="json")
    assert response.status_code == 201
    assert response.data["visibility"] == "external"


def test_only_csi_posts_external_messages_internally(world):
    rollout = world.share()
    response = world.client(world.content).post("/api/v1/communications/", {
        "rollout_id": str(rollout.pk), "body": "x", "visibility": "external"}, format="json")
    assert response.status_code == 403


def test_audit_log_endpoint_hides_internal_payload_from_university(world):
    cr = world.change_request(world.share())
    cr_ops.transition_change_request(world.actor(world.csi), cr, action="hold",
                                     reason="internal reasoning")
    rows = world.client(world.univ_a).get(f"/api/v1/audit-logs/?change_request={cr.pk}").data
    assert rows and all(row["after_data"] == {} for row in rows)
    internal = world.client(world.csi).get(f"/api/v1/audit-logs/?change_request={cr.pk}").data
    assert any(row["after_data"].get("reason") == "internal reasoning" for row in internal)


# ---------------------------------------------------------------- adapted versions


def test_adapted_version_resolves_many_requests_and_flags_deviation(world):
    rollout = world.share()
    first = _with_content(world, world.change_request(rollout))
    second = _with_content(world, world.change_request(rollout))
    response = world.client(world.content).post(f"/api/v1/rollouts/{rollout.pk}/versions/", {
        "version_label": "v1.1", "artifact_url": "https://example.com/v1.1",
        "is_deviation_from_base": True, "deviation_summary": "Adds pandas module",
        "resolves_change_request_ids": [str(first.pk), str(second.pk)],
    }, format="json")
    assert response.status_code == 201
    version = CourseVersion.objects.get(pk=response.data["id"])
    assert version.university_id == rollout.university_id
    assert version.term_id == rollout.term_id
    assert version.parent_version_id == world.base.pk
    assert version.is_deviation_from_base
    assert set(version.resolved_change_requests.values_list("pk", flat=True)) == {first.pk,
                                                                                  second.pk}
    rollout.refresh_from_db()
    assert rollout.active_version_id == version.pk
    assert rollout.base_version_id == world.base.pk

    listed = world.client(world.csi).get(f"/api/v1/rollouts/{rollout.pk}/versions/").data
    assert {row["version_label"] for row in listed} == {"v1.0", "v1.1"}


def test_adapted_version_rules(world):
    rollout = world.share()
    client = world.client(world.content)
    not_in_review = client.post(f"/api/v1/rollouts/{rollout.pk}/versions/", {
        "version_label": "v1.1", "artifact_url": "https://example.com/x"}, format="json")
    assert not_in_review.status_code == 400

    cr = world.change_request(rollout)
    no_summary = client.post(f"/api/v1/rollouts/{rollout.pk}/versions/", {
        "version_label": "v1.1", "artifact_url": "https://example.com/x",
        "is_deviation_from_base": True}, format="json")
    assert no_summary.data["code"] == "deviation_summary_required"

    other = world.change_request(world.share(world.uni_b))
    foreign = client.post(f"/api/v1/rollouts/{rollout.pk}/versions/", {
        "version_label": "v1.1", "artifact_url": "https://example.com/x",
        "resolves_change_request_ids": [str(other.pk)]}, format="json")
    assert foreign.status_code == 400

    university = world.client(world.univ_a).post(f"/api/v1/rollouts/{rollout.pk}/versions/", {
        "version_label": "v1.1", "artifact_url": "https://example.com/x",
        "resolves_change_request_ids": [str(cr.pk)]}, format="json")
    assert university.status_code == 403


def test_new_version_never_mutates_previous_version(world):
    rollout = world.share()
    _with_content(world, world.change_request(rollout))
    client = world.client(world.content)
    first = client.post(f"/api/v1/rollouts/{rollout.pk}/versions/", {
        "version_label": "v1.1", "artifact_url": "https://example.com/1"}, format="json").data
    second = client.post(f"/api/v1/rollouts/{rollout.pk}/versions/", {
        "version_label": "v1.2", "artifact_url": "https://example.com/2"}, format="json").data
    assert str(second["parent_version"]) == str(first["id"])
    assert CourseVersion.objects.get(pk=first["id"]).artifact_url == "https://example.com/1"


def test_approval_on_superseded_version_does_not_count(world):
    rollout = world.share()
    cr = _with_content(world, world.change_request(rollout))
    csi = world.actor(world.csi)
    rollout.refresh_from_db()
    rollout_ops.record_approval(csi, rollout, approval_type="university_academic",
                                decision="approved")
    world.client(world.content).post(f"/api/v1/rollouts/{rollout.pk}/versions/", {
        "version_label": "v1.1", "artifact_url": "https://example.com/1",
        "resolves_change_request_ids": [str(cr.pk)]}, format="json")
    cr.refresh_from_db()
    content = world.actor(world.content)
    cr = cr_ops.transition_change_request(content, cr, action="mark_version_ready")
    cr = cr_ops.transition_change_request(csi, cr, action="send_to_university")
    cr_ops.transition_change_request(csi, cr, action="resolve")
    response = world.client(world.csi).post(f"/api/v1/rollouts/{rollout.pk}/transition/",
                                            {"action": "approve"}, format="json")
    assert response.data["code"] == "transition_guard_failed"


# ---------------------------------------------------------------- validation & conflict review


def _to_validation(world, rollout):
    client = world.client(world.csi)
    client.post(f"/api/v1/rollouts/{rollout.pk}/transition/", {"action": "adopt_as_is"},
                format="json")
    client.post(f"/api/v1/rollouts/{rollout.pk}/transition/",
                {"action": "send_to_validation"}, format="json")


def test_instructor_submits_validation_via_api_with_campus_forced(world):
    rollout = world.share()
    _to_validation(world, rollout)
    response = world.client(world.instructor_a).post(
        f"/api/v1/rollouts/{rollout.pk}/validations/",
        {"outcome": "approved", "campus_id": str(world.campus_b.pk)}, format="json",
    )
    assert response.status_code == 404
    response = world.client(world.instructor_a).post(
        f"/api/v1/rollouts/{rollout.pk}/validations/", {"outcome": "approved"}, format="json",
    )
    assert response.status_code == 201
    assert response.data["campus_name"] == "A Main"
    rollout.refresh_from_db()
    assert rollout.status == RolloutStatus.VALIDATED


def test_negative_validation_requires_notes(world):
    rollout = world.share()
    _to_validation(world, rollout)
    response = world.client(world.instructor_a).post(
        f"/api/v1/rollouts/{rollout.pk}/validations/", {"outcome": "changes_needed"},
        format="json",
    )
    assert response.data["code"] == "reason_required"


def test_validation_only_when_awaiting_validation(world):
    rollout = world.share()
    response = world.client(world.instructor_a).post(
        f"/api/v1/rollouts/{rollout.pk}/validations/", {"outcome": "approved"}, format="json",
    )
    assert response.status_code == 400


def test_conflict_review_via_api(world):
    rollout = world.share()
    _to_validation(world, rollout)
    world.client(world.instructor_a).post(f"/api/v1/rollouts/{rollout.pk}/validations/", {
        "outcome": "conflict_with_approval", "notes": "Prerequisite order broken"},
        format="json")
    detail = world.client(world.csi).get(f"/api/v1/rollouts/{rollout.pk}/").data
    assert detail["status"] == RolloutStatus.CONFLICT_REVIEW
    assert {a["action"] for a in detail["available_actions"]} == {
        "conflict_requires_change", "conflict_keep_approved"
    }
    resolved = world.client(world.csi).post(f"/api/v1/rollouts/{rollout.pk}/transition/", {
        "action": "conflict_requires_change", "reason": "University must revise"},
        format="json")
    assert resolved.data["status"] == RolloutStatus.IN_REVIEW
    feedback = world.client(world.csi).get(f"/api/v1/rollouts/{rollout.pk}/validations/").data
    assert feedback[0]["outcome"] == "conflict_with_approval"


def test_university_cannot_see_other_universities_communications(world):
    rollout_b = world.share(world.uni_b)
    CommunicationEntry.objects.create(rollout=rollout_b, author=world.csi, body="hidden",
                                      visibility="external", occurred_at=rollout_b.shared_at)
    assert world.client(world.univ_a).get("/api/v1/communications/").data == []
