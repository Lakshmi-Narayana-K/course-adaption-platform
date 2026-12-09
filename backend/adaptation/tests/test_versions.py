import pytest

from adaptation.exceptions import DomainError, ImmutableRecordError
from adaptation.interactors import courses as course_ops
from adaptation.models import AuditLog


def test_base_and_rollout_versions_number_independently(world):
    csi = world.actor(world.csi)
    rollout = world.share()
    assert [world.version(rollout).label for _ in range(2)] == ["v1", "v2"]
    base_v2 = course_ops.upload_base_version(csi, world.course, artifact_url="https://e.com/2")
    assert base_v2.label == "v2"

    rollout.refresh_from_db()
    assert rollout.base_version == world.base
    assert rollout.current_version.label == "v2"
    assert world.share(world.uni_b).base_version == base_v2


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
    rollout = world.share()
    world.version(rollout)
    world.version(rollout)
    data = world.client(world.univ_a).get(f"/api/v1/rollouts/{rollout.pk}/").data
    assert [(v["label"], v["is_base"]) for v in data["versions"]] == [
        ("v2", False), ("v1", False), ("v1", True),
    ]
    assert data["current_version"]["label"] == "v2"


def test_university_sees_its_shared_base_and_own_versions_only(world):
    own = world.share(world.uni_a)
    other = world.share(world.uni_b)
    own_version = world.version(own)
    world.version(other)
    course_ops.upload_base_version(world.actor(world.csi), world.course,
                                   artifact_url="https://e.com/unshared")
    data = world.client(world.univ_a).get(f"/api/v1/courses/{world.course.pk}/versions/").data
    assert {v["id"] for v in data} == {str(world.base.pk), str(own_version.pk)}


def test_upload_versions_through_the_api(world):
    client = world.client(world.csi)
    response = client.post(f"/api/v1/courses/{world.course.pk}/versions/",
                           {"artifact_url": "https://e.com/v2", "notes": "Second"},
                           format="json")
    assert response.status_code == 201
    assert response.data["label"] == "v2"
    rollout = world.share()
    response = client.post(f"/api/v1/rollouts/{rollout.pk}/versions/",
                           {"artifact_url": "https://e.com/ua1"}, format="json")
    assert response.status_code == 201
    assert response.data["university_code"] == "UA"
