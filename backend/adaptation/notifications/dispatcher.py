import logging
from collections.abc import Iterable

from django.conf import settings
from django.db import transaction

from adaptation.constants.enums import NotificationStatus
from adaptation.models import NotificationLog
from adaptation.notifications.adapters import get_default_adapters

logger = logging.getLogger(__name__)

SUBJECT_PREFIX = "[Course Adaptation]"


def _unique_emails(users: Iterable, exclude_user=None) -> list[str]:
    emails: list[str] = []
    for user in users:
        if user is None or (exclude_user is not None and user.pk == exclude_user.pk):
            continue
        email = (user.email or "").strip()
        if email and email not in emails:
            emails.append(email)
    return emails


def _deliver(*, event_type: str, emails: list[str], subject: str, body: str,
             rollout_id, change_request_id) -> None:
    for adapter in get_default_adapters():
        for email in emails:
            status = NotificationStatus.SENT
            error_message = ""
            if not settings.EMAIL_NOTIFICATIONS_ENABLED:
                status = NotificationStatus.SKIPPED
            else:
                try:
                    adapter.send(recipient=email, subject=subject, body=body)
                except Exception as error:  # delivery must never break the workflow
                    logger.exception("Notification delivery failed")
                    status = NotificationStatus.FAILED
                    error_message = str(error)[:1000]
            NotificationLog.objects.create(
                channel=adapter.channel,
                recipient_email=email,
                subject=subject,
                body=body,
                event_type=event_type,
                rollout_id=rollout_id,
                change_request_id=change_request_id,
                status=status,
                error_message=error_message,
            )


def notify(
    *,
    event_type: str,
    recipients: Iterable,
    subject: str,
    body: str,
    rollout=None,
    change_request=None,
    exclude_user=None,
) -> None:
    """Queue a notification to run after the current transaction commits."""
    emails = _unique_emails(recipients, exclude_user=exclude_user)
    if not emails:
        return
    full_subject = f"{SUBJECT_PREFIX} {subject}"
    rollout_id = rollout.pk if rollout is not None else None
    change_request_id = change_request.pk if change_request is not None else None
    transaction.on_commit(
        lambda: _deliver(
            event_type=event_type,
            emails=emails,
            subject=full_subject,
            body=body,
            rollout_id=rollout_id,
            change_request_id=change_request_id,
        )
    )
