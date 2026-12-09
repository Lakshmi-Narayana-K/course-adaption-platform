import pytest
from django.core.management import call_command
from django.db import IntegrityError

from adaptation.constants.enums import (
    AuditEntityType,
    ChangeRequestStatus,
    PublishStatus,
    RolloutStatus,
    SlaStatus,
)
from adaptation.exceptions import ImmutableRecordError
from adaptation.interactors import courses as course_ops
from adaptation.interactors.common import sla_snapshot
from adaptation.models import AuditLog, ChangeRequest, CourseRollout, CourseVersion


def test_published_version_cannot_be_edited_or_deleted(world):
    world.base.changelog = "tampered"
    with pytest.raises(ImmutableRecordError):
        world.base.save()
    with pytest.raises(ImmutableRecordError):
        world.base.delete()


def test_draft_version_can_be_edited_then_published_and_frozen(world):
    draft = course_ops.create_base_version(world.actor(world.content), world.course,
                                           version_label="v2.0", publish=False,
                                           artifact_url="https://example.com/v2")
    draft.changelog = "edited while draft"
    draft.save()
    course_ops.publish_version(world.actor(world.content), draft)
    draft.refresh_from_db()
    assert draft.publish_status == PublishStatus.PUBLISHED
    draft.changelog = "edited after publish"
    with pytest.raises(ImmutableRecordError):
        draft.save()


def test_audit_log_is_append_only(world):
    world.share()
    entry = AuditLog.objects.first()
    entry.event_type = "rewritten"
    with pytest.raises(ImmutableRecordError):
        entry.save()
    with pytest.raises(ImmutableRecordError):
        entry.delete()
    with pytest.raises(ImmutableRecordError):
        AuditLog.objects.all().update(event_type="x")
    with pytest.raises(ImmutableRecordError):
        AuditLog.objects.all().delete()


def test_rollout_is_unique_per_university_course_term(world):
    rollout = world.share()
    with pytest.raises(IntegrityError):
        CourseRollout.objects.create(
            university=rollout.university, course=rollout.course, term=rollout.term,
            base_version=world.base, active_version=world.base,
            status_changed_at=rollout.status_changed_at, shared_by=world.csi,
            shared_at=rollout.shared_at,
        )


def test_share_records_base_shared_audit(world):
    rollout = world.share()
    log = AuditLog.objects.get(rollout=rollout)
    assert log.entity_type == AuditEntityType.ROLLOUT
    assert log.event_type == "base_shared"
    assert log.to_status == RolloutStatus.BASE_SHARED
    assert log.actor == world.csi


@pytest.mark.django_db(transaction=True)
def test_seed_covers_every_status_and_sla_state():
    call_command("seed_demo_data")
    rollout_statuses = set(CourseRollout.objects.values_list("status", flat=True))
    request_statuses = set(ChangeRequest.objects.values_list("status", flat=True))
    sla_states = {sla_snapshot(cr).status for cr in ChangeRequest.objects.all()}
    assert rollout_statuses == set(RolloutStatus.values)
    assert request_statuses == set(ChangeRequestStatus.values)
    assert sla_states == set(SlaStatus.values)
    assert CourseVersion.objects.filter(is_deviation_from_base=True).exists()
