import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from adaptation.exceptions import DomainError, ImmutableRecordError
from adaptation.interactors import courses as course_ops
from adaptation.models import AuditLog
from adaptation.storages.artifact_storage import DOCX_CONTENT_TYPE
from adaptation.tests.conftest import docx_upload, gdoc


def test_base_and_rollout_versions_number_independently(world):
    rollout = world.raise_rollout()
    assert [world.version(rollout).label for _ in range(2)] == ["v1", "v2"]
    base_v2 = world.approved_base(gdoc("2"))
    assert base_v2.label == "v2"

    rollout.refresh_from_db()
    assert rollout.base_version == world.base
    assert rollout.current_version.label == "v2"
    assert world.raise_rollout(world.uni_b).base_version == base_v2


def test_rollout_flags_a_newer_base_until_a_later_version_is_uploaded(world):
    rollout = world.raise_rollout()
    world.version(rollout)
    url = f"/api/v1/rollouts/{rollout.pk}/"
    csi = world.client(world.csi)
    assert csi.get(url).data["newer_base_version_number"] is None

    pending = course_ops.upload_base_version(world.actor(world.csi), world.course,
                                             artifact_url=gdoc("2"), ask_csi_head=True)
    assert csi.get(url).data["newer_base_version_number"] is None
    course_ops.review_base_version(world.actor(world.head), pending, action="approve")
    assert csi.get(url).data["newer_base_version_number"] == 2
    listed = csi.get("/api/v1/rollouts/", {"course": world.course.pk}).data
    assert listed[0]["newer_base_version_number"] == 2

    world.version(rollout)
    assert csi.get(url).data["newer_base_version_number"] is None


def test_rollout_versions_carry_the_university_code(world):
    rollout = world.raise_rollout()
    data = world.client(world.csi).get(f"/api/v1/rollouts/{rollout.pk}/").data
    assert data["current_version"]["university_code"] is None
    world.version(rollout)
    data = world.client(world.csi).get(f"/api/v1/rollouts/{rollout.pk}/").data
    assert data["current_version"]["university_code"] == world.uni_a.code


def test_course_codes_are_stored_uppercase_without_spaces(world):
    csi = world.actor(world.csi)
    course = course_ops.create_course(csi, program=world.program,
                                      data={"code": " ds 202 ", "title": "DBMS 2"})
    assert course.code == "DS202"
    with pytest.raises(DomainError, match="already exists"):
        course_ops.create_course(csi, program=world.program, data={"code": "Ds202", "title": "x"})
    head = world.actor(world.head)
    assert course_ops.update_course(head, course, {"code": "db 301"}).code == "DB301"


def test_versions_need_a_link_or_file(world):
    with pytest.raises(DomainError, match="link or upload a file"):
        course_ops.upload_base_version(world.actor(world.csi), world.course)


def test_versions_are_immutable_and_audit_is_append_only(world):
    world.base.notes = "edited"
    with pytest.raises(ImmutableRecordError):
        world.base.save()
    with pytest.raises(ImmutableRecordError):
        world.base.delete()
    with pytest.raises(ImmutableRecordError):
        AuditLog.objects.all().update(event_type="x")
    with pytest.raises(ImmutableRecordError):
        AuditLog.objects.first().delete()


def test_rollout_detail_lists_the_version_timeline(world):
    rollout = world.raise_rollout()
    world.version(rollout)
    world.version(rollout)
    world.act(rollout, world.head, "approve_and_send")
    data = world.client(world.univ_a).get(f"/api/v1/rollouts/{rollout.pk}/").data
    assert [(v["label"], v["is_base"]) for v in data["versions"]] == [
        ("v2", False), ("v1", False), ("v1", True),
    ]
    assert data["current_version"]["label"] == "v2"


def test_university_sees_its_released_base_and_own_versions_only(world):
    own = world.raise_rollout(world.uni_a)
    other = world.raise_rollout(world.uni_b)
    own_version = world.version(own)
    world.version(other)
    for rollout in (own, other):
        world.act(rollout, world.head, "approve_and_send")
    course_ops.upload_base_version(world.actor(world.csi), world.course,
                                   artifact_url=gdoc("unshared"))
    world.act(own, world.univ_a, "request_edits", "One more lab")
    world.version(own)
    data = world.client(world.univ_a).get(f"/api/v1/courses/{world.course.pk}/versions/").data
    assert {v["id"] for v in data} == {str(world.base.pk), str(own_version.pk)}


def test_upload_versions_through_the_api(world):
    client = world.client(world.csi)
    response = client.post(f"/api/v1/courses/{world.course.pk}/versions/",
                           {"artifact_url": gdoc("v2"), "notes": "Second"},
                           format="json")
    assert response.status_code == 201
    assert response.data["label"] == "v2"
    rollout = world.raise_rollout()
    response = client.post(f"/api/v1/rollouts/{rollout.pk}/versions/",
                           {"artifact_file": docx_upload("ua.docx")}, format="multipart")
    assert response.status_code == 201
    assert response.data["university_code"] == "UA"
    assert response.data["artifact_file_url"] == f"/api/v1/versions/{response.data['id']}/document/"
    assert response.data["artifact_original_name"] == "ua.docx"


@pytest.mark.parametrize("link", ["https://example.com/outline", "https://evil.docs.google.com.x/y"])
def test_links_must_be_google_docs(world, link):
    with pytest.raises(DomainError, match="Google Doc"):
        course_ops.upload_base_version(world.actor(world.csi), world.course, artifact_url=link)


@pytest.mark.parametrize(("name", "content"), [
    ("outline.pdf", b"%PDF-1.4"),
    ("outline.docx", b"not a zip at all"),
])
def test_uploads_must_be_word_documents(world, name, content):
    with pytest.raises(DomainError, match="Word"):
        course_ops.upload_base_version(world.actor(world.csi), world.course,
                                       artifact_file=SimpleUploadedFile(name, content))


def test_document_is_served_inline_only_within_scope(world):
    own = world.raise_rollout(world.uni_a)
    version = world.version(own, artifact_file=docx_upload("ua-v1.docx"))
    world.act(own, world.head, "approve_and_send")
    url = f"/api/v1/versions/{version.pk}/document/"

    response = world.client(world.univ_a).get(url)
    assert response.status_code == 200
    assert response["Content-Type"] == DOCX_CONTENT_TYPE
    assert response["Content-Disposition"].startswith("inline")
    assert b"".join(response.streaming_content).startswith(b"PK")

    assert world.client(world.platform).get(url).status_code == 200
    assert world.client(world.univ_b).get(url).status_code == 404
    assert world.client(world.univ_a).get(
        f"/api/v1/versions/{world.base.pk}/document/").status_code == 404


def test_communication_attachments_are_scoped_to_the_university(world):
    rollout = world.send(world.uni_a)
    client = world.client(world.csi)
    entry = client.post("/api/v1/communications/", {
        "rollout_id": str(rollout.pk), "body": "Minutes",
        "attachment_file": SimpleUploadedFile("minutes.txt", b"notes"),
    }, format="multipart").data
    assert entry["attachment_file_url"] == f"/api/v1/communications/{entry['id']}/attachment/"
    assert client.get(entry["attachment_file_url"]).status_code == 200
    assert world.client(world.univ_a).get(entry["attachment_file_url"]).status_code == 200
    assert world.client(world.univ_b).get(entry["attachment_file_url"]).status_code == 404
