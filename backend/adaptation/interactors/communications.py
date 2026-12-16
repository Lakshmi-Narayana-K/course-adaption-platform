from django.db import transaction
from django.utils import timezone

from adaptation.constants.enums import (
    CONTENT_PHASE_STATUSES,
    CSI_HEAD_REVIEW_STATUSES,
    AuditEntityType,
    CommunicationChannel,
    CommunicationEntryType,
    Role,
    RolloutStatus,
    Visibility,
)
from adaptation.constants.permissions import Permission
from adaptation.domain import access_policy as policy
from adaptation.domain.access_policy import Actor
from adaptation.domain.audit import record_audit
from adaptation.exceptions import DomainError
from adaptation.models import CommunicationEntry, Course, CourseRollout, UniversityContact
from adaptation.storages.artifact_storage import ArtifactStorageService

# Reasons exchanged between CSI, Content Team, and Program Ops are strictly internal.
INTERNAL_REASONS = frozenset({"request_content_fixes", "return_to_csi"})
UNIVERSITY_VISIBLE_REASONS = frozenset({"adaptation_declined"})
INTERNAL_DISCUSSION_STATUSES = (
    CSI_HEAD_REVIEW_STATUSES | CONTENT_PHASE_STATUSES | {RolloutStatus.PREPARING_FOR_UNIVERSITY}
)


def visibility_for(actor: Actor, rollout: CourseRollout | None, reason_for: str = "") -> str:
    """CSI prep, Head review, post-approval internal work (Content Team + Program Ops),
    and course-level discussion stay internal; university talks stay external."""
    if reason_for in UNIVERSITY_VISIBLE_REASONS:
        return Visibility.EXTERNAL
    if actor.is_university_scoped:
        return Visibility.EXTERNAL
    if (rollout is None or rollout.status in INTERNAL_DISCUSSION_STATUSES
            or actor.role in (Role.CONTENT_TEAM, Role.PROGRAM_OPS)
            or reason_for in INTERNAL_REASONS):
        return Visibility.INTERNAL
    return Visibility.EXTERNAL


@transaction.atomic
def post_communication(
    actor: Actor,
    *,
    body: str,
    rollout: CourseRollout | None = None,
    course: Course | None = None,
    entry_type: str = CommunicationEntryType.COMMENT,
    channel: str = CommunicationChannel.PLATFORM,
    occurred_at=None,
    participants_text: str = "",
    contacts: list[UniversityContact] | None = None,
    attachment_file=None,
    attachment_url: str = "",
    on_behalf_of: str = "",
    reason_for: str = "",
) -> CommunicationEntry:
    if rollout is not None:
        rollout.refresh_from_db(fields=["status"])
        course = rollout.course
    if course is None:
        raise DomainError("A message must belong to a rollout or a course.")
    if not (body or "").strip():
        raise DomainError("Message body cannot be empty.", code="body_required")

    policy.ensure_can_post_communication(actor, entry_type=entry_type)
    policy.ensure_on_behalf_of_allowed(actor, on_behalf_of)
    if rollout is None:
        policy.require(actor, Permission.VIEW_INTERNAL)
    else:
        policy.ensure_university_access(actor, rollout.university_id)

    contacts = contacts or []
    if contacts and rollout is None:
        raise DomainError("Contacts can only be tagged on a university's rollout.")
    if any(contact.university_id != rollout.university_id for contact in contacts):
        raise DomainError("Contacts must belong to the rollout's university.")
    if entry_type == CommunicationEntryType.COMMENT:
        channel = CommunicationChannel.PLATFORM
    elif rollout is None:
        raise DomainError("Calls, emails and meetings are logged on a university's rollout.")
    elif channel == CommunicationChannel.PLATFORM:
        raise DomainError("Interaction logs need an offline channel: call, email or meeting.")

    visibility = visibility_for(actor, rollout, reason_for)
    entry = CommunicationEntry(
        course=course,
        rollout=rollout,
        entry_type=entry_type,
        channel=channel,
        visibility=visibility,
        author=actor.user,
        on_behalf_of=on_behalf_of,
        participants_text=participants_text,
        occurred_at=occurred_at or timezone.now(),
        body=body,
        attachment_url=attachment_url,
    )
    ArtifactStorageService.attach(entry, file_field="attachment_file",
                                  uploaded_file=attachment_file, name_field="attachment_name")
    entry.save()
    entry.contacts.set(contacts)

    record_audit(
        entity_type=AuditEntityType.COMMUNICATION,
        actor_user=actor.user,
        event_type=f"{entry_type}_posted",
        rollout=rollout,
        course=course,
        on_behalf_of=on_behalf_of,
        after={"entry_id": str(entry.pk), "channel": channel, "visibility": visibility,
               **({"reason_for": reason_for} if reason_for else {})},
    )
    return entry
