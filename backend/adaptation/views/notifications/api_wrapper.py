from django.utils import timezone
from rest_framework.response import Response

from adaptation.api_support.base import ActorAPIView
from adaptation.presenters.serializers import NotificationSerializer
from adaptation.storages import scoped_queries

INBOX_SIZE = 30


class NotificationListView(ActorAPIView):
    """The signed-in user's inbox: unread count plus the latest notifications."""

    def get(self, request):
        inbox = scoped_queries.notifications(self.actor)
        return Response({
            "unread_count": inbox.filter(read_at__isnull=True).count(),
            "results": NotificationSerializer(inbox[:INBOX_SIZE], many=True).data,
        })


class NotificationReadView(ActorAPIView):
    """Marks the given notification ids (or all, when none are given) as read."""

    def post(self, request):
        unread = scoped_queries.notifications(self.actor).filter(read_at__isnull=True)
        ids = request.data.get("ids") or []
        if ids:
            unread = unread.filter(id__in=ids)
        updated = unread.update(read_at=timezone.now())
        return Response({"marked_read": updated})
