from abc import ABC, abstractmethod

from django.conf import settings
from django.core.mail import send_mail


class NotificationAdapter(ABC):
    channel: str

    @abstractmethod
    def send(self, *, recipient: str, subject: str, body: str) -> None:
        """Deliver one message; raise on failure."""


class EmailNotificationAdapter(NotificationAdapter):
    channel = "email"

    def send(self, *, recipient: str, subject: str, body: str) -> None:
        send_mail(
            subject=subject,
            message=body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[recipient],
            fail_silently=False,
        )


def get_default_adapters() -> list[NotificationAdapter]:
    return [EmailNotificationAdapter()]
