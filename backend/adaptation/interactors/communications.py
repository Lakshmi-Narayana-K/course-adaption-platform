from django.db import transaction
from django.utils import timezone

from adaptation.constants.enums import (
    AuditEntityType,
    CommunicationChannel,
    CommunicationEntryType,
    Visibility,
)
from adaptation.domain import access_policy as policy
from adaptation.domain.access_policy import Actor
from adaptation.domain.audit import record_audit
from adaptation.exceptions import DomainError
from adaptation.models import ChangeRequest, CommunicationEntry, CourseRollout, UniversityContact
from adaptation.notifications import recipients
from adaptation.notifications.dispatcher import notify
from adaptation.storages.artifact_storage import ArtifactStorageService


@transaction.atomic
def post_communication(
    actor: Actor,
    *,
    body: str,
    rollout: CourseRollout | None = None,
    change_request: ChangeRequest | None = None,
    entry_type: str = CommunicationEntryType.COMMENT,
    channel: str = CommunicationChannel.PLATFORM,
    visibility: str = Visibility.INTERNAL,
    occurred_at=None,
    participants_text: str = "",
    contacts: list[UniversityContact] | None = None,
    attachment_file=None,
    attachment_url: str = "",
    external_id: str | None = None,
    on_behalf_of: str = "",
) -> CommunicationEntry:
    if change_request is not None:
        rollout = change_request.rollout
    if rollout is None:
        raise DomainError("A message must belong to a rollout or a change request.")
    if not (body or "").strip():
        raise DomainError("Message body cannot be empty.", code="body_required")

    policy.ensure_university_access(actor, rollout.university_id)
    policy.ensure_can_post_communication(actor, visibility=visibility, entry_type=entry_type)
    policy.ensure_on_behalf_of_allowed(actor, on_behalf_of)

    contacts = contacts or []
    if any(contact.university_id != rollout.university_id for contact in contacts):
        raise DomainError("Contacts must belong to the rollout's university.")
    if entry_type == CommunicationEntryType.COMMENT:
        channel = CommunicationChannel.PLATFORM
    elif channel == CommunicationChannel.PLATFORM:
        raise DomainError("Interaction logs need an offline channel: call, email or meeting.")

    entry = CommunicationEntry(
        change_request=change_request,
        rollout=rollout,
        entry_type=entry_type,
        channel=channel,
        visibility=visibility,
        author=actor.user,
        on_behalf_of=on_behalf_of,
        participants_text=participants_text,
        occurred_at=occurred_at or timezone.now(),
        body=body,
        external_id=external_id or None,
        attachment_url=attachment_url,
    )
    ArtifactStorageService.attach(entry, file_field="attachment_file",
                                  uploaded_file=attachment_file, name_field="attachment_name")
    entry.save()
    entry.contacts.set(contacts)

    if change_request is not None:
        change_request.save(update_fields=["updated_at"])
    record_audit(
        entity_type=AuditEntityType.COMMUNICATION,
        actor_user=actor.user,
        event_type=f"{entry_type}_posted",
        rollout=rollout,
        change_request=change_request,
        on_behalf_of=on_behalf_of,
        after={"entry_id": str(entry.pk), "channel": channel, "visibility": visibility},
    )

    notify_users = (
        recipients.change_request_internal_recipients(change_request)
        if change_request is not None
        else recipients.rollout_internal_recipients(rollout)
    )
    if visibility == Visibility.EXTERNAL:
        notify_users += recipients.university_portal_users(rollout.university)
    subject_target = change_request.reference_code if change_request else str(rollout)
    notify(
        event_type="communication_posted",
        recipients=notify_users,
        subject=f"New {entry.get_entry_type_display().lower()} on {subject_target}",
        body=f"{actor.display_name} wrote:\n\n{body}",
        rollout=rollout,
        change_request=change_request,
        exclude_user=actor.user,
    )
    return entry
